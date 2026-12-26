import streamlit as st
import pandas as pd
import plotly.express as px
import sqlite3
from pathlib import Path
import json

# =========================================
# PAGE CONFIGURATION
# =========================================

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    page_icon="🌙",
    layout="wide"
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "zippto.db"

# =========================================
# DATABASE CONNECTION
# =========================================

@st.cache_data
def load_data():

    connection = sqlite3.connect(DB_PATH)

    orders = pd.read_sql_query(
        "SELECT * FROM delivered_orders",
        connection
    )

    refunds = pd.read_sql_query(
        "SELECT * FROM refunds",
        connection
    )

    stores = pd.read_sql_query(
        "SELECT * FROM stores",
        connection
    )

    experiment = pd.read_sql_query(
        "SELECT * FROM experiment_assignment",
        connection
    )

    rider_cost = pd.read_sql_query(
        "SELECT * FROM cost_rider_by_hour",
        connection
    )

    connection.close()

    # Load cost configuration
    with open(BASE_DIR / "cost_sheet.json", "r") as file:
        cost_sheet = json.load(file)

    # Convert timestamps to IST
    orders["created_at_ist"] = pd.to_datetime(
        orders["created_at_ist"],
        errors="coerce",
        utc=True
    )

    orders["created_at_ist"] = (
        orders["created_at_ist"]
        .dt.tz_convert("Asia/Kolkata")
    )

    orders["order_hour"] = (
        orders["created_at_ist"].dt.hour
    )

    orders["period"] = orders["order_hour"].apply(
        lambda x: "Night" if 0 <= x < 4 else "Day"
    )

    orders["order_date"] = (
        orders["created_at_ist"].dt.date
    )

    return orders, refunds, stores, experiment, rider_cost, cost_sheet


orders, refunds, stores, experiment, rider_cost, cost_sheet = load_data()

# =========================================
# SIDEBAR
# =========================================

st.sidebar.title("🌙 Zippto Night Owl")

st.sidebar.markdown(
    "### Business Intelligence Dashboard"
)

page = st.sidebar.radio(
    "Navigate",
    [
        "Executive Overview",
        "Revenue Analysis",
        "Night vs Day",
        "Profitability",
        "Customer & Experiment"
    ]
)

st.sidebar.markdown("---")
st.sidebar.caption("Analysis period: 28 Sep 2026 onwards")

cities = ["All Cities"] + sorted(orders["city"].dropna().unique())

selected_city = st.sidebar.selectbox(
    "Select City",
    cities
)

filtered = orders[
    orders["created_at_ist"] >= "2026-09-28"
].copy()

if selected_city != "All Cities":
    filtered = filtered[
        filtered["city"] == selected_city
    ]

# =========================================
# HEADER
# =========================================

st.title("🌙 Zippto Night Owl")
st.subheader("Are Late-Night Orders Making or Losing Money?")

st.markdown(
    "An interactive business intelligence dashboard "
    "analysing midnight grocery delivery performance."
)

st.markdown("---")

# =========================================
# EXECUTIVE OVERVIEW
# =========================================

if page == "Executive Overview":

    st.header("Executive Overview")

    # Q1: Delivered orders across all 16 weeks
    total_orders = len(orders)

    total_gmv = filtered["gmv"].sum()

    night_orders = filtered[
        filtered["period"] == "Night"
    ]

    night_percentage = (
        len(night_orders) / len(filtered) * 100
        if len(filtered) else 0
)

    avg_order_value = filtered["gmv"].mean()

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Delivered Orders",
        f"{total_orders:,}"
    )

    c2.metric(
        "Gross Merchandise Value",
        f"₹{total_gmv:,.0f}"
    )

    c3.metric(
        "Night Order Share",
        f"{night_percentage:.2f}%"
    )

    c4.metric(
        "Average Order Value",
        f"₹{avg_order_value:,.2f}"
    )

    st.markdown("---")

    col1, col2 = st.columns(2)

    with col1:

        period_data = (
            filtered.groupby("period")
            .size()
            .reset_index(name="orders")
        )

        fig = px.pie(
            period_data,
            names="period",
            values="orders",
            title="Night vs Day Order Distribution",
            hole=0.45
        )

        st.plotly_chart(fig, use_container_width=True)

    with col2:

        city_data = (
            filtered.groupby("city")["gmv"]
            .sum()
            .reset_index()
            .sort_values("gmv", ascending=False)
        )

        fig = px.bar(
            city_data,
            x="city",
            y="gmv",
            title="GMV by City",
            labels={"gmv": "GMV (₹)", "city": "City"}
        )

        st.plotly_chart(fig, use_container_width=True)

    st.info(
        "Business insight: Night orders represent a smaller "
        "share of total orders. Their profitability requires "
        "separate investigation."
    )

# =========================================
# REVENUE ANALYSIS
# =========================================

elif page == "Revenue Analysis":

    st.header("Revenue Analysis")

    # Calculate gross GMV and orders by city
    city_revenue = (
        filtered.groupby("city")
        .agg(
            total_gmv=("gmv", "sum"),
            total_discount=("discount", "sum"),
            total_orders=("order_id", "count")
        )
        .reset_index()
    )

    # Calculate refunded GMV by original order city
    refund_filtered = refunds.copy()

    refund_filtered["created_at_ist_original"] = pd.to_datetime(
        refund_filtered["created_at_ist_original"],
        errors="coerce"
    )

    refund_filtered = refund_filtered[
        refund_filtered["created_at_ist_original"] >= "2026-09-28"
    ]

    refund_filtered = (
        refund_filtered.groupby("city_original")["gmv"]
        .sum()
        .abs()
        .reset_index()
    )

    refund_filtered.rename(
        columns={
            "city_original": "city",
            "gmv": "refunded_gmv"
        },
        inplace=True
    )

    # Merge refunds with city revenue
    city_revenue = city_revenue.merge(
        refund_filtered,
        on="city",
        how="left"
    )

    city_revenue["refunded_gmv"] = (
        city_revenue["refunded_gmv"].fillna(0)
    )

    # Calculate net GMV
    city_revenue["net_gmv"] = (
        city_revenue["total_gmv"]
        - city_revenue["refunded_gmv"]
    )

    # Calculate average order value
    city_revenue["average_order_value"] = (
        city_revenue["total_gmv"]
        / city_revenue["total_orders"]
    )

    # Rank cities by net GMV
    city_revenue = city_revenue.sort_values(
        "net_gmv",
        ascending=False
    )

    # Gross GMV chart
    fig = px.bar(
        city_revenue,
        x="city",
        y="total_gmv",
        color="city",
        title="Gross Merchandise Value by City"
    )

    st.plotly_chart(fig, use_container_width=True)

    # Average order value chart
    fig = px.bar(
        city_revenue,
        x="city",
        y="average_order_value",
        color="city",
        title="Average Order Value by City"
    )

    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Revenue Summary")

    st.dataframe(
        city_revenue,
        use_container_width=True,
        hide_index=True
    )

# =========================================
# NIGHT VS DAY
# =========================================

elif page == "Night vs Day":

    st.header("Night vs Day Performance")

    period_summary = (
        filtered.groupby("period")
        .agg(
            total_orders=("order_id", "count"),
            average_gmv=("gmv", "mean"),
            on_time_percentage=(
                "delivered_minutes",
                lambda x: (
                    x <= filtered.loc[x.index, "promised_minutes"]
                ).mean() * 100
            )
        )
        .reset_index()
    )

    col1, col2 = st.columns(2)

    with col1:

        fig = px.bar(
            period_summary,
            x="period",
            y="average_gmv",
            color="period",
            title="Average Order Value"
        )

        st.plotly_chart(fig, use_container_width=True)

    with col2:

        fig = px.bar(
            period_summary,
            x="period",
            y="on_time_percentage",
            color="period",
            title="On-Time Delivery Percentage"
        )

        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Performance Table")

    st.dataframe(
        period_summary,
        use_container_width=True,
        hide_index=True
    )

# =========================================
# PROFITABILITY
# =========================================

elif page == "Profitability":

    st.header("Contribution Margin Analysis")

    # Select orders since launch
    profit_orders = filtered.copy()

    # Calculate revenue after discounts
    profit_orders["net_goods_revenue"] = (
        profit_orders["gmv"] - profit_orders["discount"]
    ) * cost_sheet["gross_margin_on_goods"]

    profit_orders["net_revenue"] = (
        profit_orders["net_goods_revenue"]
        + profit_orders["delivery_fee"]
    )

    # Join rider cost using actual order hour
    profit_orders = profit_orders.merge(
        rider_cost,
        left_on="order_hour",
        right_on="hour",
        how="left"
    )

    # Calculate variable costs
    profit_orders["packaging_cost"] = (
        cost_sheet["packaging_cost_per_order"]
    )

    profit_orders["contribution_before_store"] = (
        profit_orders["net_revenue"]
        - profit_orders["rider_cost_per_order"]
        - profit_orders["packaging_cost"]
    )

    # Identify cities included in the current dashboard filter
    selected_cities = profit_orders["city"].unique()

    # Select night-enabled stores in those cities
    night_stores = stores[
        (stores["night_enabled"] == 1)
        & (stores["city"].isin(selected_cities))
    ].copy()

    # Count all nights from launch to the end of the dataset
    launch_date = pd.Timestamp("2026-09-28").date()
    last_date = max(orders["order_date"])

    night_dates = pd.date_range(
        start=launch_date,
        end=last_date,
        freq="D"
    ).date

    store_nights = len(night_stores) * len(night_dates)

    total_store_cost = (
        store_nights
        * cost_sheet["night_store_cost_per_store_per_night_inr"]
    )

    # Separate day and night orders
    night_orders = profit_orders[
        profit_orders["period"] == "Night"
    ]

    day_orders = profit_orders[
        profit_orders["period"] == "Day"
    ]

    # Calculate day contribution margin
    day_margin = (
        day_orders["contribution_before_store"].sum()
        / len(day_orders)
        if len(day_orders) else 0
    )

    # Calculate night contribution margin
    night_margin = (
        (
            night_orders["contribution_before_store"].sum()
            - total_store_cost
        )
        / len(night_orders)
        if len(night_orders) else 0
    )

    # Display contribution margin metrics
    margin_data = pd.DataFrame({
        "Period": ["Day", "Night"],
        "Contribution Margin": [day_margin, night_margin]
    })

    c1, c2 = st.columns(2)

    c1.metric(
        "Day Contribution / Order",
        f"₹{day_margin:,.2f}"
    )

    c2.metric(
        "Night Contribution / Order",
        f"₹{night_margin:,.2f}"
    )

    fig = px.bar(
        margin_data,
        x="Period",
        y="Contribution Margin",
        color="Period",
        title="Contribution Margin per Order",
        text="Contribution Margin"
    )

    fig.add_hline(y=0, line_dash="dash")

    st.plotly_chart(fig, use_container_width=True)

    # City-wise night contribution margin
    city_results = []

    for city in night_orders["city"].unique():

        city_orders = night_orders[
            night_orders["city"] == city
        ]

        city_stores = night_stores[
            night_stores["city"] == city
        ]

        city_store_cost = (
            len(city_stores)
            * len(night_dates)
            * cost_sheet[
                "night_store_cost_per_store_per_night_inr"
            ]
        )

        city_margin = (
            city_orders["contribution_before_store"].sum()
            - city_store_cost
        ) / len(city_orders)

        city_results.append({
            "City": city,
            "Night Margin": city_margin
        })

    city_margin = pd.DataFrame(city_results)

    if not city_margin.empty:

        city_margin = city_margin.sort_values(
            "Night Margin"
        )

        fig = px.bar(
            city_margin,
            x="City",
            y="Night Margin",
            color="Night Margin",
            title="Night Contribution Margin by City",
            text="Night Margin"
        )

        fig.add_hline(y=0, line_dash="dash")

        st.plotly_chart(fig, use_container_width=True)

        st.dataframe(
            city_margin,
            use_container_width=True,
            hide_index=True
        )

    st.info(
        "Contribution margin includes goods margin, delivery fee, "
        "rider cost, packaging cost, and night-store operating cost. "
        "Night-store costs include store-nights with zero orders."
    )

# =========================================
# CUSTOMER AND EXPERIMENT
# =========================================

elif page == "Customer & Experiment":

    st.header("Customer Behaviour & Experiment")

    # Night repeat customer analysis
    night_orders = filtered[
        filtered["period"] == "Night"
    ].copy()

    night_customers = (
        night_orders.groupby("customer_id")
        .size()
    )

    total_customers = len(night_customers)

    repeat_customers = (
        night_customers >= 2
    ).sum()

    repeat_rate = (
        repeat_customers / total_customers * 100
        if total_customers else 0
    )

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Night Customers",
        f"{total_customers:,}"
    )

    c2.metric(
        "Repeat Customers",
        f"{repeat_customers:,}"
    )

    c3.metric(
        "Night Repeat Rate",
        f"{repeat_rate:.2f}%"
    )

    st.markdown("---")

    # Free delivery experiment
    st.subheader("Free Delivery Experiment")

    st.caption(
        "Experiment results use all cities because customer "
        "assignments are not linked to a specific city."
    )

    # Keep assignments made since launch
    assignments = experiment[
        experiment["assigned_at"] >= "2026-09-28"
    ].copy()

    # Count night orders for each assigned customer
    night_order_counts = (
        night_orders.groupby("customer_id")
        .size()
        .reset_index(name="night_orders")
    )

    # Include users with zero night orders
    experiment_results = assignments.merge(
        night_order_counts,
        on="customer_id",
        how="left"
    )

    experiment_results["night_orders"] = (
        experiment_results["night_orders"].fillna(0)
    )

    # Calculate orders per assigned user
    experiment_summary = (
        experiment_results.groupby("experiment_group")
        .agg(
            assigned_users=("customer_id", "nunique"),
            night_orders=("night_orders", "sum")
        )
        .reset_index()
    )

    experiment_summary["orders_per_user"] = (
        experiment_summary["night_orders"]
        / experiment_summary["assigned_users"]
    )

    experiment_summary["Experiment Group"] = (
        experiment_summary["experiment_group"].replace({
            "control": "Control",
            "free_delivery": "Free Delivery"
        })
    )

    control_value = experiment_summary.loc[
        experiment_summary["experiment_group"] == "control",
        "orders_per_user"
    ]

    free_value = experiment_summary.loc[
        experiment_summary["experiment_group"] == "free_delivery",
        "orders_per_user"
    ]

    control_rate = (
        control_value.iloc[0] if len(control_value) else 0
    )

    free_rate = (
        free_value.iloc[0] if len(free_value) else 0
    )

    lift = (
        (free_rate - control_rate) / control_rate * 100
        if control_rate else 0
    )

    # Display experiment KPIs
    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Control Orders / User",
        f"{control_rate:.4f}"
    )

    c2.metric(
        "Free Delivery Orders / User",
        f"{free_rate:.4f}"
    )

    c3.metric(
        "Measured Lift",
        f"{lift:.2f}%"
    )

    # Experiment chart
    fig = px.bar(
        experiment_summary,
        x="Experiment Group",
        y="orders_per_user",
        color="Experiment Group",
        title="Night Orders Per Assigned User",
        text="orders_per_user"
    )

    fig.update_traces(
        texttemplate="%{text:.4f}",
        textposition="outside"
    )

    st.plotly_chart(fig, use_container_width=True)

    # Experiment data table
    st.subheader("Experiment Summary")

    st.dataframe(
        experiment_summary[
            [
                "Experiment Group",
                "assigned_users",
                "night_orders",
                "orders_per_user"
            ]
        ],
        use_container_width=True,
        hide_index=True
    )

    st.success(
        f"Free-delivery group showed a measured "
        f"{lift:.2f}% change in night orders per assigned user."
    )

# =========================================
# FOOTER
# =========================================

st.markdown("---")

st.caption(
    "Zippto Night Owl | Data Analytics Project | "
    "Python • SQL • Pandas • Streamlit • Plotly"
)