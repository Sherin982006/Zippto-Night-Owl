
import pandas as pd
from pathlib import Path

# ==========================================
# ZIPPTO NIGHT OWL - FINAL DATA CLEANING
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "cleaned_data"

OUTPUT_DIR.mkdir(exist_ok=True)

print("=" * 60)
print("       ZIPPTO NIGHT OWL - FINAL DATA CLEANING")
print("=" * 60)

# ==========================================
# STEP 1: LOAD DATA
# ==========================================

orders = pd.read_csv(BASE_DIR / "orders.csv")

print("\n1. RAW DATA")
print("Total rows:", len(orders))

# Preserve original raw dataset

raw_rows = len(orders)

# ==========================================
# STEP 2: COUNT UTC TIMESTAMPS
# ==========================================

utc_count = (
    orders["created_at"]
    .astype("string")
    .str.strip()
    .str.endswith("Z", na=False)
    .sum()
)

print("\n2. UTC TIMESTAMP COUNT")
print("UTC rows:", utc_count)

# ==========================================
# STEP 3: STANDARDIZE CITY NAMES
# ==========================================

orders["city"] = (
    orders["city"]
    .astype("string")
    .str.strip()
    .str.lower()
)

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

print("\n3. CITY STANDARDIZATION")
print(orders["city"].value_counts(dropna=False))

if orders["city"].isna().any():
    raise ValueError("Unknown city spelling found. Review raw city values.")

# ==========================================
# STEP 4: CONVERT TIMESTAMPS TO IST
# ==========================================

app_mask = (
    orders["source_system"].str.strip().str.lower() == "app"
)

legacy_mask = (
    orders["source_system"].str.strip().str.lower()
    == "legacy_pos"
)

unknown_source = ~(app_mask | legacy_mask)

if unknown_source.any():
    raise ValueError("Unknown source_system values found.")

orders["created_at_ist"] = pd.Series(
    pd.NaT,
    index=orders.index,
    dtype="datetime64[ns, Asia/Kolkata]"
)

# App timestamps are already IST

app_time = pd.to_datetime(
    orders.loc[app_mask, "created_at"],
    errors="coerce"
)

orders.loc[app_mask, "created_at_ist"] = (
    app_time.dt.tz_localize("Asia/Kolkata")
)

# Legacy POS timestamps are UTC

legacy_time = pd.to_datetime(
    orders.loc[legacy_mask, "created_at"],
    utc=True,
    errors="coerce"
)

orders.loc[legacy_mask, "created_at_ist"] = (
    legacy_time.dt.tz_convert("Asia/Kolkata")
)

if orders["created_at_ist"].isna().any():
    raise ValueError("Some timestamps could not be converted.")

print("\n4. TIMESTAMP CONVERSION")
print("Missing timestamps:", orders["created_at_ist"].isna().sum())

# ==========================================
# STEP 5: REMOVE DUPLICATE ORDER ROWS
# ==========================================

duplicate_rows = orders[
    orders.duplicated("order_id", keep=False)
].copy()

duplicate_ids = duplicate_rows["order_id"].nunique()

# Prefer app records over legacy POS records.
# If the same source occurs twice, retain the first raw occurrence.

orders["_source_priority"] = orders["source_system"].map({
    "app": 0,
    "legacy_pos": 1
})

orders = orders.sort_values(
    ["_source_priority"],
    kind="stable"
)

before_deduplication = len(orders)

orders = orders.drop_duplicates(
    subset="order_id",
    keep="first"
).copy()

duplicate_rows_removed = (
    before_deduplication - len(orders)
)

orders.drop(columns=["_source_priority"], inplace=True)

print("\n5. DUPLICATE REMOVAL")
print("Repeated order IDs:", duplicate_ids)
print("Duplicate rows removed:", duplicate_rows_removed)

# Save duplicate records for audit

duplicate_rows.to_csv(
    OUTPUT_DIR / "duplicate_records_audit.csv",
    index=False
)

# ==========================================
# STEP 6: REMOVE TEST ORDERS
# ==========================================

test_count = orders["is_test"].astype(bool).sum()

orders = orders[
    ~orders["is_test"].astype(bool)
].copy()

print("\n6. TEST ORDER REMOVAL")
print("Test orders removed:", test_count)

# ==========================================
# STEP 7: SEPARATE DELIVERED ORDERS
# AND REFUND RECORDS
# ==========================================

delivered = orders[
    orders["status"] == "DELIVERED"
].copy()

refunds = orders[
    orders["status"] == "REFUNDED"
].copy()

# ==========================================
# STEP 8: LINK REFUNDS TO ORIGINAL ORDERS
# ==========================================

refunds["original_order_id"] = (
    refunds["order_id"]
    .str.replace(r"-R$", "", regex=True)
)

original_lookup = delivered[
    [
        "order_id",
        "customer_id",
        "store_id",
        "city",
        "created_at_ist"
    ]
].copy()

refunds = refunds.merge(
    original_lookup,
    left_on="original_order_id",
    right_on="order_id",
    how="left",
    suffixes=("_refund", "_original"),
    indicator=True
)

refunds["original_order_found"] = (
    refunds["_merge"] == "both"
)

unmatched_refunds = (
    ~refunds["original_order_found"]
).sum()

refunds.drop(columns=["_merge"], inplace=True)

print("\n7. REFUND LINKING")
print("Refund records:", len(refunds))
print("Matched original orders:",
      refunds["original_order_found"].sum())
print("Unmatched refunds:", unmatched_refunds)

# ==========================================
# STEP 9: CREATE NIGHT / DAY COLUMNS
# ==========================================

delivered["order_hour"] = (
    delivered["created_at_ist"].dt.hour
)

delivered["order_date"] = (
    delivered["created_at_ist"].dt.date
)

delivered["period"] = delivered["order_hour"].apply(
    lambda hour: "Night" if 0 <= hour < 4 else "Day"
)

refunds["original_order_hour"] = (
    refunds["created_at_ist_original"].dt.hour
)

refunds["original_order_date"] = (
    refunds["created_at_ist_original"].dt.date
)

refunds["period"] = refunds["original_order_hour"].apply(
    lambda hour: (
        "Night" if pd.notna(hour) and 0 <= hour < 4
        else "Day"
    )
)

# ==========================================
# STEP 10: SAVE CLEANED DATASETS
# ==========================================

delivered.to_csv(
    OUTPUT_DIR / "delivered_orders.csv",
    index=False
)

refunds.to_csv(
    OUTPUT_DIR / "refunds.csv",
    index=False
)

orders.to_csv(
    OUTPUT_DIR / "cleaned_orders.csv",
    index=False
)

# Supporting datasets

for filename in [
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_rider_by_hour.csv"
]:
    df = pd.read_csv(BASE_DIR / filename)

    df.to_csv(
        OUTPUT_DIR / filename,
        index=False
    )

# ==========================================
# STEP 11: FINAL SUMMARY
# ==========================================

print("\n" + "=" * 60)
print("             FINAL CLEANING SUMMARY")
print("=" * 60)

print("Raw rows:", raw_rows)
print("UTC timestamp rows:", utc_count)
print("Duplicate rows removed:", duplicate_rows_removed)
print("Test orders removed:", test_count)
print("Remaining unique transactions:", len(orders))
print("Delivered orders:", len(delivered))
print("Refund records:", len(refunds))
print("Unmatched refunds:", unmatched_refunds)

print("\nFinal city distribution:")
print(delivered["city"].value_counts())

print("\nRemaining duplicate IDs:",
      orders["order_id"].duplicated().sum())

print("\nCLEANING PIPELINE COMPLETED!")
print("Output folder:", OUTPUT_DIR)
