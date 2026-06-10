"""Governed diagnostic query compilation."""

from northwind_agent.sql.models import CompiledQuery

DECLINING_ENGAGEMENT = "declining_customer_engagement"
PRODUCT_RESTOCK_RISK = "product_restock_risk"


def compile_declining_engagement(limit: int = 200) -> CompiledQuery:
    """Compile the governed six-month engagement comparison."""

    if not 1 <= limit <= 200:
        raise ValueError("Diagnostic row limit must be between 1 and 200")
    statement = f"""
WITH bounds AS (
    SELECT (MAX(orders.order_date) + INTERVAL '1 day')::date AS current_end
    FROM public.orders
),
periods AS (
    SELECT bounds.current_end,
           (bounds.current_end - INTERVAL '6 months')::date AS current_start,
           (bounds.current_end - INTERVAL '12 months')::date AS prior_start
    FROM bounds
),
customer_activity AS (
    SELECT customers.company_name AS customer,
           COUNT(DISTINCT orders.order_id) FILTER (
               WHERE orders.order_date >= periods.prior_start
                 AND orders.order_date < periods.current_start
           ) AS prior_order_count,
           COUNT(DISTINCT orders.order_id) FILTER (
               WHERE orders.order_date >= periods.current_start
                 AND orders.order_date < periods.current_end
           ) AS current_order_count,
           ROUND(COALESCE(SUM(
               order_details.unit_price::numeric
               * order_details.quantity
               * (1 - order_details.discount::numeric)
           ) FILTER (
               WHERE orders.order_date >= periods.prior_start
                 AND orders.order_date < periods.current_start
           ), 0), 2) AS prior_net_revenue,
           ROUND(COALESCE(SUM(
               order_details.unit_price::numeric
               * order_details.quantity
               * (1 - order_details.discount::numeric)
           ) FILTER (
               WHERE orders.order_date >= periods.current_start
                 AND orders.order_date < periods.current_end
           ), 0), 2) AS current_net_revenue,
           periods.prior_start,
           periods.current_start,
           periods.current_end
    FROM public.customers
    CROSS JOIN periods
    LEFT JOIN public.orders
      ON orders.customer_id = customers.customer_id
     AND orders.order_date >= periods.prior_start
     AND orders.order_date < periods.current_end
    LEFT JOIN public.order_details
      ON order_details.order_id = orders.order_id
    GROUP BY customers.company_name,
             periods.prior_start,
             periods.current_start,
             periods.current_end
)
SELECT customer_activity.customer,
       customer_activity.prior_order_count,
       customer_activity.current_order_count,
       customer_activity.current_order_count
           - customer_activity.prior_order_count AS order_count_change,
       customer_activity.prior_net_revenue,
       customer_activity.current_net_revenue,
       customer_activity.current_net_revenue
           - customer_activity.prior_net_revenue AS revenue_change,
       customer_activity.prior_start,
       customer_activity.current_start,
       customer_activity.current_end
FROM customer_activity
WHERE customer_activity.prior_order_count > 0
  AND customer_activity.current_order_count < customer_activity.prior_order_count
ORDER BY order_count_change ASC, revenue_change ASC, customer ASC
LIMIT {limit}
""".strip()
    return CompiledQuery(
        statement=statement,
        required_tables={
            "public.customers",
            "public.orders",
            "public.order_details",
        },
        output_columns=[
            "customer",
            "prior_order_count",
            "current_order_count",
            "order_count_change",
            "prior_net_revenue",
            "current_net_revenue",
            "revenue_change",
            "prior_start",
            "current_start",
            "current_end",
        ],
    )


def compile_product_restock_risk(limit: int = 200) -> CompiledQuery:
    """Compile the governed product restock-risk diagnostic."""

    if not 1 <= limit <= 200:
        raise ValueError("Diagnostic row limit must be between 1 and 200")
    statement = f"""
SELECT products.product_name AS product,
       suppliers.company_name AS supplier,
       products.units_in_stock,
       products.units_on_order,
       products.reorder_level,
       products.reorder_level
           - products.units_in_stock
           - products.units_on_order AS stock_shortfall
FROM public.products
INNER JOIN public.suppliers
  ON products.supplier_id = suppliers.supplier_id
WHERE products.discontinued = 0
  AND products.units_in_stock + products.units_on_order
      <= products.reorder_level
ORDER BY stock_shortfall DESC, product ASC
LIMIT {limit}
""".strip()
    return CompiledQuery(
        statement=statement,
        required_tables={"public.products", "public.suppliers"},
        output_columns=[
            "product",
            "supplier",
            "units_in_stock",
            "units_on_order",
            "reorder_level",
            "stock_shortfall",
        ],
    )
