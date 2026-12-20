-- 04_dashboard_feeds.sql
-- Pre-aggregated feeds for docs/index.html (written into docs/data.js by scripts/03_run_analysis.py).
-- Grain is chosen so the browser can filter by Year, Acquisition channel and Region by summing rows.
-- Distinct-count metrics (repeat-customer rate, cohorts) are pre-computed for every filter combination.

-- Orders cube: month x acquisition channel x ship-to region
-- @name orders_cube
SELECT year_month AS m, acquisition_channel AS ch, region AS rg,
       COUNT(*) AS orders,
       ROUND(SUM(gross_sales), 2) AS gross,
       ROUND(SUM(discount_amt), 2) AS disc,
       ROUND(SUM(net_sales), 2) AS net_sales,
       ROUND(SUM(net_revenue), 2) AS rev,
       ROUND(SUM(gross_profit), 2) AS gp,
       SUM(returned) AS returns,
       SUM(is_new_customer_order) AS new_orders,
       ROUND(SUM(CASE WHEN is_new_customer_order = 1 THEN net_revenue ELSE 0 END), 2) AS new_rev
FROM fact_orders
GROUP BY year_month, acquisition_channel, region;

-- Category cube: year x channel x region x category
-- @name category_cube
SELECT o.year AS y, o.acquisition_channel AS ch, o.region AS rg, l.category AS cat,
       ROUND(SUM(l.net_revenue), 2) AS rev,
       ROUND(SUM(l.gross_profit), 2) AS gp
FROM fact_order_lines l JOIN fact_orders o ON o.order_id = l.order_id
GROUP BY o.year, o.acquisition_channel, o.region, l.category;

-- Discount band cube (consumer orders): year x channel x region x band
-- @name discount_cube
SELECT year AS y, acquisition_channel AS ch, region AS rg, discount_band AS band,
       COUNT(*) AS orders,
       ROUND(SUM(net_revenue), 2) AS rev,
       ROUND(SUM(gross_profit), 2) AS gp
FROM fact_orders
WHERE segment = 'Consumer'
GROUP BY year, acquisition_channel, region, discount_band;

-- Repeat-customer rate for every Year x Channel x Region combination (including 'All')
-- @name repeat_rate
WITH base AS (
    SELECT customer_id, CAST(year AS TEXT) AS y, acquisition_channel AS ch, region AS rg,
           is_new_customer_order AS is_new
    FROM fact_orders
),
expanded AS (   -- every order counted once per filter combination it belongs to (8 = 2 x 2 x 2)
    SELECT customer_id, is_new, y,     ch,    rg    FROM base UNION ALL
    SELECT customer_id, is_new, 'All', ch,    rg    FROM base UNION ALL
    SELECT customer_id, is_new, y,     'All', rg    FROM base UNION ALL
    SELECT customer_id, is_new, y,     ch,    'All' FROM base UNION ALL
    SELECT customer_id, is_new, 'All', 'All', rg    FROM base UNION ALL
    SELECT customer_id, is_new, 'All', ch,    'All' FROM base UNION ALL
    SELECT customer_id, is_new, y,     'All', 'All' FROM base UNION ALL
    SELECT customer_id, is_new, 'All', 'All', 'All' FROM base
)
SELECT y, ch, rg,
       COUNT(DISTINCT customer_id) AS customers,
       COUNT(DISTINCT CASE WHEN is_new = 0 THEN customer_id END) AS repeat_customers
FROM expanded
GROUP BY y, ch, rg;

-- Cohorts: first-order quarter x channel x customer region, with counts so the page can pool them
-- @name cohort_cube
SELECT cohort_quarter AS q, acquisition_channel AS ch, region AS rg,
       COUNT(*) AS n,
       SUM(CASE WHEN days_to_second_order <= 90  THEN 1 ELSE 0 END) AS r90,
       SUM(CASE WHEN days_to_second_order <= 180 THEN 1 ELSE 0 END) AS r180,
       SUM(CASE WHEN days_to_second_order <= 365 THEN 1 ELSE 0 END) AS r365
FROM dim_customers
WHERE is_new_customer = 1
GROUP BY cohort_quarter, acquisition_channel, region;

-- Last first-order date in each cohort quarter (decides whether a window is complete)
-- @name cohort_bounds
SELECT cohort_quarter AS q, MAX(first_order_date) AS last_day,
       CAST(julianday('2026-11-30') - julianday(MAX(first_order_date)) AS INTEGER) AS days_observed
FROM dim_customers WHERE is_new_customer = 1
GROUP BY cohort_quarter;

-- CAC inputs: spend and new customers by year x channel
-- @name cac
WITH s AS (SELECT substr(month, 1, 4) AS y, channel AS ch, SUM(spend) AS spend FROM marketing_spend GROUP BY 1, 2),
     n AS (SELECT substr(first_order_date, 1, 4) AS y, acquisition_channel AS ch, COUNT(*) AS new_customers
           FROM dim_customers WHERE is_new_customer = 1 GROUP BY 1, 2)
SELECT s.y, s.ch, ROUND(s.spend, 2) AS spend, n.new_customers
FROM s JOIN n ON n.y = s.y AND n.ch = s.ch;

-- Company P&L by month (opex is company-level and is not split by channel or region)
-- @name pnl_monthly
SELECT year_month AS m, revenue AS rev, gross_profit AS gp, marketing, payroll, fulfillment,
       rent_facilities AS rent, software_it AS software, g_and_a AS ga, total_opex AS opex,
       operating_profit AS op
FROM (
    SELECT r.year_month, ROUND(r.revenue, 2) AS revenue, ROUND(r.gp, 2) AS gross_profit,
           ROUND(SUM(CASE WHEN x.category = 'Marketing' THEN x.amount ELSE 0 END), 2) AS marketing,
           ROUND(SUM(CASE WHEN x.category = 'Payroll' THEN x.amount ELSE 0 END), 2) AS payroll,
           ROUND(SUM(CASE WHEN x.category = 'Fulfillment' THEN x.amount ELSE 0 END), 2) AS fulfillment,
           ROUND(SUM(CASE WHEN x.category = 'Rent & Facilities' THEN x.amount ELSE 0 END), 2) AS rent_facilities,
           ROUND(SUM(CASE WHEN x.category = 'Software & IT' THEN x.amount ELSE 0 END), 2) AS software_it,
           ROUND(SUM(CASE WHEN x.category = 'G&A' THEN x.amount ELSE 0 END), 2) AS g_and_a,
           ROUND(SUM(x.amount), 2) AS total_opex,
           ROUND(r.gp - SUM(x.amount), 2) AS operating_profit
    FROM (SELECT year_month, SUM(net_revenue) AS revenue, SUM(gross_profit) AS gp FROM fact_orders GROUP BY year_month) r
    JOIN operating_expenses x ON x.month = r.year_month
    GROUP BY r.year_month
)
ORDER BY m;
