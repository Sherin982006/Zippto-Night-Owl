import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

orders = pd.read_csv(BASE_DIR / "orders.csv")

print("DUPLICATE VALIDATION")

duplicates = orders[
    orders.duplicated("order_id", keep=False)
]

print("Duplicate rows:", len(duplicates))
print("Duplicate order IDs:", duplicates["order_id"].nunique())

print("\nDuplicate source systems:")
print(duplicates["source_system"].value_counts())

print("\nREFUND VALIDATION")

refunds = orders[orders["status"] == "REFUNDED"].copy()

refunds["original_order_id"] = (
    refunds["order_id"].str.replace(r"-R$", "", regex=True)
)

print("Refund records:", len(refunds))
print("Unique original order IDs:", 
      refunds["original_order_id"].nunique())

print("\nRefund examples:")
print(
    refunds[
        ["order_id", "original_order_id", "gmv"]
    ].head(10)
)

print("\nVALIDATION COMPLETED")



import json

# COST SHEET VALIDATION

cost_file = BASE_DIR / "cost_sheet.json"

with open(cost_file, "r") as file:
    costs = json.load(file)

print("\nCOST SHEET")
print(json.dumps(costs, indent=4))


# RIDER COST VALIDATION

rider_costs = pd.read_csv(
    BASE_DIR / "cost_rider_by_hour.csv"
)

print("\nRIDER COST INFORMATION")
print(rider_costs.head(10))

print("\nRIDER COST COLUMNS")
print(rider_costs.columns.tolist())


# STORE INFORMATION

stores = pd.read_csv(BASE_DIR / "stores.csv")

print("\nSTORE INFORMATION")
print(stores.head())

print("\nSTORE COLUMNS")
print(stores.columns.tolist())


# EXPERIMENT ASSIGNMENT

experiment = pd.read_csv(
    BASE_DIR / "experiment_assignment.csv"
)

print("\nEXPERIMENT INFORMATION")
print(experiment.head())

print("\nEXPERIMENT GROUP COUNTS")
print(experiment["experiment_group"].value_counts())