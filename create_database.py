
import pandas as pd
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

CLEAN_DIR = BASE_DIR / "cleaned_data"

DB_PATH = BASE_DIR / "zippto.db"

# Connect to SQLite database
connection = sqlite3.connect(DB_PATH)

print("=" * 50)
print("ZIPPTO DATABASE CREATION")
print("=" * 50)

# Load cleaned datasets
files = {
    "delivered_orders": "delivered_orders.csv",
    "refunds": "refunds.csv",
    "customers": "customers.csv",
    "stores": "stores.csv",
    "riders": "riders.csv",
    "experiment_assignment": "experiment_assignment.csv",
    "cost_rider_by_hour": "cost_rider_by_hour.csv"
}

for table_name, filename in files.items():

    file_path = CLEAN_DIR / filename

    df = pd.read_csv(file_path)

    # Convert timezone timestamps to ISO strings
    for column in df.columns:
        if "created_at_ist" in column:
            df[column] = df[column].astype(str)

    df.to_sql(
        table_name,
        connection,
        if_exists="replace",
        index=False
    )

    print(f"\nCreated table: {table_name}")
    print("Rows:", len(df))

# Verify tables
tables = pd.read_sql_query(
    "SELECT name FROM sqlite_master WHERE type='table'",
    connection
)

print("\nDATABASE TABLES")
print(tables)

connection.close()

print("\nDATABASE CREATED SUCCESSFULLY!")
