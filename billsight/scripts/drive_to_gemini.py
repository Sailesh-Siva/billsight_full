# scripts/drive_to_gemini.py

import os
import json
import re
import requests
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from dotenv import load_dotenv
from pathlib import Path
import google.generativeai as genai

# === Load environment ===
BASE_DIR = Path(__file__).resolve().parent.parent
env_path = BASE_DIR / "config/.env"
load_dotenv(env_path)

print("Loading .env from:", env_path)
print("GEMINI_API_KEY:", os.getenv("GEMINI_API_KEY"))

FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY not found. Check your .env file.")

genai.configure(api_key=GEMINI_API_KEY)

# === Paths ===
SCOPES = ["https://www.googleapis.com/auth/drive"]
CONFIG_DIR = BASE_DIR / "config"
CREDENTIALS_PATH = CONFIG_DIR / "credentials.json"
TOKEN_PATH = CONFIG_DIR / "token.json"

# === Authenticate to Google Drive ===
def get_drive_service():
    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        # Refresh token if expired
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                with open(TOKEN_PATH, "w") as token:
                    token.write(creds.to_json())
                print("🔄 Refreshed access token")
            except Exception as e:
                print(f"⚠️ Token refresh failed: {e}")
                creds = None
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
        creds = flow.run_local_server(port=0, open_browser=False)
        with open(TOKEN_PATH, "w") as token:
            token.write(creds.to_json())
        print("✅ New token created and saved")
    return build("drive", "v3", credentials=creds)

# === Main Function ===
def get_parsed_invoice(file_id):
    print(f"📥 Fetching file: {file_id}")
    service = get_drive_service()

    try:
        file = service.files().get(fileId=file_id, fields="id, name").execute()
        file_name = file.get("name")
        print(f"📄 Invoice file name: {file_name}")
    except Exception as e:
        print(f"❌ Error fetching file metadata: {e}")
        return {"error": "Unable to fetch file metadata"}

    try:
        # Make file public
        permission = {"type": "anyone", "role": "reader"}
        service.permissions().create(fileId=file_id, body=permission).execute()
    except Exception as e:
        print(f"❌ Failed to make file public: {e}")
        return {"error": "Permission update failed"}

    public_url = f"https://drive.google.com/uc?id={file_id}"
    print(f"🔗 Public URL: {public_url}")

    # === Download the image content ===
    try:
        image_response = requests.get(public_url)
        image_response.raise_for_status()
        image_bytes = image_response.content
    except Exception as e:
        print(f"❌ Failed to download image from Drive: {e}")
        return {"error": "Failed to download image from Drive"}

    # === Send to Gemini ===
    try:
        model = genai.GenerativeModel("gemini-1.5-flash")
        response = model.generate_content(
            [
                "Extract the vendor name, invoice amount, and invoice date from this invoice image. Return only valid JSON in the following format:\n\n{\n  \"vendor\": \"...\",\n  \"amount\": ...,\n  \"invoice_date\": \"YYYY-MM-DD\"\n}",
                {"mime_type": "image/jpeg", "data": image_bytes},
            ]
        )
        raw_output = response.text.strip()
    except Exception as e:
        print(f"❌ Gemini request failed: {e}")
        return {"error": "Gemini request failed"}

    print("🧠 Gemini Raw Response:")
    print(raw_output)

    cleaned_output = re.sub(r"^```(?:json)?|```$", "", raw_output, flags=re.MULTILINE).strip()

    try:
        parsed_data = json.loads(cleaned_output)
        print("✅ Parsed JSON:", parsed_data)
        return parsed_data
    except json.JSONDecodeError:
        print("❌ Failed to decode JSON. Raw output:")
        print(raw_output)
        return {"error": "Failed to parse Gemini response"}
