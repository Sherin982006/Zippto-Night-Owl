import sqlite3
import json
import numpy as np
import pandas as pd
from scipy.stats import norm, ttest_ind, t

# ============================================================
# ZIPPTO NIGHT OWL - M4 EXPERIMENT ANALYSIS
# ============================================================

DB_PATH = "zippto.db"
COST_PATH = "cost_sheet.json"
LAUNCH_DATE = "2026-09-28"
NIGHT_START_HOUR = 0
NIGHT_END_HOUR = 3


def welch_difference_ci(treatment_values, control_values, confidence=0.95):
    """Welch mean difference (treatment - control), CI, t-statistic and p-value."""
    a = pd.Series(treatment_values).dropna().astype(float)
    b = pd.Series(control_values).dropna().astype(float)

    test = ttest_ind(a, b, equal_var=False)
    difference = a.mean() - b.mean()

    se_a = a.var(ddof=1) / len(a)
    se_b = b.var(ddof=1) / len(b)
    standard_error = np.sqrt(se_a + se_b)

    # Welch-Satterthwaite degrees of freedom
    numerator = (se_a + se_b) ** 2
    denominator = (
        (se_a ** 2 / (len(a) - 1) if len(a) > 1 else 0)
        + (se_b ** 2 / (len(b) - 1) if len(b) > 1 else 0)
    )
    degrees_freedom = numerator / denominator if denominator else np.inf
    critical = t.ppf((1 + confidence) / 2, degrees_freedom)

    return {
        "difference": difference,
        "ci_low": difference - critical * standard_error,
        "ci_high": difference + critical * standard_error,
        "statistic": test.statistic,
        "p_value": test.pvalue,
    }


def money(value):
    return f"₹{value:,.2f}"


# ----------------------------
# 1. LOAD DATA
# ----------------------------
conn = sqlite3.connect(DB_PATH)

users = pd.read_sql_query(
    """
    SELECT customer_id, experiment_group
    FROM experiment_assignment
    """,
    conn,
)

orders = pd.read_sql_query(
    """
    SELECT *
    FROM delivered_orders
    WHERE status = 'DELIVERED'
    """,
    conn,
)

stores = pd.read_sql_query(
    """
    SELECT store_id, city, night_enabled
    FROM stores
    """,
    conn,
)

rider_costs = pd.read_sql_query(
    """
    SELECT hour, rider_cost_per_order
    FROM cost_rider_by_hour
    """,
    conn,
)

customers = pd.read_sql_query(
    """
    SELECT customer_id, city
    FROM customers
    """,
    conn,
)

conn.close()

with open(COST_PATH, "r", encoding="utf-8") as file:
    costs = json.load(file)

# ----------------------------
# 2. VALIDATE AND NORMALIZE
# ----------------------------
required_groups = {"control", "free_delivery"}
if users.empty or not required_groups.issubset(set(users["experiment_group"].dropna())):
    raise ValueError("Experiment assignments must contain control and free_delivery groups.")

if users["customer_id"].duplicated().any():
    raise ValueError("Duplicate customer IDs found in experiment_assignment.")

if orders["order_id"].duplicated().any():
    raise ValueError("Duplicate order IDs found in delivered_orders.")

orders["order_date"] = pd.to_datetime(
    orders["order_date"], errors="coerce"
).dt.strftime("%Y-%m-%d")

orders["order_hour"] = pd.to_numeric(
    orders["order_hour"], errors="coerce"
)

orders["gmv"] = pd.to_numeric(orders["gmv"], errors="coerce").fillna(0)
orders["discount"] = pd.to_numeric(orders["discount"], errors="coerce").fillna(0)
orders["delivery_fee"] = pd.to_numeric(
    orders["delivery_fee"], errors="coerce"
).fillna(0)

if orders["order_date"].isna().any() or orders["order_hour"].isna().any():
    raise ValueError("Some delivered orders have invalid order_date or order_hour.")

# Restrict analysis to assigned users and post-launch orders.
assigned_orders = orders.merge(
    users, on="customer_id", how="inner", validate="many_to_one"
)

post_launch_orders = assigned_orders[
    assigned_orders["order_date"] >= LAUNCH_DATE
].copy()

# ----------------------------
# 3. RANDOMIZATION CHECK
# ----------------------------
print("\n========== M4: RANDOMIZATION CHECK ==========")
group_sizes = users["experiment_group"].value_counts().reindex(
    ["control", "free_delivery"], fill_value=0
)
print("\nAssigned users:")
print(group_sizes.to_string())

# Baseline is calculated across ALL assigned users, including users with
# zero pre-experiment orders. This is the correct denominator.
pre_orders = assigned_orders[
    assigned_orders["order_date"] < LAUNCH_DATE
].copy()

pre_user_activity = pre_orders.groupby("customer_id").agg(
    pre_period_orders=("order_id", "count"),
    pre_period_gmv=("gmv", "sum"),
)

baseline = users.merge(
    pre_user_activity, on="customer_id", how="left"
)
baseline[["pre_period_orders", "pre_period_gmv"]] = baseline[
    ["pre_period_orders", "pre_period_gmv"]
].fillna(0)

baseline_summary = baseline.groupby("experiment_group").agg(
    assigned_users=("customer_id", "count"),
    users_with_pre_orders=("pre_period_orders", lambda x: (x > 0).sum()),
    pre_period_orders=("pre_period_orders", "sum"),
    pre_period_gmv=("pre_period_gmv", "sum"),
)
baseline_summary["pre_orders_per_assigned_user"] = (
    baseline_summary["pre_period_orders"] / baseline_summary["assigned_users"]
)
baseline_summary["pre_gmv_per_assigned_user"] = (
    baseline_summary["pre_period_gmv"] / baseline_summary["assigned_users"]
)

print("\nPre-experiment activity (denominator = all assigned users):")
print(baseline_summary.round(4).to_string())

# City balance check: compare assigned-user distribution by customer city.
city_balance = users.merge(
    customers, on="customer_id", how="left", validate="one_to_one"
)
city_counts = pd.crosstab(
    city_balance["city"].fillna("Unknown"),
    city_balance["experiment_group"],
)
for group in ["control", "free_delivery"]:
    if group not in city_counts.columns:
        city_counts[group] = 0
city_share = city_counts.div(city_counts.sum(axis=0), axis=1) * 100

print("\nAssigned-user city distribution (% within experiment group):")
print(city_share.round(2).to_string())

# ----------------------------
# 4. SELECT NIGHT ORDERS
# ----------------------------
night_orders = post_launch_orders[
    post_launch_orders["order_hour"].between(
        NIGHT_START_HOUR, NIGHT_END_HOUR
    )
].copy()

night_orders = night_orders.merge(
    stores,
    on=["store_id", "city"],
    how="left",
    validate="many_to_one",
)

night_orders = night_orders.merge(
    rider_costs,
    left_on="order_hour",
    right_on="hour",
    how="left",
    validate="many_to_one",
)

if night_orders["rider_cost_per_order"].isna().any():
    missing_hours = sorted(
        night_orders.loc[
            night_orders["rider_cost_per_order"].isna(), "order_hour"
        ].dropna().unique().tolist()
    )
    raise ValueError(f"Missing rider cost for night-order hour(s): {missing_hours}")

if night_orders["night_enabled"].isna().any():
    raise ValueError("Some night orders could not be matched to store night-enabled status.")

if not night_orders["night_enabled"].eq(1).all():
    raise ValueError("Night orders include orders from stores not marked night-enabled.")

# ----------------------------
# 5. CONVERSION, FREQUENCY, AOV
# ----------------------------
user_orders = night_orders.groupby(
    ["customer_id", "experiment_group"]
).agg(
    night_orders=("order_id", "count"),
    night_gmv=("gmv", "sum"),
).reset_index()

results = users.merge(
    user_orders,
    on=["customer_id", "experiment_group"],
    how="left",
    validate="one_to_one",
)
results[["night_orders", "night_gmv"]] = results[
    ["night_orders", "night_gmv"]
].fillna(0)

summary = results.groupby("experiment_group").agg(
    assigned_users=("customer_id", "count"),
    customers_with_orders=("night_orders", lambda x: (x > 0).sum()),
    total_night_orders=("night_orders", "sum"),
    total_night_gmv=("night_gmv", "sum"),
).reindex(["control", "free_delivery"])

summary["conversion_rate"] = (
    summary["customers_with_orders"] / summary["assigned_users"]
)
summary["orders_per_user"] = (
    summary["total_night_orders"] / summary["assigned_users"]
)
summary["night_aov"] = (
    summary["total_night_gmv"] / summary["total_night_orders"]
)

print("\n========== EXPERIMENT PERFORMANCE ==========")
print(summary.round(4).to_string())

control = results[results["experiment_group"] == "control"].copy()
treatment = results[results["experiment_group"] == "free_delivery"].copy()

# Conversion: two-proportion z-test and unpooled 95% CI.
p_control = control["night_orders"].gt(0).mean()
p_treatment = treatment["night_orders"].gt(0).mean()
n_control = len(control)
n_treatment = len(treatment)

pooled = (
    control["night_orders"].gt(0).sum()
    + treatment["night_orders"].gt(0).sum()
) / (n_control + n_treatment)

se_test = np.sqrt(
    pooled * (1 - pooled) * (1 / n_control + 1 / n_treatment)
)
conversion_difference = p_treatment - p_control
z_score = conversion_difference / se_test
conversion_p = 2 * norm.sf(abs(z_score))

se_ci = np.sqrt(
    p_control * (1 - p_control) / n_control
    + p_treatment * (1 - p_treatment) / n_treatment
)
conversion_ci_low = conversion_difference - 1.96 * se_ci
conversion_ci_high = conversion_difference + 1.96 * se_ci

print("\n========== CONVERSION SIGNIFICANCE ==========")
print(f"Difference: {conversion_difference * 100:.3f} percentage points")
print(
    f"95% CI: {conversion_ci_low * 100:.3f} to "
    f"{conversion_ci_high * 100:.3f} percentage points"
)
print(f"Z-score: {z_score:.4f}")
print(f"P-value: {conversion_p:.6g}")

# Frequency: customer-level Welch test (zero-order customers retained).
frequency_stats = welch_difference_ci(
    treatment["night_orders"], control["night_orders"]
)
print("\n========== ORDER FREQUENCY SIGNIFICANCE ==========")
print(f"Difference in orders per assigned user: {frequency_stats['difference']:.4f}")
print(
    f"95% CI: {frequency_stats['ci_low']:.4f} to "
    f"{frequency_stats['ci_high']:.4f}"
)
print(f"T-statistic: {frequency_stats['statistic']:.4f}")
print(f"P-value: {frequency_stats['p_value']:.6g}")

# AOV: order-level Welch comparison. This is descriptive/inferential at
# order level; repeated orders from the same customer may be correlated.
aov_stats = welch_difference_ci(
    night_orders.loc[
        night_orders["experiment_group"] == "free_delivery", "gmv"
    ],
    night_orders.loc[
        night_orders["experiment_group"] == "control", "gmv"
    ],
)
print("\n========== NIGHT AOV SIGNIFICANCE (ORDER-LEVEL) ==========")
print(f"AOV difference: {money(aov_stats['difference'])}")
print(
    f"95% CI: {money(aov_stats['ci_low'])} to "
    f"{money(aov_stats['ci_high'])}"
)
print(f"T-statistic: {aov_stats['statistic']:.4f}")
print(f"P-value: {aov_stats['p_value']:.6g}")
print("Note: order-level test does not adjust for repeated orders by the same customer.")

# ----------------------------
# 6. VARIABLE CONTRIBUTION
# ----------------------------
night_orders["net_revenue"] = (
    (night_orders["gmv"] - night_orders["discount"])
    * costs["gross_margin_on_goods"]
    + night_orders["delivery_fee"]
)

night_orders["contribution_before_store"] = (
    night_orders["net_revenue"]
    - night_orders["rider_cost_per_order"]
    - costs["packaging_cost_per_order"]
)

user_variable_contribution = night_orders.groupby(
    ["customer_id", "experiment_group"]
)["contribution_before_store"].sum().reset_index()

user_variable_contribution.rename(
    columns={"contribution_before_store": "variable_contribution"},
    inplace=True,
)

results = results.merge(
    user_variable_contribution,
    on=["customer_id", "experiment_group"],
    how="left",
    validate="one_to_one",
)
results["variable_contribution"] = results["variable_contribution"].fillna(0)

control = results[results["experiment_group"] == "control"].copy()
treatment = results[results["experiment_group"] == "free_delivery"].copy()

variable_stats = welch_difference_ci(
    treatment["variable_contribution"],
    control["variable_contribution"],
)

print("\n========== VARIABLE CONTRIBUTION SIGNIFICANCE ==========")
print(
    "Difference per assigned user (free delivery - control): "
    + money(variable_stats["difference"])
)
print(
    f"95% CI: {money(variable_stats['ci_low'])} to "
    f"{money(variable_stats['ci_high'])}"
)
print(f"T-statistic: {variable_stats['statistic']:.4f}")
print(f"P-value: {variable_stats['p_value']:.6g}")

# ----------------------------
# 7. FULL FIXED NIGHT STORE COST
# ----------------------------
night_stores = stores[stores["night_enabled"] == 1].copy()

# Count calendar nights through the last delivered-order date in the
# complete dataset, not merely the last date on which a night order occurred.
all_post_launch_dates = orders.loc[
    orders["order_date"] >= LAUNCH_DATE, "order_date"
].dropna()

if all_post_launch_dates.empty:
    raise ValueError("No delivered orders found on or after the experiment launch date.")

last_date = pd.to_datetime(all_post_launch_dates).max().date()
night_dates = pd.date_range(
    start=pd.Timestamp(LAUNCH_DATE),
    end=pd.Timestamp(last_date),
    freq="D",
).date

store_cost_per_night = costs["night_store_cost_per_store_per_night_inr"]
total_store_cost = (
    len(night_stores) * len(night_dates) * store_cost_per_night
)

# Allocate shared fixed cost for accounting presentation only:
# active store-nights by group order share; zero-order store-nights by
# overall assigned-user share. This allocation is NOT a causal treatment
# effect. The variable contribution comparison above is the cleaner
# experiment-level comparison.
group_counts = night_orders.groupby(
    ["store_id", "order_date", "experiment_group"]
).size().unstack(fill_value=0)

calendar = pd.MultiIndex.from_product(
    [night_stores["store_id"], night_dates],
    names=["store_id", "order_date"],
).to_frame(index=False)
calendar["order_date"] = pd.to_datetime(
    calendar["order_date"]
).dt.strftime("%Y-%m-%d")

group_counts = group_counts.reset_index()
group_counts["order_date"] = group_counts["order_date"].astype(str)

calendar = calendar.merge(
    group_counts,
    on=["store_id", "order_date"],
    how="left",
)

for group in ["control", "free_delivery"]:
    if group not in calendar.columns:
        calendar[group] = 0
    calendar[group] = calendar[group].fillna(0)

calendar["total_orders"] = calendar["control"] + calendar["free_delivery"]

control_share = (users["experiment_group"] == "control").mean()
treatment_share = (users["experiment_group"] == "free_delivery").mean()

calendar["control_cost"] = np.where(
    calendar["total_orders"] > 0,
    store_cost_per_night * calendar["control"] / calendar["total_orders"],
    store_cost_per_night * control_share,
)
calendar["free_delivery_cost"] = np.where(
    calendar["total_orders"] > 0,
    store_cost_per_night * calendar["free_delivery"] / calendar["total_orders"],
    store_cost_per_night * treatment_share,
)

control_store_cost = calendar["control_cost"].sum()
treatment_store_cost = calendar["free_delivery_cost"].sum()

print("\n========== STORE COST AUDIT ==========")
print(f"Night-enabled stores: {len(night_stores)}")
print(f"Calendar nights: {len(night_dates)}")
print(f"Total fixed store cost: {money(total_store_cost)}")
print(f"Control allocation: {money(control_store_cost)}")
print(f"Free-delivery allocation: {money(treatment_store_cost)}")
print(
    "Allocation check: "
    + money(control_store_cost + treatment_store_cost)
)

if not np.isclose(
    control_store_cost + treatment_store_cost,
    total_store_cost,
    atol=0.01,
):
    raise ValueError("Allocated store cost does not reconcile to total fixed cost.")

# ----------------------------
# 8. FINAL CONTRIBUTION SUMMARY
# ----------------------------
variable_totals = results.groupby("experiment_group")[
    "variable_contribution"
].sum()

summary["variable_contribution"] = variable_totals
summary["allocated_store_cost"] = pd.Series(
    {
        "control": control_store_cost,
        "free_delivery": treatment_store_cost,
    }
)
summary["total_contribution"] = (
    summary["variable_contribution"] - summary["allocated_store_cost"]
)
summary["variable_CM_per_user"] = (
    summary["variable_contribution"] / summary["assigned_users"]
)
summary["total_CM_per_user"] = (
    summary["total_contribution"] / summary["assigned_users"]
)
summary["total_CM_per_order"] = (
    summary["total_contribution"] / summary["total_night_orders"]
)

print("\n========== FINAL EXPERIMENT PROFITABILITY ==========")
print(summary.round(4).to_string())

print("\nAccounting note: allocated fixed store costs are shared overhead,")
print("not a causal experiment effect. Use variable contribution per assigned")
print("user as the primary group-level contribution comparison.")

# ----------------------------
# 9. WEEKLY NOVELTY ANALYSIS
# ----------------------------
night_orders["week"] = (
    pd.to_datetime(night_orders["order_date"])
    .dt.to_period("W")
    .astype(str)
)

weekly_counts = night_orders.groupby(
    ["week", "experiment_group"]
).size().unstack(fill_value=0)

for group in ["control", "free_delivery"]:
    if group not in weekly_counts.columns:
        weekly_counts[group] = 0

weekly_counts["control_orders_per_user"] = (
    weekly_counts["control"] / group_sizes["control"]
)
weekly_counts["free_delivery_orders_per_user"] = (
    weekly_counts["free_delivery"] / group_sizes["free_delivery"]
)

weekly_counts["lift_percent"] = np.where(
    weekly_counts["control_orders_per_user"] != 0,
    (
        weekly_counts["free_delivery_orders_per_user"]
        / weekly_counts["control_orders_per_user"] - 1
    ) * 100,
    np.nan,
)

print("\n========== WEEKLY NOVELTY ANALYSIS ==========")
print(
    weekly_counts[
        [
            "control_orders_per_user",
            "free_delivery_orders_per_user",
            "lift_percent",
        ]
    ].round(4).to_string()
)

# ----------------------------
# 10. FINAL EXPERIMENT SUMMARY
# ----------------------------
orders_lift = (
    summary.loc["free_delivery", "orders_per_user"]
    / summary.loc["control", "orders_per_user"] - 1
) * 100

conversion_lift_pp = (
    summary.loc["free_delivery", "conversion_rate"]
    - summary.loc["control", "conversion_rate"]
) * 100

variable_cm_difference = (
    summary.loc["free_delivery", "variable_CM_per_user"]
    - summary.loc["control", "variable_CM_per_user"]
)

print("\n========== EXPERIMENT SUMMARY ==========")
print(f"Orders per assigned user lift: {orders_lift:.2f}%")
print(f"Conversion difference: {conversion_lift_pp:.3f} percentage points")
print(
    "Variable contribution difference per assigned user: "
    + money(variable_cm_difference)
)
print(
    "Interpretation: assess the increase in night-order frequency together "
    "with conversion, AOV and variable contribution. A higher order count "
    "alone does not establish that free delivery is profitable."
)
