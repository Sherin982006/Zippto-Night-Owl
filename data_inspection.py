print("Zippto Night Owl Project Started!")
import pandas as pd
from pathlib import Path

# Locate dataset folder
BASE_DIR = Path(__file__).resolve().parent

print("=" * 55)
print("       ZIPPTO NIGHT OWL - DATA INSPECTION")
print("=" * 55)

# Load orders
orders = pd.read_csv(BASE_DIR / "orders.csv")

# 1. Dataset dimensions
print("\n1. DATASET SIZE")
print("Rows:", len(orders))
print("Columns:", len(orders.columns))

# 2. Column names
print("\n2. COLUMN NAMES")
print(orders.columns.tolist())

# 3. First five records
print("\n3. FIRST FIVE RECORDS")
print(orders.head())

# 4. Data types
print("\n4. DATA TYPES")
print(orders.dtypes)

# 5. Missing values
print("\n5. MISSING VALUES")
print(orders.isnull().sum())

# 6. Duplicate order IDs
print("\n6. DUPLICATE ORDER IDs")
print(orders["order_id"].duplicated().sum())

# 7. Order status
print("\n7. ORDER STATUS")
print(orders["status"].value_counts(dropna=False))

# 8. City names
print("\n8. CITY VALUES")
print(orders["city"].value_counts(dropna=False))

# 9. Timestamp information
print("\n9. TIMESTAMP EXAMPLES")
print(orders["created_at"].head(10).to_string(index=False))

# 10. Test orders
print("\n10. TEST ORDERS")
print(orders["is_test"].value_counts(dropna=False))

print("\nINSPECTION COMPLETED!")
