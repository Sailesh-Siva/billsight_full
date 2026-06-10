from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.utils.dates import days_ago
from datetime import timedelta
import importlib.util

# === Dynamically import drive_to_gemini.py ===
drive_to_gemini_path = "/home/sailesh/projects/billsight/scripts/drive_to_gemini.py"
spec_drive = importlib.util.spec_from_file_location("drive_to_gemini", drive_to_gemini_path)
drive_to_gemini = importlib.util.module_from_spec(spec_drive)
spec_drive.loader.exec_module(drive_to_gemini)

# === Dynamically import insert_to_mysql.py ===
insert_to_mysql_path = "/home/sailesh/projects/billsight/scripts/insert_to_mysql.py"
spec_insert = importlib.util.spec_from_file_location("insert_to_mysql", insert_to_mysql_path)
insert_to_mysql = importlib.util.module_from_spec(spec_insert)
spec_insert.loader.exec_module(insert_to_mysql)

# === Function references ===
get_parsed_invoice = drive_to_gemini.get_parsed_invoice
insert_invoices = insert_to_mysql.insert_invoices

# === Default DAG args ===
default_args = {
    'owner': 'sailesh',
    'retries': 1,
    'retry_delay': timedelta(minutes=1),
}

# === DAG Definition ===
with DAG(
    dag_id='invoice_processing_pipeline',
    default_args=default_args,
    description='Extract invoice and store to MySQL using XCom',
    schedule_interval='@daily',
    start_date=days_ago(1),
    catchup=False,
    tags=['billsight'],
) as dag:

    def extract_invoice(**kwargs):
        file_id = kwargs["dag_run"].conf.get("file_id")
        if not file_id:
            raise ValueError("❌ Missing file_id in DAG run config.")
        
        # Debug print for confirmation
        print(f"📄 DAG received file_id: {file_id}")
        public_url = f"https://drive.google.com/uc?id={file_id}"
        print(f"🌐 Public URL passed to Gemini: {public_url}")

        parsed = get_parsed_invoice(file_id)
        print(f"📤 Gemini Parsed Output: {parsed}")

        if "error" in parsed:
            raise ValueError("❌ Gemini failed to parse invoice.")
        
        return parsed

    def store_invoice(**kwargs):
        ti = kwargs['ti']
        parsed = ti.xcom_pull(task_ids='extract_invoice')
        insert_invoices(parsed)

    extract_invoice_task = PythonOperator(
        task_id='extract_invoice',
        python_callable=extract_invoice,
    )

    insert_to_mysql_task = PythonOperator(
        task_id='store_invoice',
        python_callable=store_invoice,
    )

    extract_invoice_task >> insert_to_mysql_task
