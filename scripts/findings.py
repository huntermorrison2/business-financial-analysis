"""
findings.py - Turn the SQL result CSVs into the numbers and sentences used by the
dashboard (docs/data.js), the report and the README. Every number quoted anywhere
in the project comes from here, so the three stay consistent.
"""
import csv
import re
from pathlib import Path


def read(results, name):
    with open(Path(results) / f"{name}.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k, v in r.items():
            try:
                r[k] = float(v) if v not in ("", None) else None
            except ValueError:
                pass
    return rows


def money(v, digits=0):
    """Compact money, like Viz.fmt.compactMoney in docs/viz.js but always 2 decimals for millions: $10.03M / $456K / $40.9K."""
    a = abs(v)
    s = "-" if v < 0 else ""

    def strip(t):
        return t[:-2] if t.endswith(".0") else t
    if a >= 1e6:
        return f"{s}${a / 1e6:.2f}M"
    if a >= 1e3:
        return f"{s}${strip(f'{a / 1e3:.{0 if a >= 1e5 else 1}f}')}K"
    return f"{s}${a:,.{digits}f}"


def pct(v, d=1):
    return f"{v * 100:.{d}f}%"


def pts(v, d=1):
    return f"{v * 100:+.{d}f} pts"


def compute(results):
    R = lambda n: read(results, n)  # noqa: E731
    pnl = {r["period"]: r for r in R("q03_pnl_by_period")}
    kpi = {r["period"]: r for r in R("q23_kpis_by_period")}
    opex = {r["category"]: r for r in R("q05_opex_by_category")}
    returns = {r["category"]: r for r in R("q11_returns_by_category")}
    bands = R("q10_discount_bands")
    bsum = R("q10b_discount_summary")
    cac = R("q13_cac_by_channel")
    ret = {r["acquisition_channel"]: r for r in R("q14b_retention_by_channel")}
    ltv = {r["acquisition_channel"]: r for r in R("q17_ltv_cac")}
    reg = R("q07_region_performance")
    seg = {r["segment"]: r for r in R("q18_segment_comparison")}
    ful = R("q19_fulfillment_unit_cost")
    cat = R("q06_category_performance")
    seas = {int(r["month_num"]): r for r in R("q16_seasonality_index")}
    rec1 = {r["scenario"]: r for r in R("q20_rec_discount_cap")}
    rec2 = R("q21_rec_channel_shift")[0]
    rec3 = R("q22_rec_furniture_returns")[0]
    top = R("q09_top_products")

    fy24, fy25 = pnl["FY2024"], pnl["FY2025"]
    ytd25, ytd26, ttm = pnl["Jan-Nov 2025"], pnl["FY2026 YTD (Jan-Nov)"], pnl["TTM Dec-25 to Nov-26"]

    f = {}
    f["rev_fy24"], f["rev_fy25"], f["rev_ytd26"] = fy24["revenue"], fy25["revenue"], ytd26["revenue"]
    f["rev_growth_fy25"] = fy25["revenue"] / fy24["revenue"] - 1
    f["rev_growth_ytd26"] = ytd26["revenue"] / ytd25["revenue"] - 1
    f["gm_fy24"], f["gm_fy25"], f["gm_ytd26"] = fy24["gross_margin_pct"], fy25["gross_margin_pct"], ytd26["gross_margin_pct"]
    f["om_fy24"], f["om_fy25"], f["om_ytd26"] = fy24["operating_margin_pct"], fy25["operating_margin_pct"], ytd26["operating_margin_pct"]
    f["om_ytd25"] = ytd25["operating_margin_pct"]
    f["op_fy24"], f["op_ytd26"], f["op_ttm"] = fy24["operating_profit"], ytd26["operating_profit"], ttm["operating_profit"]
    f["op_ytd25"] = ytd25["operating_profit"]
    f["rev_ttm"], f["om_ttm"] = ttm["revenue"], ttm["operating_margin_pct"]
    f["disc_rate_fy24"], f["disc_rate_ytd26"] = fy24["discount_rate"], ytd26["discount_rate"]

    # what FY2026 YTD would look like at the FY2024 discount rate (simple bridge, ignores volume effects)
    f["disc_bridge"] = ytd26["gross_sales"] * (ytd26["discount_rate"] - fy24["discount_rate"])
    f["disc_bridge_pts"] = f["disc_bridge"] / ytd26["revenue"]
    f["gm_change"] = f["gm_ytd26"] - f["gm_fy24"]
    cd = {r["period"]: r["revenue"] for r in read(results, "q10b_discount_summary") if r["period"].startswith("FY")}
    f["cons_disc_fy24"], f["cons_disc_2026"] = cd["FY2024"], cd["FY2026"]
    share25 = {int(r["year"]): r["share_of_orders"] for r in bands if r["discount_band"] == "25%+"}
    f["deep_share_2024"], f["deep_share_2026"] = share25[2024], share25[2026]
    allb = {r["discount_band"]: r for r in bsum if r["period"] == "All years"}
    f["gm_band_0"], f["gm_band_25"] = allb["0%"]["gross_margin_pct"], allb["25%+"]["gross_margin_pct"]

    fo = opex["Fulfillment"]
    f["ful_growth_ytd"], f["rev_growth_ytd_opex"] = fo["growth_ytd26_vs_ytd25"], fo["revenue_growth_ytd26_vs_ytd25"]
    f["ful_growth_fy25"] = fo["growth_fy25_vs_fy24"]
    f["ful_pct_fy24"], f["ful_pct_ytd26"] = fo["pct_of_revenue_fy2024"], fo["pct_of_revenue_fy2026_ytd"]
    f["mkt_growth_ytd"] = opex["Marketing"]["growth_ytd26_vs_ytd25"]
    f["mkt_pct_fy24"], f["mkt_pct_ytd26"] = opex["Marketing"]["pct_of_revenue_fy2024"], opex["Marketing"]["pct_of_revenue_fy2026_ytd"]

    def cpo(year):
        rows = [r for r in ful if r["year_quarter"].startswith(str(year))]
        return sum(r["fulfillment_cost"] for r in rows) / sum(r["orders"] for r in rows)
    f["cpo_2024"], f["cpo_2026"] = cpo(2024), cpo(2026)

    furn = returns["Outdoor Furniture"]
    others = [r for k, r in returns.items() if k != "Outdoor Furniture"]
    f["furn_return_rate"] = rec3["furniture_return_rate"]          # TTM, consumer orders
    f["other_return_rate"] = rec3["other_orders_return_rate"]
    f["furn_margin_before"], f["furn_margin_after"] = furn["margin_before_returns"], furn["margin_after_returns"]
    f["furn_rev_share_2026"] = next(r["revenue_share"] for r in cat if r["year"] == 2026 and r["category"] == "Outdoor Furniture")
    f["furn_gm_2026"] = next(r["gross_margin_pct"] for r in cat if r["year"] == 2026 and r["category"] == "Outdoor Furniture")
    f["furn_rank_2026"] = next(r["revenue_rank"] for r in cat if r["year"] == 2026 and r["category"] == "Outdoor Furniture")
    f["furn_return_cost_ttm"] = rec3["return_margin_cost_ttm"]
    f["max_other_return_rate"] = max(r["return_rate_orders"] for r in others)

    soc = {int(r["year"]): r for r in cac if r["channel"] == "Paid Social"}
    sea = {int(r["year"]): r for r in cac if r["channel"] == "Paid Search"}
    f["social_cac_2024"], f["social_cac_2026"] = soc[2024]["cac"], soc[2026]["cac"]
    f["search_cac_2026"] = sea[2026]["cac"]
    f["social_spend_2024"], f["social_spend_2026"] = soc[2024]["spend"], soc[2026]["spend"]
    f["social_r365"] = ret["Paid Social"]["repeat_365d"]
    consumer_ch = ["Paid Search", "Organic", "Email/Referral"]
    f["other_r365_min"] = min(ret[c]["repeat_365d"] for c in consumer_ch)
    f["other_r365_max"] = max(ret[c]["repeat_365d"] for c in consumer_ch)
    f["social_ltv_cac"], f["search_ltv_cac"] = ltv["Paid Social"]["gp365_to_cac"], ltv["Paid Search"]["gp365_to_cac"]
    f["social_gp365"], f["search_gp365"] = ltv["Paid Social"]["gross_profit_per_customer_365d"], ltv["Paid Search"]["gross_profit_per_customer_365d"]

    r26 = sorted([r for r in reg if r["year"] == 2026 and r["region"] != "Unknown"], key=lambda r: -r["yoy_growth_jan_nov"])
    best = r26[0]
    f["best_region"], f["best_region_growth"] = best["region"], best["yoy_growth_jan_nov"]
    f["best_region_disc"] = best["consumer_discount_rate"]
    f["best_region_gm"] = best["gross_margin_pct"]
    f["others_region_growth"] = (sum(r["revenue_jan_nov"] for r in r26[1:]) /
                                 sum(next(x["revenue_jan_nov"] for x in reg if x["year"] == 2025 and x["region"] == r["region"]) for r in r26[1:]) - 1)
    f["others_region_disc_min"] = min(r["consumer_discount_rate"] for r in r26[1:])
    f["best_region_rank_2024"] = next(r["revenue_rank"] for r in reg if r["year"] == 2024 and r["region"] == best["region"])

    w, c = seg["Wholesale"], seg["Consumer"]
    f["ws_share"], f["ws_gm"], f["cons_gm"] = w["revenue_share"], w["gross_margin_pct"], c["gross_margin_pct"]
    f["ws_reorder"], f["cons_reorder"] = w["reorder_within_180d_of_last_2025_order"], c["reorder_within_180d_of_last_2025_order"]
    f["ws_aov"], f["cons_aov"] = w["aov"], c["aov"]

    f["season_nov"], f["season_dec"] = seas[11]["seasonality_index"], seas[12]["seasonality_index"]
    f["season_feb"] = seas[2]["seasonality_index"]
    f["repeat_fy24"], f["repeat_ytd26"] = kpi["FY2024"]["repeat_customer_rate"], kpi["FY2026 YTD (Jan-Nov)"]["repeat_customer_rate"]
    f["aov_fy24"], f["aov_ytd26"] = kpi["FY2024"]["aov"], kpi["FY2026 YTD (Jan-Nov)"]["aov"]

    rev_only = [t for t in top if t["list_membership"] == "Top 10 revenue only"]
    f["top_rev_only_n"] = len(rev_only)
    f["top_rev_only_furn"] = sum(1 for t in rev_only if t["category"] == "Outdoor Furniture")

    b = rec1["Base case"]
    f["rec1"] = {k: b[k] for k in ("orders", "gross_sales", "avg_discount", "recovered_discount_if_all_kept",
                                   "lost_order_share", "gain_on_kept_orders", "gross_profit_lost_on_dropped_orders",
                                   "net_gross_profit_impact", "current_gross_profit")}
    f["rec1_low"] = rec1["Low volume loss"]["net_gross_profit_impact"]
    f["rec1_high"] = rec1["High volume loss"]["net_gross_profit_impact"]
    f["rec2"] = rec2
    f["rec3"] = rec3
    f["rec_total"] = b["net_gross_profit_impact"] + rec2["net_gross_profit_impact"] + rec3["net_gross_profit_impact"]
    f["rec_total_margin_pts"] = f["rec_total"] / ttm["revenue"]

    # ---------------- sentences
    f["insights"] = [
        f"Revenue grew {pct(f['rev_growth_fy25'])} in FY2025 and {pct(f['rev_growth_ytd26'])} in FY2026 YTD (vs Jan-Nov 2025), "
        f"but gross margin slid from {pct(f['gm_fy24'])} to {pct(f['gm_ytd26'])} and operating margin from "
        f"{pct(f['om_fy24'])} to {pct(f['om_ytd26'])}.",
        f"Discounting is the biggest margin leak: the average consumer discount rose from {pct(f['cons_disc_fy24'])} to "
        f"{pct(f['cons_disc_2026'])} of gross sales, and orders at 25%+ off went from {pct(f['deep_share_2024'])} to "
        f"{pct(f['deep_share_2026'])} of consumer orders. Those orders earn a {pct(f['gm_band_25'])} gross margin vs "
        f"{pct(f['gm_band_0'])} at full price.",
        f"Outdoor Furniture is the #{int(f['furn_rank_2026'])} category ({pct(f['furn_rev_share_2026'])} of FY2026 revenue) but has the "
        f"lowest margin. In the last 12 months {pct(f['furn_return_rate'])} of its consumer orders were returned (other orders: "
        f"{pct(f['other_return_rate'])}), costing {money(f['furn_return_cost_ttm'])} of gross profit.",
        f"Paid Social CAC rose from ${f['social_cac_2024']:.0f} (FY2024) to ${f['social_cac_2026']:.0f} (FY2026 YTD), and only "
        f"{pct(f['social_r365'])} of its new customers reorder within a year vs {pct(f['other_r365_min'])}-{pct(f['other_r365_max'])} "
        f"for other consumer channels.",
        f"Fulfillment cost is up {pct(f['ful_growth_ytd'])} YTD against {pct(f['rev_growth_ytd_opex'])} revenue growth "
        f"(${f['cpo_2024']:.2f} to ${f['cpo_2026']:.2f} per order). {f['best_region']} is the standout region: "
        f"{pct(f['best_region_growth'])} like-for-like growth with the lowest consumer discount rate ({pct(f['best_region_disc'])}).",
    ]
    r1, r2, r3 = f["rec1"], f["rec2"], f["rec3"]
    f["recommendations"] = [
        {"title": "Cap consumer promotions at 20% off",
         "owner": "Head of E-commerce / Marketing",
         "impact": r1["net_gross_profit_impact"],
         "text": f"{int(r1['orders']):,} consumer orders in the last 12 months used discounts above 20% "
                 f"(average {pct(r1['avg_discount'])}). Capping them at 20% recovers {money(r1['recovered_discount_if_all_kept'])} of discount; "
                 f"assuming {pct(r1['lost_order_share'], 0)} of those orders would not happen, net impact is about "
                 f"{money(r1['net_gross_profit_impact'])} gross profit a year ({money(f['rec1_low'])} if only 10% are lost; "
                 f"{'a ' + money(-f['rec1_high']) + ' loss' if f['rec1_high'] < 0 else money(f['rec1_high'])} if 30% are lost). "
                 f"Validate with a holdout test before rolling out."},
        {"title": "Move 30% of Paid Social spend to Paid Search",
         "owner": "Performance Marketing Manager",
         "impact": r2["net_gross_profit_impact"],
         "text": f"Shifting {money(r2['spend_moved'])} of the {money(r2['social_spend_ttm'])} TTM Paid Social budget forgoes about "
                 f"{int(r2['social_customers_forgone']):,} social customers (CAC ${r2['social_cac_ttm']:.0f}, ${r2['social_gp365_per_customer']:.0f} "
                 f"first-year gross profit each) and buys about {int(r2['search_customers_gained']):,} search customers at a 25% higher marginal CAC "
                 f"(${r2['search_marginal_cac']:.0f}, ${r2['search_gp365_per_customer']:.0f} each): about {money(r2['net_gross_profit_impact'])} more first-year gross profit."},
        {"title": "Cut Outdoor Furniture returns by a third",
         "owner": "Merchandising + Customer Experience",
         "impact": r3["net_gross_profit_impact"],
         "text": f"Furniture's TTM return rate is {pct(r3['furniture_return_rate'])} vs {pct(r3['other_orders_return_rate'])} for other orders, and each "
                 f"return costs ${r3['margin_cost_per_return']:.0f} in lost gross profit. Better dimensions/material detail, assembly content and "
                 f"packaging that bring the rate to {pct(r3['target_return_rate'])} save about {money(r3['net_gross_profit_impact'])} a year and lift "
                 f"furniture margin from {pct(r3['gross_margin_after_returns'])} to {pct(r3['gross_margin_if_achieved'])}."},
    ]
    return f


# ------------------------------------------------------------------ dashboard payload
def dashboard_payload(feeds, f):
    def rows(name, cols):
        return [[r[c] for c in cols] for r in feeds[name]]

    months = sorted({r["m"] for r in feeds["orders_cube"]})
    return {
        "meta": {"company": "Larkspur Home & Outdoor Co. (fictional)", "asOf": "2026-11-30",
                 "months": months},
        "orders": {"cols": ["m", "ch", "rg", "orders", "gross", "disc", "rev", "gp", "returns", "new_orders", "new_rev"],
                   "rows": rows("orders_cube", ["m", "ch", "rg", "orders", "gross", "disc", "rev", "gp", "returns",
                                                "new_orders", "new_rev"])},
        "category": rows("category_cube", ["y", "ch", "rg", "cat", "rev", "gp"]),
        "discount": rows("discount_cube", ["y", "ch", "rg", "band", "orders", "rev", "gp"]),
        "repeat": {f"{r['y']}|{r['ch']}|{r['rg']}": [r["customers"], r["repeat_customers"]] for r in feeds["repeat_rate"]},
        "cohorts": rows("cohort_cube", ["q", "ch", "rg", "n", "r90", "r180", "r365"]),
        "cohortDays": {r["q"]: r["days_observed"] for r in feeds["cohort_bounds"]},
        "cac": rows("cac", ["y", "ch", "spend", "new_customers"]),
        "pnl": rows("pnl_monthly", ["m", "rev", "gp", "marketing", "payroll", "fulfillment", "rent", "software", "ga",
                                    "opex", "op"]),
        "insights": f["insights"],
        "recommendations": [{"title": r["title"], "owner": r["owner"], "impact": round(r["impact"]), "text": r["text"]}
                            for r in f["recommendations"]],
        "recTotal": round(f["rec_total"]),
        "recTotalPts": f["rec_total_margin_pts"],
    }
