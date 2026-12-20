# Larkspur Home & Outdoor Co. - Business Performance Findings & Recommendations

*Prepared by Hunter Morrison, Business Data Analyst (portfolio project). Data through 2026-11-30. All data is synthetic and the company is fictional.*

## Executive summary

- **Growth without operating leverage.** Revenue rose from $8.63M (FY2024) to $10.03M (FY2025, +16.2%) and is up 11.1% like-for-like in FY2026 YTD, but operating margin fell from 8.2% to 3.5%.
- **Discounting explains most of the gross-margin decline.** Gross margin fell 3.8 pts (40.9% to 37.2%); at the FY2024 discount rate, FY2026 YTD would have kept $327K more, about 3.3 pts of margin.
- **Two cost lines outgrew revenue:** fulfillment (+32.1% YTD, $24.35 to $34.76 per order) and marketing (+24.5%), led by Paid Social, whose CAC rose from $66 to $109.
- **Three actions worth about $271K a year** (2.5 pts of operating margin on trailing-12-month revenue of $11.02M): cap promotions at 20%, move 30% of Paid Social budget to Paid Search, and cut Outdoor Furniture returns by a third.

## Business problem

Larkspur sells home and outdoor goods online (direct to consumer) and wholesale to independent retailers. Revenue has grown every year, but leadership sees profit lagging and asked three questions: how is the business really performing once discounts, returns, freight and operating costs are included; where is margin leaking; and which changes would increase profitability most, with an estimate of the impact.

## Data & method

- **Sources (synthetic exports):** customers (33,219), products (124 SKUs), orders (42,983), order lines (79,820), monthly operating expenses and marketing spend by channel, Jan-2024 to Nov-2026 (clean row counts).
- **Cleaning (Python, `scripts/02_clean_data.py`):** removed exact and near-duplicate rows, standardized channel/region/category aliases, converted three date formats, rescaled discounts entered as 15 or 15%, fixed sign errors, imputed missing costs, prices, shipping and regions, and dropped out-of-window and orphan records. Every rule and row count is in `data/cleaning_log.md`; post-cleaning checks in `sql/02_data_quality_checks.sql` all pass.
- **Analysis (SQLite, `sql/03_analysis.sql`):** a line-level P&L view (discount, refunds, 35% write-off of returned goods, outbound and return freight) rolled up to orders, customers and months; 23 numbered queries using CTEs, CASE, window functions (LAG, running totals, RANK) and cohort logic.
- **Comparisons:** FY2026 is Jan-Nov year-to-date, so growth for 2026 is measured against Jan-Nov 2025. Recommendations are sized on the trailing twelve months (Dec-2025 to Nov-2026).
- **Outputs:** Excel workbook with live formulas, an interactive HTML dashboard, and this report.

### Summary P&L

| | FY2024 | FY2025 | FY2026 YTD (Jan-Nov) |
|---|---:|---:|---:|
| Revenue | $8.63M | $10.03M | $9.86M |
| Gross margin | 40.9% | 39.1% | 37.2% |
| Operating expenses | $2.82M | $3.26M | $3.33M |
| Operating profit | $711K | $662K | $342K |
| Operating margin | 8.2% | 6.6% | 3.5% |
| Orders | 13,157 | 15,092 | 14,734 |
| Average order value | $656.22 | $664.52 | $669.48 |

## Findings

**1. Revenue is growing; profit is not keeping up.** Revenue $8.63M → $10.03M (+16.2%); FY2026 YTD $9.86M (+11.1% vs Jan-Nov 2025). Operating margin 8.2% → 6.6% → 3.5% YTD; trailing-12-month operating margin is 4.1%.

*Why it matters:* Each extra dollar of sales is earning less. At this trajectory the business is growing into a break-even P&L.

**2. Discount depth is the main margin leak.** Average consumer discount 9.2% (FY2024) → 13.6% (FY2026 YTD). Orders at 25%+ off rose from 10.4% to 20.3% of consumer orders and earn 29.8% gross margin vs 49.8% at full price. Holding the FY2024 discount rate would have added $327K (~3.3 pts) to FY2026 YTD gross profit.

*Why it matters:* Promotions are being used to buy growth. The deepest band roughly halves the margin of an order.

**3. Outdoor Furniture: biggest category, thinnest margin.** #1 category with 35.3% of FY2026 revenue but the lowest gross margin of the seven (29.8% in FY2026). In the last 12 months 16.2% of consumer furniture orders were returned vs 4.1% of other consumer orders, costing $451K of gross profit; across all three years returns cut consumer furniture margin from 39.3% to 32.5%. 2 of the FY2026 top-10 products by revenue miss the top 10 by gross profit, and both are furniture.

*Why it matters:* Freight and returns on bulky items quietly erase margin that the revenue ranking hides.

**4. Paid Social is getting more expensive and brings weaker customers.** Paid Social CAC $66 → $109 while spend grew from $104K to $271K. Only 22.7% of its new customers reorder within 365 days vs 35.1%-45.2% for Paid Search, Organic and Email/Referral. First-year gross profit per customer is $273 vs $330 for Paid Search, or 3.5x vs 4.5x the acquisition cost (customers acquired Jan-2024 to Nov-2025, so a full year is observed).

*Why it matters:* The fastest-growing acquisition channel is the least efficient one; the repeat-customer rate fell from 46.1% to 38.5%.

**5. Fulfillment cost is scaling faster than the business.** Fulfillment +37.5% in FY2025 and +32.1% YTD vs revenue +16.2% / +11.1%; 3.7% → 5.2% of revenue; cost per order $24.35 → $34.76 (3PL rate increases and a second warehouse from Jul-2025).

*Why it matters:* Fulfillment is the one department whose cost per unit of work is rising, so it needs a rate review, not just volume.

**6. Southeast leads; wholesale is lower-margin but very sticky.** Southeast grew 26.1% like-for-like in FY2026 YTD (other regions combined 6.8%) with the lowest consumer discount rate (12.5% of gross sales in FY2026 YTD, next lowest 13.8%); it moved from #4 to #1 by revenue. Wholesale is 31.6% of TTM revenue at 28.7% gross margin (consumer 41.4%), but 88.7% of accounts reorder within 180 days vs 8.6% of consumers.

*Why it matters:* Southeast shows growth does not require deeper discounts; wholesale is a stable base worth protecting, not a margin problem to fix.

## Recommendations

### 1. Cap consumer promotions at 20% off

- **Owner:** Head of E-commerce / Marketing
- **Expected impact:** TTM orders with >20% discount: 3,148 (gross sales $1.96M, average discount 28.1%). Discount recovered if all were kept at 20%: $141K. Base case assumes 20% of these orders are lost: $141K × 0.80 = $113K gained, minus $359K × 0.20 = $71.8K of gross profit lost on dropped orders = **$40.9K a year** ($90.9K if only 10% are lost; a $9K loss if 30% are lost).
- **KPI to track:** Share of consumer orders above 20% off; consumer gross margin; conversion rate in a holdout test.

### 2. Move 30% of Paid Social budget to Paid Search

- **Owner:** Performance Marketing Manager
- **Expected impact:** Spend moved: 30% × $309K = $92.8K. Customers forgone: $92.8K ÷ $108.92 = 852, each worth $272.55 first-year gross profit. Customers gained: $92.8K ÷ $97.97 (Paid Search CAC $78.38 + 25% for diminishing returns) = 947, each worth $329.62. Net: **$80K more first-year gross profit**, before any repeat value beyond year one.
- **KPI to track:** CAC and 365-day repeat rate by channel; first-year gross profit per new customer.

### 3. Cut Outdoor Furniture returns by a third

- **Owner:** Merchandising + Customer Experience
- **Expected impact:** TTM furniture orders: 4,048, returned: 657 (16.2%; other orders 4.1%). Gross profit lost to those returns: $451K ($686 per return: refunded margin, 35% write-off, return freight). Reducing the rate to 10.8% through better size/material detail, assembly content and packaging saves $451K ÷ 3 = **$150K a year** and lifts furniture margin from 30.1% to 35.1%.
- **KPI to track:** Furniture return rate and return reasons; furniture gross margin after returns.

**Combined:** about $271K a year, 2.5 pts of operating margin on TTM revenue of $11.02M (TTM operating margin today: 4.1%). The estimates overlap slightly (fewer deep-discount orders also means fewer furniture returns), so treat the total as an upper-middle estimate.

## Limitations

- The data is synthetic. Patterns were planted to be realistic, but the magnitudes are illustrative, not benchmarks.
- Returns are modeled at the order level (a returned order is fully refunded); real returns are often partial.
- Freight is allocated to lines by sales value, not weight, so bulky-item margins are approximate.
- Operating expenses are company-level; channel and region views stop at gross profit.
- Recommendation sizing rests on stated assumptions (lost-order share, marginal CAC, achievable return reduction). Discount and channel changes should be validated with holdout tests before full rollout.
- First-year gross profit per customer ignores value after year one, which understates the gap between channels that retain well and those that do not.
