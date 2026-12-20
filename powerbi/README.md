# Rebuilding the dashboard in Power BI

The project was built on macOS, where Power BI Desktop does not run, so no `.pbix` file is included. This guide reproduces the HTML dashboard (`docs/index.html`) in Power BI Desktop from the clean CSVs in `data/clean/`.

## 1. Star schema

```
                 DimDate ─────────┐
                    │             │
DimCustomer ── FactOrders ── FactOrderLines ── DimProduct
                    │
               DimRegion

DimDate ── FactOpex           (month grain, company level)
DimDate ── FactMarketing ── DimChannel   (month x channel)
DimChannel ── DimCustomer (acquisition_channel)
```

| Table | Source | Grain | Key columns |
|---|---|---|---|
| FactOrderLines | order_items.csv + orders.csv + products.csv | order line | order_id, sku, order_date, gross_sales, discount_amt, net_revenue, product_cogs, freight, gross_profit, return_margin_cost |
| FactOrders | orders.csv (+ line totals) | order | order_id, customer_id, order_date, region, discount_pct, discount_band, returned, net_revenue, gross_profit, customer_order_seq, is_new_customer_order |
| FactOpex | operating_expenses.csv | month x expense line | month_date, category, subcategory, amount |
| FactMarketing | marketing_spend.csv | month x channel | month_date, channel, spend |
| DimCustomer | customers.csv | customer | customer_id, signup_date, acquisition_channel, segment, region, first_order_date, cohort_quarter |
| DimProduct | products.csv | SKU | sku, product_name, category, unit_cost, list_price |
| DimDate | generated (CALENDAR) | day | Date, Year, Month, YearMonth, Quarter, MonthNum |
| DimChannel | distinct acquisition channels | channel | channel, is_consumer |
| DimRegion | distinct regions | region | region |

Relationships: single direction, one-to-many from each dimension to the facts. FactOrderLines → FactOrders on order_id (many-to-one). Mark DimDate as the date table.

## 2. Power Query steps

The CSVs in `data/clean/` are already cleaned by `scripts/02_clean_data.py`. If you start from `data/raw/` instead, repeat the same rules in Power Query:

1. **Remove duplicates** on all columns, then on the key (order_id / customer_id / order_id + sku) after `Text.Trim` and `Text.Upper`.
2. **Dates:** `Date.FromText` with culture `en-US` handles `2024-03-05`, `03/05/2024` and `Mar 05, 2024`. Filter orders to 2024-01-01..2026-11-30.
3. **Aliases:** a small mapping table (alias → standard) merged on a lower-cased, punctuation-stripped key for channel, region, segment and category.
4. **Discount:** remove `%`; if value > 1 divide by 100; replace values < 0 or > 0.6 with null, then fill with the channel-month median.
5. **Money text:** `Text.Remove([unit_price], {"$", ","})` then change type to Decimal.
6. **Returned flag:** `if List.Contains({"Y","YES","1","TRUE"}, Text.Upper(Text.Trim([returned_flag]))) then 1 else 0`.
7. **Shipping:** absolute value; fill blanks with the channel x line-count median.
8. **Line-level P&L columns** in FactOrderLines (custom columns, `WriteOff = 0.35`):
   - `gross_sales = [qty] * [unit_price]`
   - `net_sales = [gross_sales] * (1 - [discount_pct])`
   - `net_revenue = if [returned] = 1 then 0 else [net_sales]`
   - `product_cogs = [qty] * [unit_cost] * (if [returned] = 1 then 0.35 else 1)`
   - `freight = [shipping_cost] * [gross_sales] / [order_gross] * (1 + [returned])`
   - `gross_profit = [net_revenue] - [product_cogs] - [freight]`
9. **Customer order sequence** (FactOrders): group by customer_id, sort by order_date, add an index → `customer_order_seq`; `is_new_customer_order = seq = 1 and signup_date >= 2024-01-01`.
10. **Month keys:** add `month_date = #date(year, month, 1)` to FactOpex and FactMarketing to join DimDate.

## 3. DAX measures

```DAX
-- Core P&L
Revenue            = SUM ( FactOrders[net_revenue] )
Gross Profit       = SUM ( FactOrders[gross_profit] )
Gross Margin %     = DIVIDE ( [Gross Profit], [Revenue] )
Gross Sales        = SUM ( FactOrders[gross_sales] )
Discounts          = SUM ( FactOrders[discount_amt] )
Discount Rate      = DIVIDE ( [Discounts], [Gross Sales] )
Operating Expenses = SUM ( FactOpex[amount] )
Operating Profit   = [Gross Profit] - [Operating Expenses]
Operating Margin % = DIVIDE ( [Operating Profit], [Revenue] )
Orders             = COUNTROWS ( FactOrders )
AOV                = DIVIDE ( [Revenue], [Orders] )
Return Rate        = DIVIDE ( CALCULATE ( [Orders], FactOrders[returned] = 1 ), [Orders] )

-- Like-for-like prior year (FY2026 is Jan-Nov, so the same months last year)
Revenue PY         = CALCULATE ( [Revenue], SAMEPERIODLASTYEAR ( DimDate[Date] ) )
Revenue YoY %      = DIVIDE ( [Revenue] - [Revenue PY], [Revenue PY] )
Gross Margin % PY  = CALCULATE ( [Gross Margin %], SAMEPERIODLASTYEAR ( DimDate[Date] ) )
Gross Margin Δ pts = ( [Gross Margin %] - [Gross Margin % PY] ) * 100
Operating Margin % PY = CALCULATE ( [Operating Margin %], SAMEPERIODLASTYEAR ( DimDate[Date] ) )
AOV PY             = CALCULATE ( [AOV], SAMEPERIODLASTYEAR ( DimDate[Date] ) )

-- Trailing-12-month operating margin (trend card)
Operating Margin % TTM =
VAR LastDay = MAX ( DimDate[Date] )
VAR Period  = DATESINPERIOD ( DimDate[Date], LastDay, -12, MONTH )
RETURN
    DIVIDE (
        CALCULATE ( [Gross Profit] - [Operating Expenses], Period ),
        CALCULATE ( [Revenue], Period )
    )

-- Customers
Active Customers   = DISTINCTCOUNT ( FactOrders[customer_id] )
Repeat Customers   = CALCULATE ( DISTINCTCOUNT ( FactOrders[customer_id] ), FactOrders[is_new_customer_order] = 0 )
Repeat-Customer Rate = DIVIDE ( [Repeat Customers], [Active Customers] )
New Customers      = CALCULATE ( [Orders], FactOrders[is_new_customer_order] = 1 )
New Customer Revenue = CALCULATE ( [Revenue], FactOrders[is_new_customer_order] = 1 )
Returning Customer Revenue = [Revenue] - [New Customer Revenue]

-- Acquisition cost (spend and new customers both filtered by DimChannel and DimDate)
Marketing Spend    = SUM ( FactMarketing[spend] )
CAC                = DIVIDE ( [Marketing Spend], [New Customers] )

-- Cohort retention (use with DimCustomer[cohort_quarter] on rows)
Cohort Customers   = CALCULATE ( COUNTROWS ( DimCustomer ), DimCustomer[cohort_quarter] <> BLANK () )
Repeat Within 365d =
DIVIDE (
    CALCULATE (
        COUNTROWS ( DimCustomer ),
        DimCustomer[days_to_second_order] <= 365,
        DimCustomer[cohort_quarter] <> BLANK ()
    ),
    [Cohort Customers]
)
-- (repeat 90d / 180d: same pattern; blank the cell when the cohort's last day + N > 2026-11-30)

-- Category margin vs company average (reference line)
Gross Margin % All Categories = CALCULATE ( [Gross Margin %], REMOVEFILTERS ( DimProduct[category] ) )
Category Revenue   = SUM ( FactOrderLines[net_revenue] )
Category Gross Margin % = DIVIDE ( SUM ( FactOrderLines[gross_profit] ), [Category Revenue] )
```

Add `days_to_second_order` to DimCustomer in Power Query (second order date minus first order date) for the cohort measures.

## 4. Report pages and visuals

**Page 1 - Executive overview** (matches the HTML dashboard)
- Card row: Revenue (with Revenue YoY % as the callout), Gross Margin %, Operating Profit (with Operating Margin %), AOV, Repeat-Customer Rate.
- Line chart: Revenue and Gross Profit by DimDate[YearMonth].
- Line chart: Operating Margin % TTM by YearMonth.
- Bar charts: Category Revenue and Category Gross Margin % by DimProduct[category], sorted descending; add a constant line from Gross Margin % All Categories.
- Column chart: Gross Margin % by FactOrders[discount_band] (filter segment = Consumer; sort by band order).
- Bar chart: CAC by DimChannel[channel] (filter is_consumer = TRUE).
- Matrix: cohort_quarter x (Cohort Customers, Repeat Within 90d / 180d / 365d).
- Stacked column: Operating Expenses by YearMonth with FactOpex[category] as legend.
- Table: region with Revenue, Revenue YoY %, Gross Margin %, Orders, AOV, Discount Rate, Return Rate.

**Page 2 - Margin drill-down:** decomposition tree of Gross Profit by category → product; scatter of products (Revenue vs Gross Margin %); returns by category (Return Rate, return_margin_cost).

**Page 3 - Acquisition & retention:** CAC trend by channel and year, Repeat Within 365d by channel, new vs returning revenue by quarter.

## 5. Slicers

- **Year** (DimDate[Year]) - single select, with "All".
- **Acquisition channel** (DimChannel[channel]).
- **Region** (DimRegion[region]).

Opex is company-level, so set the Channel and Region slicers to *not* filter the Operating Profit card, the TTM margin line and the opex chart (Format → Edit interactions), and label those visuals "company-level", exactly as the HTML dashboard does.
