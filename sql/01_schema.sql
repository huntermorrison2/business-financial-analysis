-- 01_schema.sql
-- Larkspur Home & Outdoor Co. (fictional) - business performance analytics model.
-- SQLite dialect. Ports to PostgreSQL / SQL Server with minor changes to date functions
-- (substr/strftime/julianday -> DATE_TRUNC/EXTRACT/date arithmetic).
--
-- Layer 1: clean source tables (loaded from data/clean/*.csv by scripts/03_run_analysis.py)
-- Layer 2: assumptions table (one row) used by the financial definitions
-- Layer 3: analysis views (line-level and order-level P&L, customer dimension)

DROP VIEW IF EXISTS v_customers;
DROP VIEW IF EXISTS v_orders;
DROP VIEW IF EXISTS v_order_lines;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS marketing_spend;
DROP TABLE IF EXISTS operating_expenses;
DROP TABLE IF EXISTS assumptions;

CREATE TABLE customers (
    customer_id          TEXT PRIMARY KEY,
    signup_date          TEXT,            -- ISO date; NULL/'' for a few sign-ups with no valid date
    acquisition_channel  TEXT NOT NULL,   -- Paid Search | Paid Social | Organic | Email/Referral | Wholesale Rep
    region               TEXT NOT NULL,
    segment              TEXT NOT NULL    -- Consumer | Wholesale
);

CREATE TABLE products (
    sku           TEXT PRIMARY KEY,
    product_name  TEXT NOT NULL,
    category      TEXT NOT NULL,
    unit_cost     REAL NOT NULL,
    list_price    REAL NOT NULL
);

CREATE TABLE orders (
    order_id       TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL REFERENCES customers(customer_id),
    order_date     TEXT NOT NULL,          -- ISO date
    channel        TEXT NOT NULL,          -- Online | Wholesale
    region         TEXT NOT NULL,          -- ship-to region
    discount_pct   REAL NOT NULL,          -- 0.15 = 15% off every line
    shipping_cost  REAL NOT NULL,          -- outbound freight paid by the company
    returned       INTEGER NOT NULL        -- 1 = returned and fully refunded
);

CREATE TABLE order_items (
    order_id    TEXT NOT NULL REFERENCES orders(order_id),
    sku         TEXT NOT NULL REFERENCES products(sku),
    qty         INTEGER NOT NULL,
    unit_price  REAL NOT NULL,
    PRIMARY KEY (order_id, sku)
);

CREATE TABLE marketing_spend (
    month    TEXT NOT NULL,    -- YYYY-MM
    channel  TEXT NOT NULL,
    spend    REAL NOT NULL,
    PRIMARY KEY (month, channel)
);

CREATE TABLE operating_expenses (
    month        TEXT NOT NULL,
    category     TEXT NOT NULL,
    subcategory  TEXT NOT NULL,
    amount       REAL NOT NULL,
    PRIMARY KEY (month, category, subcategory)
);

-- Business assumptions agreed with Finance (documented so every margin number is reproducible).
CREATE TABLE assumptions (
    as_of_date                  TEXT,   -- last day of closed books
    return_writeoff_rate        REAL,   -- share of returned goods that cannot be resold
    return_freight_multiplier   REAL    -- return label cost as a multiple of outbound freight
);
INSERT INTO assumptions VALUES ('2026-11-30', 0.35, 1.0);

CREATE INDEX ix_orders_customer ON orders(customer_id, order_date);
CREATE INDEX ix_items_sku ON order_items(sku);

-- ---------------------------------------------------------------------------
-- v_order_lines: one row per order line with a full line-level P&L.
-- Order-level discount applies to every line; order freight is allocated to lines
-- by each line's share of the order's gross sales.
-- ---------------------------------------------------------------------------
CREATE VIEW v_order_lines AS
WITH lines AS (
    SELECT oi.order_id, oi.sku, p.product_name, p.category, oi.qty, oi.unit_price, p.unit_cost,
           oi.qty * oi.unit_price                                   AS gross_sales,
           o.discount_pct, o.shipping_cost, o.returned,
           SUM(oi.qty * oi.unit_price) OVER (PARTITION BY oi.order_id) AS order_gross
    FROM order_items oi
    JOIN orders   o ON o.order_id = oi.order_id
    JOIN products p ON p.sku = oi.sku
)
SELECT l.order_id, l.sku, l.product_name, l.category, l.qty, l.unit_price, l.returned,
       l.gross_sales,
       l.gross_sales * l.discount_pct                                    AS discount_amt,
       l.gross_sales * (1 - l.discount_pct)                              AS net_sales,
       CASE WHEN l.returned = 1 THEN l.gross_sales * (1 - l.discount_pct) ELSE 0 END AS refund_amt,
       CASE WHEN l.returned = 1 THEN 0 ELSE l.gross_sales * (1 - l.discount_pct) END AS net_revenue,
       l.qty * l.unit_cost                                               AS full_cogs,
       l.qty * l.unit_cost * CASE WHEN l.returned = 1 THEN a.return_writeoff_rate ELSE 1 END AS product_cogs,
       l.shipping_cost * l.gross_sales / l.order_gross                   AS outbound_freight,
       l.shipping_cost * l.gross_sales / l.order_gross
           * (1 + l.returned * a.return_freight_multiplier)              AS freight,
       -- gross profit after discounts, returns, write-offs and freight
       CASE WHEN l.returned = 1 THEN 0 ELSE l.gross_sales * (1 - l.discount_pct) END
         - l.qty * l.unit_cost * CASE WHEN l.returned = 1 THEN a.return_writeoff_rate ELSE 1 END
         - l.shipping_cost * l.gross_sales / l.order_gross * (1 + l.returned * a.return_freight_multiplier)
                                                                         AS gross_profit,
       -- gross profit lost because the line was returned (what it would have earned minus what it did earn)
       CASE WHEN l.returned = 1 THEN
             l.gross_sales * (1 - l.discount_pct)
           - l.qty * l.unit_cost * (1 - a.return_writeoff_rate)
           + l.shipping_cost * l.gross_sales / l.order_gross * a.return_freight_multiplier
            ELSE 0 END                                                   AS return_margin_cost
FROM lines l
CROSS JOIN assumptions a;

-- ---------------------------------------------------------------------------
-- v_orders: one row per order with customer attributes, P&L totals, the
-- customer's order sequence and the discount band.
-- ---------------------------------------------------------------------------
CREATE VIEW v_orders AS
WITH totals AS (
    SELECT order_id,
           SUM(qty) AS units, COUNT(*) AS lines,
           SUM(gross_sales) AS gross_sales, SUM(discount_amt) AS discount_amt, SUM(net_sales) AS net_sales,
           SUM(refund_amt) AS refund_amt, SUM(net_revenue) AS net_revenue,
           SUM(full_cogs) AS full_cogs, SUM(product_cogs) AS product_cogs,
           SUM(outbound_freight) AS outbound_freight, SUM(freight) AS freight,
           SUM(gross_profit) AS gross_profit, SUM(return_margin_cost) AS return_margin_cost
    FROM v_order_lines
    GROUP BY order_id
)
SELECT o.order_id, o.customer_id, o.order_date,
       substr(o.order_date, 1, 7)                                   AS year_month,
       CAST(substr(o.order_date, 1, 4) AS INTEGER)                  AS year,
       substr(o.order_date, 1, 4) || '-Q' || ((CAST(substr(o.order_date, 6, 2) AS INTEGER) + 2) / 3) AS year_quarter,
       CAST(substr(o.order_date, 6, 2) AS INTEGER)                  AS month_num,
       o.channel AS sales_channel, o.region, o.discount_pct, o.returned,
       c.acquisition_channel, c.segment, c.signup_date,
       CASE WHEN o.discount_pct = 0     THEN '0%'
            WHEN o.discount_pct < 0.10  THEN '1-9%'
            WHEN o.discount_pct < 0.15  THEN '10-14%'
            WHEN o.discount_pct < 0.20  THEN '15-19%'
            WHEN o.discount_pct < 0.25  THEN '20-24%'
            ELSE '25%+' END                                         AS discount_band,
       t.units, t.lines, t.gross_sales, t.discount_amt, t.net_sales, t.refund_amt, t.net_revenue,
       t.full_cogs, t.product_cogs, t.outbound_freight, t.freight, t.gross_profit, t.return_margin_cost,
       ROW_NUMBER() OVER (PARTITION BY o.customer_id ORDER BY o.order_date, o.order_id) AS customer_order_seq,
       CASE WHEN ROW_NUMBER() OVER (PARTITION BY o.customer_id ORDER BY o.order_date, o.order_id) = 1
             AND c.signup_date >= '2024-01-01' THEN 1 ELSE 0 END    AS is_new_customer_order
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN totals    t ON t.order_id = o.order_id;

-- ---------------------------------------------------------------------------
-- v_customers: customer dimension with first/second order dates and cohort.
-- Only customers who signed up on/after 2024-01-01 and ordered are "new" and get a cohort.
-- ---------------------------------------------------------------------------
CREATE VIEW v_customers AS
WITH seq AS (
    SELECT customer_id,
           MIN(order_date) AS first_order_date,
           MIN(CASE WHEN customer_order_seq = 2 THEN order_date END) AS second_order_date,
           COUNT(*) AS lifetime_orders,
           SUM(net_revenue) AS lifetime_revenue,
           SUM(gross_profit) AS lifetime_gross_profit
    FROM v_orders
    GROUP BY customer_id
)
SELECT c.customer_id, c.signup_date, c.acquisition_channel, c.region, c.segment,
       s.first_order_date, s.second_order_date,
       COALESCE(s.lifetime_orders, 0) AS lifetime_orders,
       COALESCE(s.lifetime_revenue, 0) AS lifetime_revenue,
       COALESCE(s.lifetime_gross_profit, 0) AS lifetime_gross_profit,
       CASE WHEN c.signup_date >= '2024-01-01' AND s.first_order_date IS NOT NULL THEN 1 ELSE 0 END AS is_new_customer,
       CASE WHEN c.signup_date >= '2024-01-01' AND s.first_order_date IS NOT NULL
            THEN substr(s.first_order_date, 1, 4) || '-Q' || ((CAST(substr(s.first_order_date, 6, 2) AS INTEGER) + 2) / 3)
       END AS cohort_quarter,
       CAST(julianday(s.second_order_date) - julianday(s.first_order_date) AS INTEGER) AS days_to_second_order
FROM customers c
LEFT JOIN seq s ON s.customer_id = c.customer_id;
