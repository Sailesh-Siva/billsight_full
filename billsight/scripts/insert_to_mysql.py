# scripts/insert_to_mysql.py

import os
import pymysql
from dotenv import load_dotenv

# Load environment variables
load_dotenv(dotenv_path="config/.env")

# DB connection config
host = os.getenv("MYSQL_HOST")
user = os.getenv("MYSQL_USER")
password = os.getenv("MYSQL_PASSWORD")
database = os.getenv("MYSQL_DB")

def insert_invoices(data):
    """
    Inserts one or more invoice records into the MySQL 'invoices' table.
    
    Args:
        data (dict or list of dict): Parsed invoice(s) data
    """
    # Handle both dict (single invoice) and list (multiple invoices)
    if isinstance(data, dict):
        invoices = [data]
    elif isinstance(data, list):
        invoices = data
    else:
        raise ValueError("Parsed invoice must be a dict or list of dicts.")

    # Connect to MySQL and insert
    conn = pymysql.connect(host=host, user=user, password=password, database=database)
    cursor = conn.cursor()

    insert_query = """
        INSERT INTO invoices (vendor, amount, invoice_date)
        VALUES (%s, %s, %s)
    """

    for inv in invoices:
        cursor.execute(insert_query, (
            inv.get("vendor"),
            inv.get("amount"),
            inv.get("invoice_date")
        ))

    conn.commit()
    cursor.close()
    conn.close()

    print(f"✅ Inserted {len(invoices)} invoice(s) into MySQL.")
