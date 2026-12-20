# Business Performance & Financial Analytics

Profitability analysis for a growing home & outdoor goods retailer (fictional): revenue is up, margins are down, and this project finds where the profit is leaking and sizes three fixes. Built with SQL, Python, Excel and an interactive dashboard.

[![Dashboard screenshot](images/dashboard.png)](https://huntermorrison2.github.io/business-financial-analysis/)

**Live dashboard:** https://huntermorrison2.github.io/business-financial-analysis/ (filter by year, acquisition channel and region)

## Business problem

Larkspur Home & Outdoor Co. (a fictional company) sells patio furniture, grills, lighting, decor and other home & outdoor goods online and wholesale to independent retailers, at roughly $9-11M of revenue a year. Revenue has grown every year, but leadership sees profit lagging. As the company's business data analyst, I was asked to:

1. Build a monthly P&L from order-level data: revenue after discounts and returns, COGS, gross profit, operating expenses, operating profit.
2. Find where margin is leaking: by product category, discount level, acquisition channel, region and customer segment.
3. Recommend the changes that would improve profitability most, with the impact estimated from the data.

The analysis covers FY2024, FY2025 and FY2026 year-to-date (books closed through 2026-11-30). 2026 growth is measured against Jan-Nov 2025 so the comparison is like-for-like.

## Key findings

<!-- FINDINGS:START -->
1. **Revenue is growing; profit is not keeping up.** Revenue $8.63M → $10.03M (+16.2%); FY2026 YTD $9.86M (+11.1% vs Jan-Nov 2025). Operating margin 8.2% → 6.6% → 3.5% YTD; trailing-12-month operating margin is 4.1%.
2. **Discount depth is the main margin leak.** Average consumer discount 9.2% (FY2024) → 13.6% (FY2026 YTD). Orders at 25%+ off rose from 10.4% to 20.3% of consumer orders and earn 29.8% gross margin vs 49.8% at full price. Holding the FY2024 discount rate would have added $327K (~3.3 pts) to FY2026 YTD gross profit.
3. **Outdoor Furniture: biggest category, thinnest margin.** #1 category with 35.3% of FY2026 revenue but the lowest gross margin of the seven (29.8% in FY2026). In the last 12 months 16.2% of consumer furniture orders were returned vs 4.1% of other consumer orders, costing $451K of gross profit; across all three years returns cut consumer furniture margin from 39.3% to 32.5%. 2 of the FY2026 top-10 products by revenue miss the top 10 by gross profit, and both are furniture.
4. **Paid Social is getting more expensive and brings weaker customers.** Paid Social CAC $66 → $109 while spend grew from $104K to $271K. Only 22.7% of its new customers reorder within 365 days vs 35.1%-45.2% for Paid Search, Organic and Email/Referral. First-year gross profit per customer is $273 vs $330 for Paid Search, or 3.5x vs 4.5x the acquisition cost (customers acquired Jan-2024 to Nov-2025, so a full year is observed).
5. **Fulfillment cost is scaling faster than the business.** Fulfillment +37.5% in FY2025 and +32.1% YTD vs revenue +16.2% / +11.1%; 3.7% → 5.2% of revenue; cost per order $24.35 → $34.76 (3PL rate increases and a second warehouse from Jul-2025).
6. **Southeast leads; wholesale is lower-margin but very sticky.** Southeast grew 26.1% like-for-like in FY2026 YTD (other regions combined 6.8%) with the lowest consumer discount rate (12.5% of gross sales in FY2026 YTD, next lowest 13.8%); it moved from #4 to #1 by revenue. Wholesale is 31.6% of TTM revenue at 28.7% gross margin (consumer 41.4%), but 88.7% of accounts reorder within 180 days vs 8.6% of consumers.
<!-- FINDINGS:END -->

## Recommendations

<!-- RECS:START -->
1. **Cap consumer promotions at 20% off** (owner: Head of E-commerce / Marketing). TTM orders with >20% discount: 3,148 (gross sales $1.96M, average discount 28.1%). Discount recovered if all were kept at 20%: $141K. Base case assumes 20% of these orders are lost: $141K × 0.80 = $113K gained, minus $359K × 0.20 = $71.8K of gross profit lost on dropped orders = **$40.9K a year** ($90.9K if only 10% are lost; a $9K loss if 30% are lost).
2. **Move 30% of Paid Social budget to Paid Search** (owner: Performance Marketing Manager). Spend moved: 30% × $309K = $92.8K. Customers forgone: $92.8K ÷ $108.92 = 852, each worth $272.55 first-year gross profit. Customers gained: $92.8K ÷ $97.97 (Paid Search CAC $78.38 + 25% for diminishing returns) = 947, each worth $329.62. Net: **$80K more first-year gross profit**, before any repeat value beyond year one.
3. **Cut Outdoor Furniture returns by a third** (owner: Merchandising + Customer Experience). TTM furniture orders: 4,048, returned: 657 (16.2%; other orders 4.1%). Gross profit lost to those returns: $451K ($686 per return: refunded margin, 35% write-off, return freight). Reducing the rate to 10.8% through better size/material detail, assembly content and packaging saves $451K ÷ 3 = **$150K a year** and lifts furniture margin from 30.1% to 35.1%.

Combined: about **$271K a year**, 2.5 pts of operating margin on trailing-12-month revenue of $11.02M.
<!-- RECS:END -->

Full write-up: [report/findings_and_recommendations.pdf](report/findings_and_recommendations.pdf) ([Markdown version](report/findings_and_recommendations.md)).

## Dataset

All data is **synthetic**. `scripts/01_generate_data.py` (seeded, `random.seed(42)`) simulates customers, orders and costs for a fictional company, with realistic seasonality, noise and planted business patterns, then writes "as exported" CSVs with deliberate quality problems: exact and near-duplicate rows, three date formats, channel/region/category aliases ("SEM", "Social - Paid", "SE", "Patio Furniture"), discounts entered as 0.15, 15 or 15%, prices stored as "$1,299.00", blank and impossible values (negative shipping, 150% discounts, years like 2062), and orphan line items.

| Table | Clean rows | Grain |
|---|---:|---|
| customers | ~33K | one row per customer / wholesale account (acquisition channel, region, segment) |
| products | 124 | one row per SKU (category, unit cost, list price) |
| orders | ~43K | one row per order (date, channel, region, discount, shipping, returned flag) |
| order_items | ~80K | one row per order line (SKU, quantity, unit price) |
| marketing_spend | 175 | month x acquisition channel |
| operating_expenses | 420 | month x expense line (marketing, payroll, fulfillment, rent, software, G&A) |

- Column definitions and derived measures: [data/data_dictionary.md](data/data_dictionary.md)
- Every cleaning rule with rows affected: [data/cleaning_log.md](data/cleaning_log.md)

## Tools

**I'm proficient in every tool used in this project** - Python, SQL, Excel, HTML/JavaScript and Power BI - and can walk through any step of it, from the data-cleaning rules to each SQL query, Excel formula and dashboard calculation.

| Tool | How it was used |
|---|---|
| Python (stdlib) | Synthetic data generation, data cleaning with a logged rule set, pipeline orchestration |
| SQL (SQLite) | Star-style analysis model (line-level P&L view), 18 data-quality checks, 23 business queries using CTEs, joins, CASE, window functions (LAG, running totals, RANK) and cohort logic |
| Excel (openpyxl) | Workbook with Excel Tables, live SUMIFS / COUNTIFS / IFERROR / INDEX-MATCH summaries, a year selector, conditional formatting |
| HTML / JavaScript / SVG | Self-contained interactive dashboard with filters, served from GitHub Pages |
| Headless Chrome | Dashboard screenshot and PDF report |
| Power BI (guide) | Star schema, Power Query steps and DAX measures to rebuild the dashboard: [powerbi/README.md](powerbi/README.md) |

## Process

1. **Generate** raw exports: [scripts/01_generate_data.py](scripts/01_generate_data.py) -> `data/raw/`
2. **Clean** and log every fix: [scripts/02_clean_data.py](scripts/02_clean_data.py) -> `data/clean/`, [data/cleaning_log.md](data/cleaning_log.md)
3. **Model and query in SQL:** [sql/01_schema.sql](sql/01_schema.sql) (tables + P&L views), [sql/02_data_quality_checks.sql](sql/02_data_quality_checks.sql), [sql/03_analysis.sql](sql/03_analysis.sql) (23 numbered business questions), [sql/04_dashboard_feeds.sql](sql/04_dashboard_feeds.sql); run by [scripts/03_run_analysis.py](scripts/03_run_analysis.py), results in [sql/results/](sql/results/)
4. **Excel workbook:** [scripts/04_build_excel.py](scripts/04_build_excel.py) -> [excel/business_financial_analysis_workbook.xlsx](excel/business_financial_analysis_workbook.xlsx)
5. **Dashboard:** [docs/index.html](docs/index.html) reads pre-aggregated data from `docs/data.js` (written by step 3)
6. **Report:** [scripts/05_build_report.py](scripts/05_build_report.py) fills the findings report from the SQL results and refreshes the two sections above, so README, report and dashboard always show the same numbers

Key definitions: **Revenue** = gross sales - order discount - refunds on returned orders. **Gross profit** = revenue - product COGS (35% of returned goods are written off) - freight (return freight doubles outbound). **Operating profit** = gross profit - operating expenses. **CAC** = acquisition spend / new customers.

## SQL in action

Screenshots of four of the analysis queries with the result each one returns (code from [`sql/03_analysis.sql`](sql/03_analysis.sql), output from [`sql/results/`](sql/results/)).

**Q1 - How is revenue trending month to month and versus the same month last year?**

![Q1 SQL query and result](images/sql_q1_monthly_revenue.png)

**Q10 - Discount impact: margin by discount band and the shift in discount mix by year**

![Q10 SQL query and result](images/sql_q10_discount_bands.png)

**Q14 - Cohort retention: % of new customers**

![Q14 SQL query and result](images/sql_q14_cohort_retention.png)

**Q17 - Unit economics by acquisition channel: 365-day gross profit per new customer vs CAC**

![Q17 SQL query and result](images/sql_q17_ltv_cac.png)

## Sample SQL

Monthly revenue with month-over-month and year-over-year growth and a year-to-date running total (Q1):

```sql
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
       ROUND(gross_profit / revenue, 4)                                         AS gross_margin_pct,
       ROUND(revenue / LAG(revenue) OVER (ORDER BY year_month) - 1, 4)          AS mom_growth,
       ROUND(revenue / LAG(revenue, 12) OVER (ORDER BY year_month) - 1, 4)      AS yoy_growth,
       ROUND(SUM(revenue) OVER (PARTITION BY year ORDER BY year_month
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2) AS ytd_revenue
FROM m
ORDER BY year_month;
```

Cohort retention: share of new customers in each first-order quarter and channel who ordered again within 90 / 180 / 365 days, blank where the window has not fully elapsed (Q14):

```sql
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
```

The queries are written in the SQLite dialect and port to PostgreSQL or SQL Server with minor date-function changes (`substr`/`strftime`/`julianday` -> `DATE_TRUNC`/`EXTRACT`/date arithmetic).

## Repository structure

```
business-financial-analysis/
  README.md
  build_all.sh                    # rebuilds everything from scratch
  data/
    raw/*.csv                     # synthetic exports with deliberate quality problems
    clean/*.csv                   # cleaned tables
    cleaning_log.md               # every cleaning rule + rows affected
    data_dictionary.md
  scripts/
    01_generate_data.py  02_clean_data.py  03_run_analysis.py  04_build_excel.py  05_build_report.py
    findings.py                   # turns SQL results into the numbers/sentences used everywhere
  sql/
    01_schema.sql  02_data_quality_checks.sql  03_analysis.sql  04_dashboard_feeds.sql
    results/*.csv                 # one file per query
  excel/business_financial_analysis_workbook.xlsx
  docs/                           # GitHub Pages dashboard (index.html, viz.js, viz.css, data.js)
  images/dashboard.png
  report/findings_and_recommendations.md / .html / .pdf
  powerbi/README.md               # Power BI rebuild guide with DAX
```

## How to reproduce

Requirements: Python 3.9+ with `openpyxl`, and Google Chrome (used headless for the PDF and screenshot; the path in `build_all.sh` is the macOS default).

```bash
./build_all.sh
```

The script deletes all generated outputs and rebuilds them in order. Open `docs/index.html` in a browser to use the dashboard locally.

## Power BI note

The dashboard is plain HTML/JavaScript so it runs on GitHub Pages with no server or license. The same model and visuals can be rebuilt in Power BI Desktop: [powerbi/README.md](powerbi/README.md) covers the star schema, Power Query cleaning steps, every DAX measure on the dashboard, and the suggested report pages and slicers.
