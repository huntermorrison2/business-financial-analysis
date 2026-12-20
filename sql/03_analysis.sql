-- 03_analysis.sql
-- Business questions for Larkspur Home & Outdoor Co. (fictional), FY2024 - FY2026 YTD (as of 2026-11-30).
-- SQLite dialect (ports to PostgreSQL / SQL Server with minor date-function changes).
--
-- Each block starts with "-- @name <result_file>". scripts/03_run_analysis.py runs every block
-- and saves SELECT results to sql/results/<result_file>.csv.
--
-- Definitions (see sql/01_schema.sql):
--   Revenue      = net revenue after discounts and refunds for returned orders
--   Gross profit = revenue - product COGS (incl. 35% write-off of returned goods) - freight (incl. return freight)
--   FY2026 is year-to-date (Jan-Nov). Year-over-year comparisons for 2026 use Jan-Nov 2025 ("like-for-like").
--   TTM = trailing twelve months, Dec-2025 to Nov-2026, used to size recommendations on an annual basis.


-- ===========================================================================
-- 0. Materialize the analysis model once (views -> tables) so the queries below run fast.
-- ===========================================================================
-- @name build_fact_tables
DROP TABLE IF EXISTS fact_order_lines;
DROP TABLE IF EXISTS fact_orders;
DROP TABLE IF EXISTS dim_customers;
CREATE TABLE fact_order_lines AS SELECT * FROM v_order_lines;
CREATE TABLE fact_orders      AS SELECT * FROM v_orders;
CREATE TABLE dim_customers    AS SELECT * FROM v_customers;
CREATE INDEX ix_fo_cust  ON fact_orders(customer_id, order_date);
CREATE INDEX ix_fo_month ON fact_orders(year_month);
CREATE INDEX ix_fol_order ON fact_order_lines(order_id);


-- ===========================================================================
-- Q1. How is revenue trending month to month and versus the same month last year?
--     (LAG for MoM and YoY, running total for year-to-date)
-- ===========================================================================
-- @name q01_monthly_revenue
WITH m AS (
    SELECT year_month, year,
           SUM(net_revenue)  AS revenue,
           SUM(gross_profit) AS gross_profit,
           COUNT(*)          AS orders
    FROM fact_orders
    GROUP BY year_month, year
)
SELECT year_month,
       ROUND(revenue, 2)                                                        AS revenue,
       ROUND(gross_profit, 2)                                                   AS gross_profit,
       ROUND(gross_profit / revenue, 4)                                         AS gross_margin_pct,
       orders,
       ROUND(revenue / LAG(revenue) OVER (ORDER BY year_month) - 1, 4)          AS mom_growth,
       ROUND(LAG(revenue, 12) OVER (ORDER BY year_month), 2)                    AS revenue_same_month_ly,
       ROUND(revenue / LAG(revenue, 12) OVER (ORDER BY year_month) - 1, 4)      AS yoy_growth,
       ROUND(SUM(revenue) OVER (PARTITION BY year ORDER BY year_month
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2) AS ytd_revenue
FROM m
ORDER BY year_month;


-- ===========================================================================
-- Q2. Quarterly revenue and year-over-year growth (same quarter last year).
-- ===========================================================================
-- @name q02_quarterly_revenue
WITH q AS (
    SELECT year_quarter, SUM(net_revenue) AS revenue, SUM(gross_profit) AS gross_profit, COUNT(*) AS orders
    FROM fact_orders
    GROUP BY year_quarter
)
SELECT year_quarter,
       ROUND(revenue, 2) AS revenue,
       ROUND(gross_profit / revenue, 4) AS gross_margin_pct,
       orders,
       ROUND(LAG(revenue, 4) OVER (ORDER BY year_quarter), 2) AS revenue_same_quarter_ly,
       ROUND(revenue / LAG(revenue, 4) OVER (ORDER BY year_quarter) - 1, 4) AS yoy_growth,
       CASE WHEN year_quarter = '2026-Q4' THEN 'Partial quarter (Oct-Nov only)' END AS note
FROM q
ORDER BY year_quarter;


-- ===========================================================================
-- Q3. Summary P&L by period: revenue, COGS, gross profit, opex, operating profit.
--     Like-for-like Jan-Nov periods make FY2026 YTD comparable with 2025.
-- ===========================================================================
-- @name q03_pnl_by_period
WITH periods(period, sort_key, start_month, end_month) AS (
    VALUES ('FY2024',            1, '2024-01', '2024-12'),
           ('FY2025',            2, '2025-01', '2025-12'),
           ('Jan-Nov 2024',      3, '2024-01', '2024-11'),
           ('Jan-Nov 2025',      4, '2025-01', '2025-11'),
           ('FY2026 YTD (Jan-Nov)', 5, '2026-01', '2026-11'),
           ('TTM Dec-25 to Nov-26', 6, '2025-12', '2026-11')
),
rev AS (
    SELECT p.period, COUNT(*) AS orders,
           SUM(f.gross_sales) AS gross_sales, SUM(f.discount_amt) AS discounts, SUM(f.refund_amt) AS refunds,
           SUM(f.net_revenue) AS revenue, SUM(f.product_cogs) AS product_cogs, SUM(f.freight) AS freight,
           SUM(f.gross_profit) AS gross_profit
    FROM periods p
    JOIN fact_orders f ON f.year_month BETWEEN p.start_month AND p.end_month
    GROUP BY p.period
),
ox AS (
    SELECT p.period, SUM(x.amount) AS opex
    FROM periods p
    JOIN operating_expenses x ON x.month BETWEEN p.start_month AND p.end_month
    GROUP BY p.period
)
SELECT p.period, r.orders,
       ROUND(r.gross_sales, 2) AS gross_sales,
       ROUND(r.discounts, 2) AS discounts,
       ROUND(r.discounts / r.gross_sales, 4) AS discount_rate,
       ROUND(r.refunds, 2) AS refunds,
       ROUND(r.revenue, 2) AS revenue,
       ROUND(r.product_cogs, 2) AS product_cogs,
       ROUND(r.freight, 2) AS freight,
       ROUND(r.gross_profit, 2) AS gross_profit,
       ROUND(r.gross_profit / r.revenue, 4) AS gross_margin_pct,
       ROUND(o.opex, 2) AS operating_expenses,
       ROUND(r.gross_profit - o.opex, 2) AS operating_profit,
       ROUND((r.gross_profit - o.opex) / r.revenue, 4) AS operating_margin_pct,
       ROUND(r.revenue / r.orders, 2) AS aov
FROM periods p
JOIN rev r ON r.period = p.period
JOIN ox  o ON o.period = p.period
ORDER BY p.sort_key;


-- ===========================================================================
-- Q4. Monthly P&L with operating expenses pivoted by category (CASE) and a
--     3-month rolling operating margin (window frame).
-- ===========================================================================
-- @name q04_monthly_pnl
WITH rev AS (
    SELECT year_month, SUM(net_revenue) AS revenue, SUM(product_cogs + freight) AS cost_of_sales,
           SUM(gross_profit) AS gross_profit
    FROM fact_orders GROUP BY year_month
),
ox AS (
    SELECT month,
           SUM(CASE WHEN category = 'Marketing'         THEN amount ELSE 0 END) AS marketing,
           SUM(CASE WHEN category = 'Payroll'           THEN amount ELSE 0 END) AS payroll,
           SUM(CASE WHEN category = 'Fulfillment'       THEN amount ELSE 0 END) AS fulfillment,
           SUM(CASE WHEN category = 'Rent & Facilities' THEN amount ELSE 0 END) AS rent_facilities,
           SUM(CASE WHEN category = 'Software & IT'     THEN amount ELSE 0 END) AS software_it,
           SUM(CASE WHEN category = 'G&A'               THEN amount ELSE 0 END) AS g_and_a,
           SUM(amount) AS total_opex
    FROM operating_expenses GROUP BY month
)
SELECT r.year_month,
       ROUND(r.revenue, 2) AS revenue,
       ROUND(r.cost_of_sales, 2) AS cost_of_sales,
       ROUND(r.gross_profit, 2) AS gross_profit,
       ROUND(r.gross_profit / r.revenue, 4) AS gross_margin_pct,
       ROUND(o.marketing, 2) AS marketing, ROUND(o.payroll, 2) AS payroll, ROUND(o.fulfillment, 2) AS fulfillment,
       ROUND(o.rent_facilities, 2) AS rent_facilities, ROUND(o.software_it, 2) AS software_it,
       ROUND(o.g_and_a, 2) AS g_and_a, ROUND(o.total_opex, 2) AS total_opex,
       ROUND(r.gross_profit - o.total_opex, 2) AS operating_profit,
       ROUND((r.gross_profit - o.total_opex) / r.revenue, 4) AS operating_margin_pct,
       ROUND(SUM(r.gross_profit - o.total_opex) OVER w3 / SUM(r.revenue) OVER w3, 4) AS operating_margin_3mo_rolling
FROM rev r
JOIN ox o ON o.month = r.year_month
WINDOW w3 AS (ORDER BY r.year_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
ORDER BY r.year_month;


-- ===========================================================================
-- Q5. Which operating expense categories are growing faster than revenue?
--     Like-for-like Jan-Nov growth plus share of revenue.
-- ===========================================================================
-- @name q05_opex_by_category
WITH ox AS (
    SELECT category,
           SUM(CASE WHEN month BETWEEN '2024-01' AND '2024-12' THEN amount END) AS fy2024,
           SUM(CASE WHEN month BETWEEN '2025-01' AND '2025-12' THEN amount END) AS fy2025,
           SUM(CASE WHEN month BETWEEN '2025-01' AND '2025-11' THEN amount END) AS jan_nov_2025,
           SUM(CASE WHEN month BETWEEN '2026-01' AND '2026-11' THEN amount END) AS jan_nov_2026
    FROM operating_expenses GROUP BY category
),
rev AS (
    SELECT SUM(CASE WHEN year = 2024 THEN net_revenue END) AS fy2024,
           SUM(CASE WHEN year = 2025 THEN net_revenue END) AS fy2025,
           SUM(CASE WHEN year_month BETWEEN '2025-01' AND '2025-11' THEN net_revenue END) AS jan_nov_2025,
           SUM(CASE WHEN year_month BETWEEN '2026-01' AND '2026-11' THEN net_revenue END) AS jan_nov_2026
    FROM fact_orders
)
SELECT category,
       ROUND(ox.fy2024, 2) AS fy2024, ROUND(ox.fy2025, 2) AS fy2025, ROUND(ox.jan_nov_2026, 2) AS fy2026_ytd,
       ROUND(ox.fy2025 / ox.fy2024 - 1, 4) AS growth_fy25_vs_fy24,
       ROUND(ox.jan_nov_2026 / ox.jan_nov_2025 - 1, 4) AS growth_ytd26_vs_ytd25,
       ROUND(rev.fy2025 / rev.fy2024 - 1, 4) AS revenue_growth_fy25_vs_fy24,
       ROUND(rev.jan_nov_2026 / rev.jan_nov_2025 - 1, 4) AS revenue_growth_ytd26_vs_ytd25,
       ROUND(ox.fy2024 / rev.fy2024, 4) AS pct_of_revenue_fy2024,
       ROUND(ox.jan_nov_2026 / rev.jan_nov_2026, 4) AS pct_of_revenue_fy2026_ytd,
       RANK() OVER (ORDER BY ox.jan_nov_2026 / ox.jan_nov_2025 DESC) AS growth_rank
FROM ox CROSS JOIN rev
ORDER BY growth_rank;


-- ===========================================================================
-- Q6. Revenue and margin (after returns) by product category, ranked within each year.
-- ===========================================================================
-- @name q06_category_performance
WITH c AS (
    SELECT CAST(substr(o.order_date, 1, 4) AS INTEGER) AS year, l.category,
           SUM(l.net_sales) AS net_sales, SUM(l.net_revenue) AS revenue, SUM(l.gross_profit) AS gross_profit,
           SUM(l.refund_amt) AS refunds, SUM(l.return_margin_cost) AS return_margin_cost
    FROM fact_order_lines l JOIN fact_orders o ON o.order_id = l.order_id
    GROUP BY 1, 2
)
SELECT year, category,
       ROUND(revenue, 2) AS revenue,
       ROUND(revenue / SUM(revenue) OVER (PARTITION BY year), 4) AS revenue_share,
       ROUND(gross_profit, 2) AS gross_profit,
       ROUND(gross_profit / revenue, 4) AS gross_margin_pct,
       ROUND(refunds / net_sales, 4) AS return_rate_by_value,
       ROUND(return_margin_cost, 2) AS return_margin_cost,
       RANK() OVER (PARTITION BY year ORDER BY revenue DESC) AS revenue_rank,
       RANK() OVER (PARTITION BY year ORDER BY gross_profit / revenue DESC) AS margin_rank
FROM c
ORDER BY year, revenue_rank;


-- ===========================================================================
-- Q7. Regional performance: like-for-like (Jan-Nov) growth, margin, AOV, consumer discount rate, rank.
-- ===========================================================================
-- @name q07_region_performance
WITH r AS (
    SELECT region, year,
           SUM(net_revenue) AS revenue,
           SUM(CASE WHEN month_num <= 11 THEN net_revenue END) AS revenue_jan_nov,
           SUM(gross_profit) AS gross_profit, COUNT(*) AS orders,
           SUM(CASE WHEN segment = 'Consumer' THEN discount_amt END)
             / SUM(CASE WHEN segment = 'Consumer' THEN gross_sales END) AS consumer_discount_rate
    FROM fact_orders
    GROUP BY region, year
)
SELECT region, year,
       ROUND(revenue, 2) AS revenue,
       ROUND(revenue_jan_nov, 2) AS revenue_jan_nov,
       ROUND(revenue_jan_nov / LAG(revenue_jan_nov) OVER (PARTITION BY region ORDER BY year) - 1, 4) AS yoy_growth_jan_nov,
       ROUND(gross_profit / revenue, 4) AS gross_margin_pct,
       orders,
       ROUND(revenue / orders, 2) AS aov,
       ROUND(consumer_discount_rate, 4) AS consumer_discount_rate,
       RANK() OVER (PARTITION BY year ORDER BY revenue DESC) AS revenue_rank
FROM r
ORDER BY year, revenue_rank;


-- ===========================================================================
-- Q8. Revenue and margin by acquisition channel and sales channel.
-- ===========================================================================
-- @name q08_channel_performance
SELECT year, sales_channel, acquisition_channel,
       COUNT(*) AS orders,
       ROUND(SUM(net_revenue), 2) AS revenue,
       ROUND(SUM(net_revenue) / SUM(SUM(net_revenue)) OVER (PARTITION BY year), 4) AS revenue_share,
       ROUND(SUM(gross_profit) / SUM(net_revenue), 4) AS gross_margin_pct,
       ROUND(AVG(discount_pct), 4) AS avg_discount,
       ROUND(AVG(returned), 4) AS return_rate
FROM fact_orders
GROUP BY year, sales_channel, acquisition_channel
ORDER BY year, revenue DESC;


-- ===========================================================================
-- Q9. Top 10 products by revenue vs top 10 by gross profit (FY2026 YTD) - where do they differ?
-- ===========================================================================
-- @name q09_top_products
WITH p AS (
    SELECT l.sku, l.product_name, l.category,
           SUM(l.net_revenue) AS revenue, SUM(l.gross_profit) AS gross_profit, SUM(l.qty) AS units
    FROM fact_order_lines l JOIN fact_orders o ON o.order_id = l.order_id
    WHERE o.year = 2026
    GROUP BY l.sku, l.product_name, l.category
),
ranked AS (
    SELECT p.*,
           RANK() OVER (ORDER BY revenue DESC)      AS revenue_rank,
           RANK() OVER (ORDER BY gross_profit DESC) AS gross_profit_rank
    FROM p
)
SELECT sku, product_name, category, units,
       ROUND(revenue, 2) AS revenue, ROUND(gross_profit, 2) AS gross_profit,
       ROUND(gross_profit / revenue, 4) AS gross_margin_pct,
       revenue_rank, gross_profit_rank,
       CASE WHEN revenue_rank <= 10 AND gross_profit_rank <= 10 THEN 'Top 10 on both'
            WHEN revenue_rank <= 10 THEN 'Top 10 revenue only'
            ELSE 'Top 10 gross profit only' END AS list_membership
FROM ranked
WHERE revenue_rank <= 10 OR gross_profit_rank <= 10
ORDER BY revenue_rank;


-- ===========================================================================
-- Q10. Discount impact: margin by discount band and the shift in discount mix by year
--      (consumer orders only - wholesale volume discounts are contractual).
-- ===========================================================================
-- @name q10_discount_bands
WITH b AS (
    SELECT year, discount_band, COUNT(*) AS orders,
           SUM(gross_sales) AS gross_sales, SUM(discount_amt) AS discount_amt,
           SUM(net_revenue) AS revenue, SUM(gross_profit) AS gross_profit
    FROM fact_orders
    WHERE segment = 'Consumer'
    GROUP BY year, discount_band
)
SELECT year, discount_band, orders,
       ROUND(1.0 * orders / SUM(orders) OVER (PARTITION BY year), 4) AS share_of_orders,
       ROUND(revenue, 2) AS revenue,
       ROUND(discount_amt, 2) AS discount_amt,
       ROUND(gross_profit / revenue, 4) AS gross_margin_pct,
       ROUND(revenue / orders, 2) AS aov
FROM b
ORDER BY year, discount_band;

-- Same, all years pooled, plus the average discount rate per year
-- @name q10b_discount_summary
SELECT 'All years' AS period, discount_band, COUNT(*) AS orders,
       ROUND(SUM(net_revenue), 2) AS revenue,
       ROUND(SUM(gross_profit) / SUM(net_revenue), 4) AS gross_margin_pct
FROM fact_orders WHERE segment = 'Consumer'
GROUP BY discount_band
UNION ALL
SELECT 'FY' || year, 'Average discount (gross-sales weighted)', COUNT(*),
       ROUND(SUM(discount_amt) / SUM(gross_sales), 4), ROUND(SUM(gross_profit) / SUM(net_revenue), 4)
FROM fact_orders WHERE segment = 'Consumer'
GROUP BY year;


-- ===========================================================================
-- Q11. Returns: return rate and margin cost by category (all periods and TTM).
--      Margin before returns = what the lines would have earned if none were returned.
-- ===========================================================================
-- @name q11_returns_by_category
SELECT l.category,
       COUNT(DISTINCT l.order_id) AS orders_with_category,
       ROUND(1.0 * COUNT(DISTINCT CASE WHEN l.returned = 1 THEN l.order_id END) / COUNT(DISTINCT l.order_id), 4) AS return_rate_orders,
       ROUND(SUM(l.refund_amt), 2) AS refunds,
       ROUND(SUM(l.return_margin_cost), 2) AS return_margin_cost,
       ROUND(SUM(CASE WHEN o.year_month BETWEEN '2025-12' AND '2026-11' THEN l.return_margin_cost ELSE 0 END), 2) AS return_margin_cost_ttm,
       ROUND((SUM(l.net_sales) - SUM(l.full_cogs) - SUM(l.outbound_freight)) / SUM(l.net_sales), 4) AS margin_before_returns,
       ROUND(SUM(l.gross_profit) / SUM(l.net_revenue), 4) AS margin_after_returns,
       ROUND(SUM(l.net_revenue), 2) AS revenue
FROM fact_order_lines l JOIN fact_orders o ON o.order_id = l.order_id
WHERE o.segment = 'Consumer'
GROUP BY l.category
ORDER BY return_rate_orders DESC;


-- ===========================================================================
-- Q12. New vs returning customer revenue by quarter.
-- ===========================================================================
-- @name q12_new_vs_returning
SELECT year_quarter,
       ROUND(SUM(CASE WHEN is_new_customer_order = 1 THEN net_revenue ELSE 0 END), 2) AS new_customer_revenue,
       ROUND(SUM(CASE WHEN is_new_customer_order = 0 THEN net_revenue ELSE 0 END), 2) AS returning_customer_revenue,
       ROUND(SUM(CASE WHEN is_new_customer_order = 0 THEN net_revenue ELSE 0 END) / SUM(net_revenue), 4) AS returning_share,
       SUM(is_new_customer_order) AS new_customers,
       COUNT(DISTINCT customer_id) AS active_customers
FROM fact_orders
GROUP BY year_quarter
ORDER BY year_quarter;


-- ===========================================================================
-- Q13. Customer acquisition and CAC by channel and year (spend / new customers),
--      with the year-over-year change in CAC.
-- ===========================================================================
-- @name q13_cac_by_channel
WITH spend AS (
    SELECT CAST(substr(month, 1, 4) AS INTEGER) AS year, channel, SUM(spend) AS spend
    FROM marketing_spend GROUP BY 1, 2
),
newc AS (
    SELECT CAST(substr(first_order_date, 1, 4) AS INTEGER) AS year, acquisition_channel AS channel,
           COUNT(*) AS new_customers
    FROM dim_customers WHERE is_new_customer = 1
    GROUP BY 1, 2
)
SELECT s.year, s.channel,
       ROUND(s.spend, 2) AS spend,
       n.new_customers,
       ROUND(s.spend / n.new_customers, 2) AS cac,
       ROUND((s.spend / n.new_customers) / LAG(s.spend / n.new_customers) OVER (PARTITION BY s.channel ORDER BY s.year) - 1, 4) AS cac_yoy_change
FROM spend s JOIN newc n ON n.year = s.year AND n.channel = s.channel
ORDER BY s.channel, s.year;


-- ===========================================================================
-- Q14. Cohort retention: % of new customers (by first-order quarter and channel)
--      who ordered again within 90 / 180 / 365 days. NULL = window not yet complete.
-- ===========================================================================
-- @name q14_cohort_retention
WITH c AS (
    SELECT cohort_quarter, acquisition_channel, customer_id, first_order_date, days_to_second_order,
           MAX(first_order_date) OVER (PARTITION BY cohort_quarter) AS cohort_last_day
    FROM dim_customers
    WHERE is_new_customer = 1
)
SELECT cohort_quarter, acquisition_channel, COUNT(*) AS new_customers,
       CASE WHEN julianday(MAX(cohort_last_day)) + 90  <= julianday('2026-11-30')
            THEN ROUND(AVG(CASE WHEN days_to_second_order <= 90  THEN 1.0 ELSE 0 END), 4) END AS repeat_90d,
       CASE WHEN julianday(MAX(cohort_last_day)) + 180 <= julianday('2026-11-30')
            THEN ROUND(AVG(CASE WHEN days_to_second_order <= 180 THEN 1.0 ELSE 0 END), 4) END AS repeat_180d,
       CASE WHEN julianday(MAX(cohort_last_day)) + 365 <= julianday('2026-11-30')
            THEN ROUND(AVG(CASE WHEN days_to_second_order <= 365 THEN 1.0 ELSE 0 END), 4) END AS repeat_365d
FROM c
GROUP BY cohort_quarter, acquisition_channel
ORDER BY cohort_quarter, acquisition_channel;

-- Channel summary over customers whose full window has elapsed (first order on/before as-of minus N days)
-- @name q14b_retention_by_channel
SELECT acquisition_channel,
       COUNT(*) AS new_customers,
       ROUND(AVG(CASE WHEN first_order_date <= date('2026-11-30', '-90 days')
                      THEN CASE WHEN days_to_second_order <= 90 THEN 1.0 ELSE 0 END END), 4) AS repeat_90d,
       ROUND(AVG(CASE WHEN first_order_date <= date('2026-11-30', '-180 days')
                      THEN CASE WHEN days_to_second_order <= 180 THEN 1.0 ELSE 0 END END), 4) AS repeat_180d,
       ROUND(AVG(CASE WHEN first_order_date <= date('2026-11-30', '-365 days')
                      THEN CASE WHEN days_to_second_order <= 365 THEN 1.0 ELSE 0 END END), 4) AS repeat_365d
FROM dim_customers
WHERE is_new_customer = 1
GROUP BY acquisition_channel
ORDER BY repeat_365d DESC;


-- ===========================================================================
-- Q15. Average order value by segment and year (and units per order).
-- ===========================================================================
-- @name q15_aov
SELECT year, segment, COUNT(*) AS orders,
       ROUND(SUM(net_sales) / COUNT(*), 2) AS aov_before_returns,
       ROUND(SUM(net_revenue) / COUNT(*), 2) AS aov,
       ROUND(AVG(units), 2) AS units_per_order,
       ROUND(AVG(discount_pct), 4) AS avg_discount
FROM fact_orders
GROUP BY year, segment
ORDER BY segment, year;


-- ===========================================================================
-- Q16. Seasonality index by calendar month (FY2024-FY2025 full years):
--      average revenue in the month / average monthly revenue. 1.00 = typical month.
-- ===========================================================================
-- @name q16_seasonality_index
WITH m AS (
    SELECT year, month_num, SUM(net_revenue) AS revenue
    FROM fact_orders WHERE year IN (2024, 2025)
    GROUP BY year, month_num
),
yr AS (SELECT year, AVG(revenue) AS avg_month FROM m GROUP BY year)
SELECT m.month_num,
       ROUND(AVG(m.revenue), 2) AS avg_revenue,
       ROUND(AVG(m.revenue / yr.avg_month), 3) AS seasonality_index,
       CASE WHEN m.month_num IN (10, 11, 12) THEN 'Q4' ELSE '' END AS quarter_flag
FROM m JOIN yr ON yr.year = m.year
GROUP BY m.month_num
ORDER BY m.month_num;


-- ===========================================================================
-- Q17. Unit economics by acquisition channel: 365-day gross profit per new customer
--      vs CAC (customers acquired Jan-2024 to Nov-2025, so the full year is observed).
-- ===========================================================================
-- @name q17_ltv_cac
WITH cohort AS (
    SELECT customer_id, acquisition_channel, first_order_date
    FROM dim_customers
    WHERE is_new_customer = 1 AND first_order_date <= '2025-11-30'
),
value365 AS (
    SELECT c.acquisition_channel, c.customer_id,
           SUM(o.net_revenue) AS rev365, SUM(o.gross_profit) AS gp365, COUNT(*) AS orders365
    FROM cohort c
    JOIN fact_orders o ON o.customer_id = c.customer_id
     AND julianday(o.order_date) - julianday(c.first_order_date) <= 365
    GROUP BY c.acquisition_channel, c.customer_id
),
spend AS (
    SELECT channel, SUM(spend) AS spend FROM marketing_spend
    WHERE month BETWEEN '2024-01' AND '2025-11' GROUP BY channel
)
SELECT v.acquisition_channel,
       COUNT(*) AS new_customers,
       ROUND(AVG(v.orders365), 3) AS orders_per_customer_365d,
       ROUND(AVG(v.rev365), 2) AS revenue_per_customer_365d,
       ROUND(AVG(v.gp365), 2) AS gross_profit_per_customer_365d,
       ROUND(s.spend / COUNT(*), 2) AS cac,
       ROUND(AVG(v.gp365) / (s.spend / COUNT(*)), 2) AS gp365_to_cac
FROM value365 v JOIN spend s ON s.channel = v.acquisition_channel
GROUP BY v.acquisition_channel
ORDER BY gp365_to_cac DESC;


-- ===========================================================================
-- Q18. Wholesale vs consumer: margin, order size and retention.
-- ===========================================================================
-- @name q18_segment_comparison
WITH seg AS (
    SELECT segment,
           COUNT(*) AS orders, COUNT(DISTINCT customer_id) AS customers,
           SUM(net_revenue) AS revenue, SUM(gross_profit) AS gross_profit
    FROM fact_orders WHERE year_month BETWEEN '2025-12' AND '2026-11'
    GROUP BY segment
),
ret AS (   -- customers active in FY2025: % who ordered again in the following 180 days
    SELECT c.segment,
           AVG(CASE WHEN EXISTS (SELECT 1 FROM fact_orders o2
                                  WHERE o2.customer_id = c.customer_id
                                    AND o2.order_date > c.last_2025
                                    AND julianday(o2.order_date) - julianday(c.last_2025) <= 180)
                    THEN 1.0 ELSE 0 END) AS reorder_within_180d
    FROM (SELECT customer_id, segment, MAX(order_date) AS last_2025
          FROM fact_orders WHERE year = 2025 GROUP BY customer_id, segment) c
    GROUP BY c.segment
)
SELECT s.segment,
       s.orders, s.customers,
       ROUND(s.revenue, 2) AS revenue_ttm,
       ROUND(s.revenue / SUM(s.revenue) OVER (), 4) AS revenue_share,
       ROUND(s.gross_profit / s.revenue, 4) AS gross_margin_pct,
       ROUND(s.revenue / s.orders, 2) AS aov,
       ROUND(1.0 * s.orders / s.customers, 2) AS orders_per_customer_ttm,
       ROUND(r.reorder_within_180d, 4) AS reorder_within_180d_of_last_2025_order
FROM seg s JOIN ret r ON r.segment = s.segment
ORDER BY revenue_ttm DESC;


-- ===========================================================================
-- Q19. Fulfillment cost per order vs revenue per order by quarter
--      (is fulfillment scaling with the business?).
-- ===========================================================================
-- @name q19_fulfillment_unit_cost
WITH q AS (
    SELECT year_quarter, COUNT(*) AS orders, SUM(net_revenue) AS revenue
    FROM fact_orders GROUP BY year_quarter
),
f AS (
    SELECT substr(month, 1, 4) || '-Q' || ((CAST(substr(month, 6, 2) AS INTEGER) + 2) / 3) AS year_quarter,
           SUM(amount) AS fulfillment
    FROM operating_expenses WHERE category = 'Fulfillment'
    GROUP BY 1
)
SELECT q.year_quarter, q.orders,
       ROUND(f.fulfillment, 2) AS fulfillment_cost,
       ROUND(f.fulfillment / q.orders, 2) AS fulfillment_cost_per_order,
       ROUND(f.fulfillment / q.revenue, 4) AS fulfillment_pct_of_revenue,
       ROUND((f.fulfillment / q.orders) / LAG(f.fulfillment / q.orders, 4) OVER (ORDER BY q.year_quarter) - 1, 4) AS cost_per_order_yoy
FROM q JOIN f ON f.year_quarter = q.year_quarter
ORDER BY q.year_quarter;


-- ===========================================================================
-- Q20. Recommendation 1 sizing - cap consumer discounts at 20% (TTM basis).
--      Orders that used a >20% discount either pay the capped price or do not happen.
--      The share that would not happen is unknown, so three scenarios are shown;
--      the 20% row is the base case used in the report. Returned orders earn nothing either way.
-- ===========================================================================
-- @name q20_rec_discount_cap
WITH params(cap) AS (VALUES (0.20)),
scenarios(lost_order_share, scenario) AS (VALUES (0.10, 'Low volume loss'), (0.20, 'Base case'), (0.30, 'High volume loss')),
deep AS (
    SELECT f.*
    FROM fact_orders f
    WHERE f.segment = 'Consumer' AND f.year_month BETWEEN '2025-12' AND '2026-11'
      AND f.discount_pct > (SELECT cap FROM params)
),
calc AS (
    SELECT COUNT(*) AS orders,
           SUM(gross_sales) AS gross_sales,
           SUM(discount_amt) AS discount_amt,
           SUM(discount_amt) / SUM(gross_sales) AS avg_discount,
           SUM(gross_profit) AS current_gross_profit,
           -- extra margin per kept, non-returned order = gross sales x (actual discount - cap)
           SUM(CASE WHEN returned = 0 THEN gross_sales * (discount_pct - (SELECT cap FROM params)) ELSE 0 END) AS recovered_discount
    FROM deep
)
SELECT s.scenario, c.orders,
       ROUND(c.gross_sales, 2) AS gross_sales,
       ROUND(c.avg_discount, 4) AS avg_discount,
       ROUND(c.discount_amt, 2) AS discount_amt,
       ROUND(c.current_gross_profit, 2) AS current_gross_profit,
       ROUND(c.recovered_discount, 2) AS recovered_discount_if_all_kept,
       s.lost_order_share,
       ROUND(c.recovered_discount * (1 - s.lost_order_share), 2) AS gain_on_kept_orders,
       ROUND(c.current_gross_profit * s.lost_order_share, 2) AS gross_profit_lost_on_dropped_orders,
       ROUND(c.recovered_discount * (1 - s.lost_order_share) - c.current_gross_profit * s.lost_order_share, 2) AS net_gross_profit_impact
FROM calc c CROSS JOIN scenarios s
ORDER BY s.lost_order_share;


-- ===========================================================================
-- Q21. Recommendation 2 sizing - move 30% of TTM Paid Social spend to Paid Search.
--      Paid Search marginal CAC assumed 25% above its TTM average (diminishing returns).
--      Value per customer = 365-day gross profit from Q17.
-- ===========================================================================
-- @name q21_rec_channel_shift
WITH params AS (SELECT 0.30 AS shift_share, 1.25 AS marginal_cac_multiplier),
ttm AS (
    SELECT m.channel, SUM(m.spend) AS spend,
           (SELECT COUNT(*) FROM dim_customers d
             WHERE d.is_new_customer = 1 AND d.acquisition_channel = m.channel
               AND d.first_order_date BETWEEN '2025-12-01' AND '2026-11-30') AS new_customers
    FROM marketing_spend m
    WHERE m.month BETWEEN '2025-12' AND '2026-11' AND m.channel IN ('Paid Social', 'Paid Search')
    GROUP BY m.channel
),
value AS (
    SELECT c.acquisition_channel AS channel, AVG(v.gp) AS gp365
    FROM dim_customers c
    JOIN (SELECT o.customer_id, SUM(o.gross_profit) AS gp
            FROM fact_orders o JOIN dim_customers d ON d.customer_id = o.customer_id
           WHERE julianday(o.order_date) - julianday(d.first_order_date) <= 365
           GROUP BY o.customer_id) v ON v.customer_id = c.customer_id
    WHERE c.is_new_customer = 1 AND c.first_order_date <= '2025-11-30'
    GROUP BY c.acquisition_channel
),
x AS (
    SELECT so.spend AS social_spend, so.new_customers AS social_new, so.spend / so.new_customers AS social_cac,
           se.spend / se.new_customers AS search_cac,
           (SELECT gp365 FROM value WHERE channel = 'Paid Social') AS social_gp365,
           (SELECT gp365 FROM value WHERE channel = 'Paid Search') AS search_gp365
    FROM ttm so JOIN ttm se ON so.channel = 'Paid Social' AND se.channel = 'Paid Search'
)
SELECT ROUND(social_spend, 2) AS social_spend_ttm,
       ROUND(social_cac, 2) AS social_cac_ttm,
       ROUND(search_cac, 2) AS search_cac_ttm,
       ROUND(search_cac * p.marginal_cac_multiplier, 2) AS search_marginal_cac,
       ROUND(social_spend * p.shift_share, 2) AS spend_moved,
       ROUND(social_spend * p.shift_share / social_cac, 0) AS social_customers_forgone,
       ROUND(social_spend * p.shift_share / (search_cac * p.marginal_cac_multiplier), 0) AS search_customers_gained,
       ROUND(social_gp365, 2) AS social_gp365_per_customer,
       ROUND(search_gp365, 2) AS search_gp365_per_customer,
       ROUND(social_spend * p.shift_share / (search_cac * p.marginal_cac_multiplier) * search_gp365
           - social_spend * p.shift_share / social_cac * social_gp365, 2) AS net_gross_profit_impact
FROM x CROSS JOIN params p;


-- ===========================================================================
-- Q22. Recommendation 3 sizing - cut Outdoor Furniture returns by one third (TTM basis).
-- ===========================================================================
-- @name q22_rec_furniture_returns
WITH params AS (SELECT 1.0 / 3 AS reduction),
f AS (
    SELECT COUNT(DISTINCT l.order_id) AS orders,
           COUNT(DISTINCT CASE WHEN l.returned = 1 THEN l.order_id END) AS returned_orders,
           SUM(l.net_revenue) AS revenue, SUM(l.gross_profit) AS gross_profit,
           SUM(l.return_margin_cost) AS return_margin_cost
    FROM fact_order_lines l JOIN fact_orders o ON o.order_id = l.order_id
    WHERE l.category = 'Outdoor Furniture' AND o.segment = 'Consumer'
      AND o.year_month BETWEEN '2025-12' AND '2026-11'
),
other AS (
    SELECT 1.0 * COUNT(DISTINCT CASE WHEN l.returned = 1 THEN l.order_id END) / COUNT(DISTINCT l.order_id) AS rate
    FROM fact_order_lines l JOIN fact_orders o ON o.order_id = l.order_id
    WHERE o.segment = 'Consumer' AND o.year_month BETWEEN '2025-12' AND '2026-11'
      AND l.order_id NOT IN (SELECT order_id FROM fact_order_lines WHERE category = 'Outdoor Furniture')
)
SELECT f.orders, f.returned_orders,
       ROUND(1.0 * f.returned_orders / f.orders, 4) AS furniture_return_rate,
       ROUND(other.rate, 4) AS other_orders_return_rate,
       ROUND(1.0 * f.returned_orders / f.orders * (1 - p.reduction), 4) AS target_return_rate,
       ROUND(f.revenue, 2) AS revenue_ttm,
       ROUND(f.gross_profit / f.revenue, 4) AS gross_margin_after_returns,
       ROUND(f.return_margin_cost, 2) AS return_margin_cost_ttm,
       ROUND(f.return_margin_cost / f.returned_orders, 2) AS margin_cost_per_return,
       ROUND(f.return_margin_cost * p.reduction, 2) AS net_gross_profit_impact,
       ROUND((f.gross_profit + f.return_margin_cost * p.reduction) / f.revenue, 4) AS gross_margin_if_achieved
FROM f CROSS JOIN other CROSS JOIN params p;


-- ===========================================================================
-- Q23. Headline KPIs by period (used by the report and to cross-check the dashboard).
--      Repeat-customer rate = % of customers buying in the period who are returning customers
--      (an order that is not their first, or signed up before 2024).
-- ===========================================================================
-- @name q23_kpis_by_period
WITH periods(period, sort_key, start_month, end_month) AS (
    VALUES ('FY2024', 1, '2024-01', '2024-12'), ('FY2025', 2, '2025-01', '2025-12'),
           ('Jan-Nov 2025', 3, '2025-01', '2025-11'), ('FY2026 YTD (Jan-Nov)', 4, '2026-01', '2026-11')
)
SELECT p.period,
       ROUND(SUM(f.net_revenue), 2) AS revenue,
       ROUND(SUM(f.gross_profit) / SUM(f.net_revenue), 4) AS gross_margin_pct,
       ROUND(SUM(f.net_revenue) / COUNT(*), 2) AS aov,
       COUNT(DISTINCT f.customer_id) AS active_customers,
       ROUND(1.0 * COUNT(DISTINCT CASE WHEN f.is_new_customer_order = 0 THEN f.customer_id END)
             / COUNT(DISTINCT f.customer_id), 4) AS repeat_customer_rate,
       ROUND(AVG(f.returned), 4) AS return_rate
FROM periods p
JOIN fact_orders f ON f.year_month BETWEEN p.start_month AND p.end_month
GROUP BY p.period
ORDER BY p.sort_key;
