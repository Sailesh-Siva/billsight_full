import os
from fastapi import FastAPI, File, UploadFile, Depends
from fastapi.middleware.cors import CORSMiddleware
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from dotenv import load_dotenv
from pathlib import Path
import requests
import logging
import pymysql


# === Constants ===
AIRFLOW_TRIGGER_URL = "http://localhost:8080/api/v1/dags/invoice_processing_pipeline/dagRuns"
SCOPES = ['https://www.googleapis.com/auth/drive']

# === FastAPI App ===
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# === Load Environment ===
BASE_DIR = Path(__file__).resolve().parent.parent / "billsight"
CONFIG_DIR = BASE_DIR / "config"
load_dotenv(dotenv_path=CONFIG_DIR / ".env")

FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID")
TOKEN_PATH = CONFIG_DIR / "token.json"
CREDENTIALS_PATH = CONFIG_DIR / "credentials.json"

# === Logging Setup ===
logger = logging.getLogger("uvicorn.error")

# === Helpers ===

# --- DB Connection Helper ---
def get_db_connection():
    conn = pymysql.connect(
        host=os.getenv("MYSQL_HOST"),
        user=os.getenv("MYSQL_USER"),
        password=os.getenv("MYSQL_PASSWORD"),
        database=os.getenv("MYSQL_DB"),
        cursorclass=pymysql.cursors.DictCursor
    )
    return conn

# --- Get all invoices ---
@app.get("/invoices")
def get_invoices():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM invoices")
    invoices = cursor.fetchall()
    cursor.close()
    conn.close()
    return invoices

# --- Add manual invoice ---
@app.post("/invoices")
def add_invoice(invoice: dict):
    conn = get_db_connection()
    cursor = conn.cursor()
    query = "INSERT INTO invoices (vendor, amount, invoice_date) VALUES (%s, %s, %s)"
    cursor.execute(query, (invoice["vendor"], invoice["amount"], invoice["invoice_date"]))
    conn.commit()
    cursor.close()
    conn.close()
    return {"message": "Invoice added successfully."}

# --- Update invoice ---
@app.put("/invoices/{invoice_id}")
def update_invoice(invoice_id: int, invoice: dict):
    conn = get_db_connection()
    cursor = conn.cursor()
    query = "UPDATE invoices SET vendor=%s, amount=%s, invoice_date=%s WHERE id=%s"
    cursor.execute(query, (invoice["vendor"], invoice["amount"], invoice["invoice_date"], invoice_id))
    conn.commit()
    cursor.close()
    conn.close()
    return {"message": "Invoice updated successfully."}

# --- Delete invoice ---
@app.delete("/invoices/{invoice_id}")
def delete_invoice(invoice_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM invoices WHERE id=%s", (invoice_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return {"message": "Invoice deleted successfully."}

# --- Clear all invoices ---
@app.delete("/invoices")
def clear_invoices():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("TRUNCATE TABLE invoices")
    conn.commit()
    cursor.close()
    conn.close()
    return {"message": "All invoices cleared."}

def trigger_dag(file_id: str):
    payload = {"conf": {"file_id": file_id}}
    response = requests.post(
        AIRFLOW_TRIGGER_URL,
        auth=("", ""),
        json=payload,
    )
    if response.status_code == 200:
        logger.info(f"🚀 DAG triggered for file_id={file_id}")
    else:
        logger.error(f"❌ DAG trigger failed: {response.status_code} - {response.text}")


def get_drive_service():
    creds = None
    try:
        if TOKEN_PATH.exists():
            creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        if not creds or not creds.valid:
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
            creds = flow.run_local_server(port=0, open_browser=False)
            with open(TOKEN_PATH, "w") as token_file:
                token_file.write(creds.to_json())
    except Exception as e:
        logger.exception("⚠️ Google Drive auth failed.")
        raise e

    return build("drive", "v3", credentials=creds)

# === Routes ===

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    temp_path = f"temp_{file.filename}"
    try:
        # Save file temporarily
        with open(temp_path, "wb") as f:
            f.write(await file.read())

        # Upload to Drive
        service = get_drive_service()
        file_metadata = {"name": file.filename}
        if FOLDER_ID:
            file_metadata["parents"] = [FOLDER_ID]

        media = MediaFileUpload(temp_path, mimetype=file.content_type)
        uploaded_file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id"
        ).execute()

        file_id = uploaded_file.get("id")

        # === Make file public ===
        permission = {"type": "anyone", "role": "reader"}
        service.permissions().create(fileId=file_id, body=permission).execute()
        logger.info(f"🌐 File made public: https://drive.google.com/uc?id={file_id}")

        logger.info(f"✅ Uploaded to Drive: {file_id} ({file.filename})")

        # Trigger DAG
        trigger_dag(file_id)
        print(f"✅ Uploaded to Drive: file_id = {file_id}, filename = {file.filename}")
        return {
            "message": "File uploaded successfully.",
            "file_id": file_id,
            "filename": file.filename,
        }


    except Exception as e:
        logger.exception("❌ Upload failed.")
        return {"detail": str(e)}

    finally:
        # Always attempt cleanup
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except Exception as cleanup_err:
            logger.warning(f"⚠️ Temp file cleanup failed: {cleanup_err}")
