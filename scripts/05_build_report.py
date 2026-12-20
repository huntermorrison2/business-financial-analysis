"""
05_build_report.py - Fill the findings & recommendations report from the SQL results.

Writes report/findings_and_recommendations.md, .html and .pdf (headless Chrome), and
refreshes the "Key findings" and "Recommendations" sections of README.md between
their marker comments, so README numbers always match the report.
"""
import html
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import findings as F  # noqa: E402

RES = ROOT / "sql" / "results"
OUT = ROOT / "report"
OUT.mkdir(exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

f = F.compute(RES)
money, pct = F.money, F.pct
r1, r2, r3 = f["rec1"], f["rec2"], f["rec3"]
cac = F.read(RES, "q13_cac_by_channel")
bands = F.read(RES, "q10b_discount_summary")
pnl = {r["period"]: r for r in F.read(RES, "q03_pnl_by_period")}


def pp(v):
    return f"{v * 100:.1f} pts"


# ------------------------------------------------------------------ findings text (shared by md / html / README)
exec_summary = [
    f"**Growth without operating leverage.** Revenue rose from {money(f['rev_fy24'])} (FY2024) to {money(f['rev_fy25'])} "
    f"(FY2025, +{pct(f['rev_growth_fy25'])}) and is up {pct(f['rev_growth_ytd26'])} like-for-like in FY2026 YTD, but operating "
    f"margin fell from {pct(f['om_fy24'])} to {pct(f['om_ytd26'])}.",
    f"**Discounting explains most of the gross-margin decline.** Gross margin fell {pp(-f['gm_change'])} "
    f"({pct(f['gm_fy24'])} to {pct(f['gm_ytd26'])}); at the FY2024 discount rate, FY2026 YTD would have kept "
    f"{money(f['disc_bridge'])} more, about {pp(f['disc_bridge_pts'])} of margin.",
    f"**Two cost lines outgrew revenue:** fulfillment (+{pct(f['ful_growth_ytd'])} YTD, ${f['cpo_2024']:.2f} to "
    f"${f['cpo_2026']:.2f} per order) and marketing (+{pct(f['mkt_growth_ytd'])}), led by Paid Social, whose CAC rose "
    f"from ${f['social_cac_2024']:.0f} to ${f['social_cac_2026']:.0f}.",
    f"**Three actions worth about {money(f['rec_total'])} a year** ({pp(f['rec_total_margin_pts'])} of operating margin on "
    f"trailing-12-month revenue of {money(f['rev_ttm'])}): cap promotions at 20%, move 30% of Paid Social budget to Paid "
    f"Search, and cut Outdoor Furniture returns by a third.",
]

findings_list = [
    ("Revenue is growing; profit is not keeping up",
     f"Revenue {money(f['rev_fy24'])} → {money(f['rev_fy25'])} (+{pct(f['rev_growth_fy25'])}); FY2026 YTD {money(f['rev_ytd26'])} "
     f"(+{pct(f['rev_growth_ytd26'])} vs Jan-Nov 2025). Operating margin {pct(f['om_fy24'])} → {pct(f['om_fy25'])} → "
     f"{pct(f['om_ytd26'])} YTD; trailing-12-month operating margin is {pct(f['om_ttm'])}.",
     "Each extra dollar of sales is earning less. At this trajectory the business is growing into a break-even P&L."),
    ("Discount depth is the main margin leak",
     f"Average consumer discount {pct(f['cons_disc_fy24'])} (FY2024) → {pct(f['cons_disc_2026'])} (FY2026 YTD). Orders at 25%+ off "
     f"rose from {pct(f['deep_share_2024'])} to {pct(f['deep_share_2026'])} of consumer orders and earn {pct(f['gm_band_25'])} gross margin "
     f"vs {pct(f['gm_band_0'])} at full price. Holding the FY2024 discount rate would have added {money(f['disc_bridge'])} "
     f"(~{pp(f['disc_bridge_pts'])}) to FY2026 YTD gross profit.",
     "Promotions are being used to buy growth. The deepest band roughly halves the margin of an order."),
    ("Outdoor Furniture: biggest category, thinnest margin",
     f"#{int(f['furn_rank_2026'])} category with {pct(f['furn_rev_share_2026'])} of FY2026 revenue but the lowest gross margin of the "
     f"seven ({pct(f['furn_gm_2026'])} in FY2026). In the last 12 months {pct(f['furn_return_rate'])} of consumer furniture orders were "
     f"returned vs {pct(f['other_return_rate'])} of other consumer orders, costing {money(f['furn_return_cost_ttm'])} of gross profit; "
     f"across all three years returns cut consumer furniture margin from {pct(f['furn_margin_before'])} to {pct(f['furn_margin_after'])}. "
     f"{f['top_rev_only_n']} of the FY2026 top-10 products by revenue miss the top 10 by gross profit, and "
     f"{('both are' if f['top_rev_only_n'] == 2 else 'all are') if f['top_rev_only_furn'] == f['top_rev_only_n'] else str(int(f['top_rev_only_furn'])) + ' of them are'} furniture.",
     "Freight and returns on bulky items quietly erase margin that the revenue ranking hides."),
    ("Paid Social is getting more expensive and brings weaker customers",
     f"Paid Social CAC ${f['social_cac_2024']:.0f} → ${f['social_cac_2026']:.0f} while spend grew from {money(f['social_spend_2024'])} "
     f"to {money(f['social_spend_2026'])}. Only {pct(f['social_r365'])} of its new customers reorder within 365 days vs "
     f"{pct(f['other_r365_min'])}-{pct(f['other_r365_max'])} for Paid Search, Organic and Email/Referral. First-year gross profit per "
     f"customer is ${f['social_gp365']:.0f} vs ${f['search_gp365']:.0f} for Paid Search, or {f['social_ltv_cac']:.1f}x vs "
     f"{f['search_ltv_cac']:.1f}x the acquisition cost (customers acquired Jan-2024 to Nov-2025, so a full year is observed).",
     "The fastest-growing acquisition channel is the least efficient one; the repeat-customer rate fell from "
     f"{pct(f['repeat_fy24'])} to {pct(f['repeat_ytd26'])}."),
    ("Fulfillment cost is scaling faster than the business",
     f"Fulfillment +{pct(f['ful_growth_fy25'])} in FY2025 and +{pct(f['ful_growth_ytd'])} YTD vs revenue +{pct(f['rev_growth_fy25'])} / "
     f"+{pct(f['rev_growth_ytd_opex'])}; {pct(f['ful_pct_fy24'])} → {pct(f['ful_pct_ytd26'])} of revenue; cost per order "
     f"${f['cpo_2024']:.2f} → ${f['cpo_2026']:.2f} (3PL rate increases and a second warehouse from Jul-2025).",
     "Fulfillment is the one department whose cost per unit of work is rising, so it needs a rate review, not just volume."),
    ("Southeast leads; wholesale is lower-margin but very sticky",
     f"{f['best_region']} grew {pct(f['best_region_growth'])} like-for-like in FY2026 YTD (other regions combined "
     f"{pct(f['others_region_growth'])}) with the lowest consumer discount rate ({pct(f['best_region_disc'])} of gross sales in FY2026 YTD, "
     f"next lowest {pct(f['others_region_disc_min'])}); it moved from #"
     f"{int(f['best_region_rank_2024'])} to #1 by revenue. Wholesale is {pct(f['ws_share'])} of TTM revenue at {pct(f['ws_gm'])} gross margin "
     f"(consumer {pct(f['cons_gm'])}), but {pct(f['ws_reorder'])} of accounts reorder within 180 days vs {pct(f['cons_reorder'])} of consumers.",
     "Southeast shows growth does not require deeper discounts; wholesale is a stable base worth protecting, not a margin problem to fix."),
]

recs = [
    ("Cap consumer promotions at 20% off", "Head of E-commerce / Marketing",
     f"TTM orders with >20% discount: {int(r1['orders']):,} (gross sales {money(r1['gross_sales'])}, average discount "
     f"{pct(r1['avg_discount'])}). Discount recovered if all were kept at 20%: {money(r1['recovered_discount_if_all_kept'])}. "
     f"Base case assumes {pct(r1['lost_order_share'], 0)} of these orders are lost: {money(r1['recovered_discount_if_all_kept'])} × "
     f"{1 - r1['lost_order_share']:.2f} = {money(r1['gain_on_kept_orders'])} gained, minus {money(r1['current_gross_profit'])} × "
     f"{r1['lost_order_share']:.2f} = {money(r1['gross_profit_lost_on_dropped_orders'])} of gross profit lost on dropped orders = "
     f"**{money(r1['net_gross_profit_impact'])} a year** ({money(f['rec1_low'])} if only 10% are lost; "
     f"{'a ' + money(-f['rec1_high']) + ' loss' if f['rec1_high'] < 0 else money(f['rec1_high'])} if 30% are lost).",
     "Share of consumer orders above 20% off; consumer gross margin; conversion rate in a holdout test."),
    ("Move 30% of Paid Social budget to Paid Search", "Performance Marketing Manager",
     f"Spend moved: 30% × {money(r2['social_spend_ttm'])} = {money(r2['spend_moved'])}. Customers forgone: "
     f"{money(r2['spend_moved'])} ÷ ${r2['social_cac_ttm']:.2f} = {int(r2['social_customers_forgone']):,}, each worth "
     f"${r2['social_gp365_per_customer']:.2f} first-year gross profit. Customers gained: {money(r2['spend_moved'])} ÷ "
     f"${r2['search_marginal_cac']:.2f} (Paid Search CAC ${r2['search_cac_ttm']:.2f} + 25% for diminishing returns) = "
     f"{int(r2['search_customers_gained']):,}, each worth ${r2['search_gp365_per_customer']:.2f}. Net: "
     f"**{money(r2['net_gross_profit_impact'])} more first-year gross profit**, before any repeat value beyond year one.",
     "CAC and 365-day repeat rate by channel; first-year gross profit per new customer."),
    ("Cut Outdoor Furniture returns by a third", "Merchandising + Customer Experience",
     f"TTM furniture orders: {int(r3['orders']):,}, returned: {int(r3['returned_orders']):,} ({pct(r3['furniture_return_rate'])}; other orders "
     f"{pct(r3['other_orders_return_rate'])}). Gross profit lost to those returns: {money(r3['return_margin_cost_ttm'])} "
     f"(${r3['margin_cost_per_return']:.0f} per return: refunded margin, 35% write-off, return freight). Reducing the rate to "
     f"{pct(r3['target_return_rate'])} through better size/material detail, assembly content and packaging saves "
     f"{money(r3['return_margin_cost_ttm'])} ÷ 3 = **{money(r3['net_gross_profit_impact'])} a year** and lifts furniture margin from "
     f"{pct(r3['gross_margin_after_returns'])} to {pct(r3['gross_margin_if_achieved'])}.",
     "Furniture return rate and return reasons; furniture gross margin after returns."),
]


# ------------------------------------------------------------------ small inline SVG charts
def svg_bars(title, items, fmt, color="#257de0", width=700, ref=None):
    """Horizontal bar chart: items = [(label, value)]."""
    row, label_w, top = 26, 190, 30
    h = top + row * len(items) + 10
    mx = max(v for _, v in items) * 1.15
    plot = width - label_w - 70
    out = [f'<svg viewBox="0 0 {width} {h}" width="100%" role="img" aria-label="{html.escape(title)}" '
           f'style="font-family:system-ui,sans-serif;font-size:12px">',
           f'<text x="0" y="16" font-weight="600" font-size="13">{html.escape(title)}</text>']
    for i, (lab, v) in enumerate(items):
        y = top + i * row
        w = plot * v / mx
        out.append(f'<text x="{label_w - 8}" y="{y + 14}" text-anchor="end" fill="#191919">{html.escape(lab)}</text>')
        out.append(f'<rect x="{label_w}" y="{y + 2}" width="{w:.1f}" height="17" rx="3" fill="{color}"/>')
        out.append(f'<text x="{label_w + w + 6:.1f}" y="{y + 14}" fill="#191919">{fmt(v)}</text>')
    if ref:
        x = label_w + plot * ref[1] / mx
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{top - 4}" y2="{h - 6}" stroke="#666" stroke-dasharray="5 4"/>')
        out.append(f'<text x="{x + 4:.1f}" y="{top - 6}" fill="#666">{html.escape(ref[0])}</text>')
    out.append("</svg>")
    return "".join(out)


svg1 = svg_bars("Gross margin and operating margin by period",
                [("Gross margin FY2024", f["gm_fy24"]), ("Gross margin FY2025", f["gm_fy25"]),
                 ("Gross margin FY2026 YTD", f["gm_ytd26"]), ("Operating margin FY2024", f["om_fy24"]),
                 ("Operating margin FY2025", f["om_fy25"]), ("Operating margin FY2026 YTD", f["om_ytd26"])],
                lambda v: pct(v))
svg2 = svg_bars("Consumer gross margin by discount band (all years)",
                [(r["discount_band"], r["gross_margin_pct"]) for r in bands if r["period"] == "All years"],
                lambda v: pct(v), color="#f47230")
svg3 = svg_bars("Customer acquisition cost, FY2026 YTD (consumer channels)",
                sorted([(r["channel"], r["cac"]) for r in cac if r["year"] == 2026 and r["channel"] != "Wholesale Rep"],
                       key=lambda t: -t[1]),
                lambda v: f"${v:,.2f}", color="#00b894")

# ------------------------------------------------------------------ markdown
counts = {t: sum(1 for _ in open(ROOT / "data" / "clean" / f"{t}.csv")) - 1
          for t in ("customers", "products", "orders", "order_items")}
y24, y25, y26 = pnl["FY2024"], pnl["FY2025"], pnl["FY2026 YTD (Jan-Nov)"]
pnl_table = ["| | FY2024 | FY2025 | FY2026 YTD (Jan-Nov) |", "|---|---:|---:|---:|"]
for label, key, fm in [("Revenue", "revenue", money), ("Gross margin", "gross_margin_pct", pct),
                       ("Operating expenses", "operating_expenses", money), ("Operating profit", "operating_profit", money),
                       ("Operating margin", "operating_margin_pct", pct), ("Orders", "orders", lambda v: f"{int(v):,}"),
                       ("Average order value", "aov", lambda v: f"${v:,.2f}")]:
    pnl_table.append(f"| {label} | {fm(y24[key])} | {fm(y25[key])} | {fm(y26[key])} |")

md = [
    "# Larkspur Home & Outdoor Co. - Business Performance Findings & Recommendations",
    "",
    "*Prepared by Hunter Morrison, Business Data Analyst (portfolio project). Data through 2026-11-30. "
    "All data is synthetic and the company is fictional.*",
    "",
    "## Executive summary",
    "",
    *[f"- {b}" for b in exec_summary],
    "",
    "## Business problem",
    "",
    "Larkspur sells home and outdoor goods online (direct to consumer) and wholesale to independent retailers. "
    "Revenue has grown every year, but leadership sees profit lagging and asked three questions: how is the business "
    "really performing once discounts, returns, freight and operating costs are included; where is margin leaking; "
    "and which changes would increase profitability most, with an estimate of the impact.",
    "",
    "## Data & method",
    "",
    f"- **Sources (synthetic exports):** customers ({counts['customers']:,}), products ({counts['products']} SKUs), orders "
    f"({counts['orders']:,}), order lines ({counts['order_items']:,}), monthly operating expenses and marketing spend by "
    "channel, Jan-2024 to Nov-2026 (clean row counts).",
    "- **Cleaning (Python, `scripts/02_clean_data.py`):** removed exact and near-duplicate rows, standardized channel/region/"
    "category aliases, converted three date formats, rescaled discounts entered as 15 or 15%, fixed sign errors, imputed "
    "missing costs, prices, shipping and regions, and dropped out-of-window and orphan records. Every rule and row count "
    "is in `data/cleaning_log.md`; post-cleaning checks in `sql/02_data_quality_checks.sql` all pass.",
    "- **Analysis (SQLite, `sql/03_analysis.sql`):** a line-level P&L view (discount, refunds, 35% write-off of returned goods, "
    "outbound and return freight) rolled up to orders, customers and months; 23 numbered queries using CTEs, CASE, "
    "window functions (LAG, running totals, RANK) and cohort logic.",
    "- **Comparisons:** FY2026 is Jan-Nov year-to-date, so growth for 2026 is measured against Jan-Nov 2025. Recommendations "
    "are sized on the trailing twelve months (Dec-2025 to Nov-2026).",
    "- **Outputs:** Excel workbook with live formulas, an interactive HTML dashboard, and this report.",
    "",
    "### Summary P&L",
    "",
    *pnl_table,
    "",
    "## Findings",
    "",
]
for i, (title, metric, why) in enumerate(findings_list, start=1):
    md += [f"**{i}. {title}.** {metric}", "", f"*Why it matters:* {why}", ""]
md += ["## Recommendations", ""]
for i, (title, owner, impact, kpi) in enumerate(recs, start=1):
    md += [f"### {i}. {title}", "", f"- **Owner:** {owner}", f"- **Expected impact:** {impact}", f"- **KPI to track:** {kpi}", ""]
md += [f"**Combined:** about {money(f['rec_total'])} a year, {pp(f['rec_total_margin_pts'])} of operating margin on TTM revenue "
       f"of {money(f['rev_ttm'])} (TTM operating margin today: {pct(f['om_ttm'])}). The estimates overlap slightly (fewer "
       f"deep-discount orders also means fewer furniture returns), so treat the total as an upper-middle estimate.", "",
       "## Limitations", "",
       "- The data is synthetic. Patterns were planted to be realistic, but the magnitudes are illustrative, not benchmarks.",
       "- Returns are modeled at the order level (a returned order is fully refunded); real returns are often partial.",
       "- Freight is allocated to lines by sales value, not weight, so bulky-item margins are approximate.",
       "- Operating expenses are company-level; channel and region views stop at gross profit.",
       "- Recommendation sizing rests on stated assumptions (lost-order share, marginal CAC, achievable return reduction). "
       "Discount and channel changes should be validated with holdout tests before full rollout.",
       "- First-year gross profit per customer ignores value after year one, which understates the gap between channels "
       "that retain well and those that do not.", ""]
(OUT / "findings_and_recommendations.md").write_text("\n".join(md))


# ------------------------------------------------------------------ HTML / PDF
def md_inline(t):
    t = html.escape(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"\*(.+?)\*", r"<i>\1</i>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t


def md_to_html(lines):
    out, in_list, in_table = [], False, False
    for line in lines:
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-:"):
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
                out.append("<tr>" + "".join(f"<th>{md_inline(c)}</th>" for c in cells) + "</tr>")
            else:
                out.append("<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{md_inline(line[2:])}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if line.startswith("### "):
            out.append(f"<h3>{md_inline(line[4:])}</h3>")
        elif line.startswith("## "):
            out.append(f"<h2>{md_inline(line[3:])}</h2>")
            if line == "## Findings":
                out.append(f'<div class="fig">{svg1}</div>')
        elif line.startswith("# "):
            out.append(f"<h1>{md_inline(line[2:])}</h1>")
        elif line.strip():
            out.append(f"<p>{md_inline(line)}</p>")
        if line.startswith("*Why it matters:* Promotions"):
            out.append(f'<div class="fig">{svg2}</div>')
        if line.startswith("*Why it matters:* The fastest-growing"):
            out.append(f'<div class="fig">{svg3}</div>')
    if in_list:
        out.append("</ul>")
    if in_table:
        out.append("</table>")
    return "\n".join(out)


page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Larkspur Home &amp; Outdoor - Findings &amp; Recommendations</title>
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color: #191919; max-width: 760px;
         margin: 32px auto; padding: 0 20px; line-height: 1.5; font-size: 14px; }}
  h1 {{ font-size: 22px; line-height: 1.25; margin-bottom: 4px; }}
  h2 {{ font-size: 17px; margin-top: 26px; border-bottom: 1px solid #e7e7e7; padding-bottom: 4px; }}
  h3 {{ font-size: 15px; margin: 18px 0 6px; }}
  p, li {{ margin: 6px 0; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }}
  th, td {{ border-bottom: 1px solid #e7e7e7; padding: 5px 8px; text-align: right; }}
  th:first-child, td:first-child {{ text-align: left; }}
  code {{ font-size: 12.5px; background: #f3f4f6; padding: 1px 4px; border-radius: 4px; }}
  .fig {{ margin: 12px 0 16px; padding: 10px 12px; border: 1px solid #e7e7e7; border-radius: 10px; page-break-inside: avoid; }}
  h3, h2 {{ page-break-after: avoid; }}
  @page {{ margin: 13mm 14mm; }}
  @media print {{
    body {{ margin: 0 auto; font-size: 12px; line-height: 1.38; }}
    h1 {{ font-size: 19px; }} h2 {{ font-size: 15px; margin-top: 16px; }} h3 {{ font-size: 13px; margin: 10px 0 4px; }}
    p, li {{ margin: 3px 0; }}
    .fig {{ margin: 6px auto 8px; padding: 6px 10px; width: 82%; }}
    table {{ font-size: 11.5px; }} th, td {{ padding: 3px 8px; }}
  }}
</style></head><body>
{md_to_html(md)}
</body></html>"""
html_path = OUT / "findings_and_recommendations.html"
html_path.write_text(page)
pdf_path = OUT / "findings_and_recommendations.pdf"
subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--print-to-pdf={pdf_path}", "--no-pdf-header-footer",
                html_path.as_uri()], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# ------------------------------------------------------------------ README sections
readme = ROOT / "README.md"
if readme.exists():
    text = readme.read_text()
    kf = "\n".join(f"{i}. **{t}.** {m}" for i, (t, m, _) in enumerate(findings_list, start=1))
    rc = "\n".join(f"{i}. **{t}** (owner: {o}). {imp}" for i, (t, o, imp, _) in enumerate(recs, start=1))
    rc += (f"\n\nCombined: about **{money(f['rec_total'])} a year**, {pp(f['rec_total_margin_pts'])} of operating margin "
           f"on trailing-12-month revenue of {money(f['rev_ttm'])}.")
    text = re.sub(r"(<!-- FINDINGS:START -->\n).*?(<!-- FINDINGS:END -->)", lambda m: m.group(1) + kf + "\n" + m.group(2), text, flags=re.S)
    text = re.sub(r"(<!-- RECS:START -->\n).*?(<!-- RECS:END -->)", lambda m: m.group(1) + rc + "\n" + m.group(2), text, flags=re.S)
    readme.write_text(text)
print(f"report written: {pdf_path.relative_to(ROOT)} ({pdf_path.stat().st_size / 1024:.0f} KB)")
