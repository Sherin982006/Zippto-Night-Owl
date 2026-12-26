import sqlite3
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "zippto.db"

print("Database location:", DB_PATH)

connection = sqlite3.connect(DB_PATH)

tables = [
    "delivered_orders",
    "stores",
    "cost_rider_by_hour",
    "experiment_assignment"
]

for table in tables:
    print("\nTABLE:", table)

    result = pd.read_sql_query(
        f"SELECT * FROM {table} LIMIT 3",
        connection
    )

    print("Columns:", result.columns.tolist())
    print(result.head(3))

connection.close()