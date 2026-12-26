import pandas as pd
from pathlib import Path

# Locate project folder
BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# Load original dataset
orders = pd.read_csv(BASE_DIR / "orders.csv")

print("=" * 55)
print("       ZIPPTO DATA CLEANING")
print("=" * 55)

# STEP 1: Standardize city names

# STEP 1: Standardize city names

orders["city"] = orders["city"].str.strip().str.lower()

city_mapping = {
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad"
}

orders["city"] = orders["city"].map(city_mapping)

print("\n1. CITY STANDARDIZATION")
print(orders["city"].value_counts())

# STEP 2: Convert timestamps correctly to IST

app_mask = (
    orders["source_system"].str.lower().str.strip() == "app"
)

legacy_mask = (
    orders["source_system"].str.lower().str.strip() == "legacy_pos"
)

# Create a timezone-aware IST column
orders["created_at_ist"] = pd.Series(
    pd.NaT,
    index=orders.index,
    dtype="datetime64[ns, Asia/Kolkata]"
)

# App timestamps are already in IST
app_time = pd.to_datetime(
    orders.loc[app_mask, "created_at"],
    errors="coerce"
)

orders.loc[app_mask, "created_at_ist"] = (
    app_time.dt.tz_localize("Asia/Kolkata")
)

# Legacy POS timestamps are in UTC
legacy_time = pd.to_datetime(
    orders.loc[legacy_mask, "created_at"],
    utc=True,
    errors="coerce"
)

orders.loc[legacy_mask, "created_at_ist"] = (
    legacy_time.dt.tz_convert("Asia/Kolkata")
)

print("\n2. TIMESTAMP CONVERSION")

print(
    orders[
        ["source_system", "created_at", "created_at_ist"]
    ].head(10).to_string(index=False)
)

print(
    "\nMissing converted timestamps:",
    orders["created_at_ist"].isna().sum()
)

# STEP 3: Remove test orders

before_test = len(orders)

orders = orders[orders["is_test"] == False].copy()

print("\n3. TEST ORDERS REMOVED")
print("Removed:", before_test - len(orders))

# STEP 4: Identify duplicate IDs

duplicate_rows = orders[
    orders.duplicated("order_id", keep=False)
].copy()

print("\n4. DUPLICATE RECORD INSPECTION")
print("Rows involved in repeated IDs:", len(duplicate_rows))
print("Repeated order IDs:", duplicate_rows["order_id"].nunique())

# Save duplicates separately for investigation
duplicate_rows.to_csv(
    DATA_DIR / "duplicate_records_for_review.csv",
    index=False
)

# STEP 5: Keep one record per order ID
# Prefer the app record when the same order exists in both systems.

orders["source_priority"] = orders["source_system"].map({
    "app": 0,
    "legacy_pos": 1
})

orders = orders.sort_values(
    ["order_id", "source_priority"]
)

before_dedup = len(orders)

orders = orders.drop_duplicates(
    subset="order_id",
    keep="first"
).copy()

print("\n5. DUPLICATE REMOVAL")
print("Rows removed:", before_dedup - len(orders))

# STEP 6: Separate delivered orders and refunds

delivered_orders = orders[
    orders["status"] == "DELIVERED"
].copy()

refund_records = orders[
    orders["status"] == "REFUNDED"
].copy()

print("\n6. ORDER SEPARATION")
print("Delivered:", len(delivered_orders))
print("Refund records:", len(refund_records))

# STEP 7: Save cleaned datasets

delivered_orders.to_csv(
    DATA_DIR / "cleaned_delivered_orders.csv",
    index=False
)

refund_records.to_csv(
    DATA_DIR / "cleaned_refunds.csv",
    index=False
)

# STEP 8: Final report

print("\n7. FINAL CLEANING SUMMARY")
print("Remaining raw transactions:", len(orders))
print("Delivered orders:", len(delivered_orders))
print("Refund records:", len(refund_records))
print("Remaining duplicate IDs:",
      orders["order_id"].duplicated().sum())

print("\nDATA CLEANING COMPLETED!")