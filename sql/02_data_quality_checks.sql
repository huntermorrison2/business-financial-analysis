-- 02_data_quality_checks.sql
-- Post-cleaning data quality checks. Each check returns the number of failing rows;
-- every check should return 0 except the informational ones marked (info).
-- Results are written to sql/results/data_quality_checks.csv.

-- @name data_quality_checks
SELECT 'orders: duplicate order_id' AS check_name,
       (SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM orders) AS failing_rows
UNION ALL
SELECT 'customers: duplicate customer_id',
       (SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM customers)
UNION ALL
SELECT 'orders: customer_id not in customers (orphan FK)',
       (SELECT COUNT(*) FROM orders o LEFT JOIN customers c ON c.customer_id = o.customer_id WHERE c.customer_id IS NULL)
UNION ALL
SELECT 'order_items: order_id not in orders (orphan FK)',
       (SELECT COUNT(*) FROM order_items i LEFT JOIN orders o ON o.order_id = i.order_id WHERE o.order_id IS NULL)
UNION ALL
SELECT 'order_items: sku not in products (orphan FK)',
       (SELECT COUNT(*) FROM order_items i LEFT JOIN products p ON p.sku = i.sku WHERE p.sku IS NULL)
UNION ALL
SELECT 'orders: no line items',
       (SELECT COUNT(*) FROM orders o WHERE NOT EXISTS (SELECT 1 FROM order_items i WHERE i.order_id = o.order_id))
UNION ALL
SELECT 'orders: order_date outside 2024-01-01..2026-11-30',
       (SELECT COUNT(*) FROM orders WHERE order_date NOT BETWEEN '2024-01-01' AND '2026-11-30')
UNION ALL
SELECT 'orders: discount_pct outside 0-60%',
       (SELECT COUNT(*) FROM orders WHERE discount_pct < 0 OR discount_pct > 0.6)
UNION ALL
SELECT 'orders: negative shipping_cost',
       (SELECT COUNT(*) FROM orders WHERE shipping_cost < 0)
UNION ALL
SELECT 'orders: returned flag not 0/1',
       (SELECT COUNT(*) FROM orders WHERE returned NOT IN (0, 1))
UNION ALL
SELECT 'order_items: qty <= 0 or unit_price <= 0',
       (SELECT COUNT(*) FROM order_items WHERE qty <= 0 OR unit_price <= 0)
UNION ALL
SELECT 'order_items: consumer price differs from list price',
       (SELECT COUNT(*) FROM order_items i JOIN orders o ON o.order_id = i.order_id
         JOIN products p ON p.sku = i.sku
        WHERE o.channel = 'Online' AND ABS(i.unit_price - p.list_price) > 0.01)
UNION ALL
SELECT 'order_items: wholesale price at or below unit cost',
       (SELECT COUNT(*) FROM order_items i JOIN orders o ON o.order_id = i.order_id
         JOIN products p ON p.sku = i.sku
        WHERE o.channel = 'Wholesale' AND i.unit_price <= p.unit_cost)
UNION ALL
SELECT 'products: unit_cost >= list_price',
       (SELECT COUNT(*) FROM products WHERE unit_cost >= list_price)
UNION ALL
SELECT 'customers: signup_date after first order',
       (SELECT COUNT(*) FROM customers c
         JOIN (SELECT customer_id, MIN(order_date) AS fo FROM orders GROUP BY customer_id) f
           ON f.customer_id = c.customer_id
        WHERE c.signup_date > f.fo)
UNION ALL
SELECT 'orders: sales channel inconsistent with customer segment',
       (SELECT COUNT(*) FROM orders o JOIN customers c ON c.customer_id = o.customer_id
        WHERE (o.channel = 'Wholesale') <> (c.segment = 'Wholesale'))
UNION ALL
SELECT 'marketing: spend in marketing_spend differs from Marketing opex (per month, excl. non-acquisition lines)',
       (SELECT COUNT(*) FROM (
            SELECT m.month, ROUND(SUM(m.spend), 2) AS ms,
                   (SELECT ROUND(SUM(x.amount), 2) FROM operating_expenses x
                     WHERE x.month = m.month AND x.category = 'Marketing' AND x.subcategory NOT IN ('Brand & Creative', 'Wholesale Rep Commissions')) AS ox
            FROM marketing_spend m GROUP BY m.month) t
        WHERE ABS(ms - ox) > 1)
UNION ALL
SELECT 'opex: months with a missing expense category (expect 6 categories per month)',
       (SELECT COUNT(*) FROM (SELECT month FROM operating_expenses GROUP BY month HAVING COUNT(DISTINCT category) <> 6))
UNION ALL
SELECT '(info) customers with no orders in the window',
       (SELECT COUNT(*) FROM customers c WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.customer_id))
UNION ALL
SELECT '(info) customers with blank signup_date',
       (SELECT COUNT(*) FROM customers WHERE signup_date IS NULL OR signup_date = '');
