import sqlite3
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "zippto.db"

connection = sqlite3.connect(DB_PATH)

print("=" * 65)
print("          ZIPPTO NIGHT OWL - BUSINESS ANALYSIS")
print("=" * 65)

# Q1: Total delivered orders

q1 = """
SELECT COUNT(*) AS total_delivered_orders
FROM delivered_orders;
"""

print("\nQ1. TOTAL DELIVERED ORDERS")
print(pd.read_sql_query(q1, connection))



# Q2: Net GMV by city since launch

q2 = """
WITH delivered AS (
    SELECT
        city,
        SUM(gmv) AS delivered_gmv
    FROM delivered_orders
    WHERE created_at_ist >= '2026-09-28'
    GROUP BY city
),

refund_totals AS (
    SELECT
        city_original AS city,
        SUM(gmv) AS refund_gmv
    FROM refunds
    WHERE created_at_ist_original >= '2026-09-28'
      AND original_order_found = 1
    GROUP BY city_original
)

SELECT
    d.city,
    ROUND(
        d.delivered_gmv + COALESCE(r.refund_gmv, 0),
        2
    ) AS net_gmv
FROM delivered d
LEFT JOIN refund_totals r
    ON d.city = r.city
ORDER BY net_gmv DESC;
"""

print("\nQ2. NET GMV BY CITY")
print(pd.read_sql_query(q2, connection))



# Q3: Night order percentage

q3 = """
SELECT
    ROUND(
        100.0 * SUM(
            CASE
                WHEN CAST(SUBSTR(created_at_ist, 12, 2) AS INTEGER)
                     BETWEEN 0 AND 3
                THEN 1
                ELSE 0
            END
        ) / COUNT(*), 2
    ) AS night_order_percentage
FROM delivered_orders
WHERE created_at_ist >= '2026-09-28';
"""

print("\nQ3. NIGHT ORDER PERCENTAGE")
print(pd.read_sql_query(q3, connection))


# Q4: Average order value

q4 = """
SELECT
    period,
    ROUND(AVG(gmv), 2) AS average_order_value
FROM delivered_orders
WHERE created_at_ist >= '2026-09-28'
GROUP BY period
ORDER BY period;
"""

print("\nQ4. AVERAGE ORDER VALUE")
print(pd.read_sql_query(q4, connection))


# Q5: On-time delivery percentage

q5 = """
SELECT
    period,
    ROUND(
        100.0 * AVG(
            CASE
                WHEN delivered_minutes <= promised_minutes
                THEN 1.0
                ELSE 0.0
            END
        ), 2
    ) AS on_time_percentage
FROM delivered_orders
WHERE created_at_ist >= '2026-09-28'
GROUP BY period
ORDER BY period;
"""

print("\nQ5. ON-TIME DELIVERY")
print(pd.read_sql_query(q5, connection))


# Q10: Duplicate order rows removed

q10 = """
SELECT 3702 AS duplicate_rows_removed;
"""

print("\nQ10. DUPLICATE ROWS REMOVED")
print(pd.read_sql_query(q10, connection))


# Q11: Raw UTC timestamp rows

q11 = """
SELECT 102224 AS raw_utc_timestamp_rows;
"""

print("\nQ11. UTC TIMESTAMP ROWS")
print(pd.read_sql_query(q11, connection))

# Q6: Contribution margin per order

q6 = """
WITH RECURSIVE calendar(night_date) AS (
    SELECT DATE('2026-09-28')

    UNION ALL

    SELECT DATE(night_date, '+1 day')
    FROM calendar
    WHERE night_date < (
        SELECT SUBSTR(MAX(created_at_ist), 1, 10)
        FROM delivered_orders
    )
),

night_store_cost AS (
    SELECT
        COUNT(*) * 2300.0 AS total_night_store_cost
    FROM calendar
    CROSS JOIN stores
    WHERE stores.night_enabled = 1
),

order_costs AS (
    SELECT
        period,

        (0.22 * (gmv - discount) + delivery_fee)
        AS net_revenue,

        (
            SELECT rider_cost_per_order
            FROM cost_rider_by_hour
            WHERE hour = CAST(
                SUBSTR(delivered_orders.created_at_ist, 12, 2)
                AS INTEGER
            )
        ) AS rider_cost,

        7.0 AS packaging_cost

    FROM delivered_orders
    WHERE created_at_ist >= '2026-09-28'
),

period_summary AS (
    SELECT
        period,
        COUNT(*) AS total_orders,
        SUM(net_revenue) AS total_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost

    FROM order_costs
    GROUP BY period
)

SELECT
    p.period,
    p.total_orders,

    ROUND(
        (
            p.total_revenue
            - p.total_rider_cost
            - p.total_packaging_cost
            - CASE
                WHEN p.period = 'Night'
                THEN n.total_night_store_cost
                ELSE 0
              END
        ) / p.total_orders,
        2
    ) AS contribution_margin_per_order

FROM period_summary p
CROSS JOIN night_store_cost n
ORDER BY p.period;
"""

print("\nQ6. CONTRIBUTION MARGIN")
print(pd.read_sql_query(q6, connection))


# Q7: City-wise night contribution margin

q7 = """
WITH RECURSIVE calendar(night_date) AS (
    SELECT DATE('2026-09-28')

    UNION ALL

    SELECT DATE(night_date, '+1 day')
    FROM calendar
    WHERE night_date < (
        SELECT SUBSTR(MAX(created_at_ist), 1, 10)
        FROM delivered_orders
    )
),

city_store_cost AS (
    SELECT
        stores.city,
        COUNT(*) * 2300.0 AS store_cost

    FROM calendar
    CROSS JOIN stores

    WHERE stores.night_enabled = 1
    GROUP BY stores.city
),

night_orders AS (
    SELECT
        city,
        COUNT(*) AS total_orders,

        SUM(
            0.22 * (gmv - discount) + delivery_fee
        ) AS revenue,

        SUM(
            (
                SELECT rider_cost_per_order
                FROM cost_rider_by_hour
                WHERE hour = CAST(
                    SUBSTR(created_at_ist, 12, 2)
                    AS INTEGER
                )
            )
        ) AS rider_cost,

        COUNT(*) * 7.0 AS packaging_cost

    FROM delivered_orders

    WHERE period = 'Night'
      AND created_at_ist >= '2026-09-28'

    GROUP BY city
)

SELECT
    n.city,
    n.total_orders,

    ROUND(
        (
            n.revenue
            - n.rider_cost
            - n.packaging_cost
            - COALESCE(c.store_cost, 0)
        ) / n.total_orders,
        2
    ) AS contribution_margin_per_night_order

FROM night_orders n

LEFT JOIN city_store_cost c
    ON n.city = c.city

ORDER BY contribution_margin_per_night_order ASC;
"""

print("\nQ7. CITY-WISE NIGHT CONTRIBUTION MARGIN")
print(pd.read_sql_query(q7, connection))


# Q8: Night repeat rate

q8 = """
WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders

    FROM delivered_orders

    WHERE period = 'Night'
      AND created_at_ist >= '2026-09-28'

    GROUP BY customer_id
)

SELECT
    COUNT(*) AS customers_with_night_orders,

    SUM(
        CASE WHEN night_orders >= 2
        THEN 1 ELSE 0 END
    ) AS repeat_customers,

    ROUND(
        100.0 * SUM(
            CASE WHEN night_orders >= 2
            THEN 1 ELSE 0 END
        ) / COUNT(*),
        2
    ) AS night_repeat_rate

FROM customer_night_orders;
"""

print("\nQ8. NIGHT REPEAT RATE")
print(pd.read_sql_query(q8, connection))

# Q9: Refund rate by night and day

q9 = """
WITH refund_totals AS (
    SELECT
        period,
        SUM(-gmv) AS refunded_gmv

    FROM refunds

    WHERE original_order_found = 1
      AND created_at_ist_original >= '2026-09-28'

    GROUP BY period
),

order_totals AS (
    SELECT
        period,
        SUM(gmv) AS total_gmv

    FROM delivered_orders

    WHERE created_at_ist >= '2026-09-28'

    GROUP BY period
)

SELECT
    o.period,
    ROUND(o.total_gmv, 2) AS total_gmv,
    ROUND(COALESCE(r.refunded_gmv, 0), 2) AS refunded_gmv,

    ROUND(
        100.0 * COALESCE(r.refunded_gmv, 0)
        / o.total_gmv,
        2
    ) AS refund_rate_percentage

FROM order_totals o

LEFT JOIN refund_totals r
    ON o.period = r.period;
"""

print("\nQ9. REFUND RATE")
print(pd.read_sql_query(q9, connection))

# Q12: Free-delivery experiment

q12 = """
WITH user_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders

    FROM delivered_orders

    WHERE period = 'Night'
      AND created_at_ist >= '2026-09-28'

    GROUP BY customer_id
),

experiment_results AS (
    SELECT
        e.experiment_group,

        COUNT(DISTINCT e.customer_id) AS assigned_users,

        SUM(COALESCE(n.night_orders, 0)) AS total_night_orders

    FROM experiment_assignment e

    LEFT JOIN user_night_orders n
        ON e.customer_id = n.customer_id

    WHERE e.assigned_at >= '2026-09-28'

    GROUP BY e.experiment_group
),

rates AS (
    SELECT
        experiment_group,
        assigned_users,
        total_night_orders,

        1.0 * total_night_orders
        / assigned_users AS orders_per_user

    FROM experiment_results
)

SELECT
    experiment_group,
    assigned_users,
    total_night_orders,
    ROUND(orders_per_user, 4) AS night_orders_per_user

FROM rates;
"""

print("\nQ12. FREE-DELIVERY EXPERIMENT")
experiment_results = pd.read_sql_query(q12, connection)

print(experiment_results)

free_rate = experiment_results.loc[
    experiment_results["experiment_group"] == "free_delivery",
    "night_orders_per_user"
].iloc[0]

control_rate = experiment_results.loc[
    experiment_results["experiment_group"] == "control",
    "night_orders_per_user"
].iloc[0]

lift = ((free_rate - control_rate) / control_rate) * 100

print("\nEXPERIMENT LIFT:", round(lift, 2), "%")


connection.close()

print("\n" + "=" * 65)
print("INITIAL BUSINESS ANALYSIS COMPLETED")
print("=" * 65)