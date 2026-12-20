"""
02_clean_data.py - Clean the raw exports into analysis-ready CSVs.

Reads  data/raw/*.csv
Writes data/clean/*.csv, data/cleaning_log.md, data/data_dictionary.md

Every rule below is counted and written to the cleaning log so the
row counts can be audited. Rules are applied in a fixed order; the
same input always produces the same output.
"""
import csv
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
CLEAN.mkdir(parents=True, exist_ok=True)

WINDOW_START, ASOF = date(2024, 1, 1), date(2026, 11, 30)
log = []          # (table, rule, rows affected)
summary = {}      # table -> (raw rows, clean rows)


def note(table, rule, n):
    log.append((table, rule, n))


def read(name):
    with open(RAW / name, newline="") as f:
        return list(csv.DictReader(f))


def write(name, fields, rows):
    with open(CLEAN / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def parse_date(s):
    s = (s or "").strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%b %d, %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def parse_money(s):
    s = (s or "").strip().replace("$", "").replace(",", "")
    if s == "":
        return None
    return float(s)


def key(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


CHANNEL_MAP = {
    "paidsearch": "Paid Search", "sem": "Paid Search", "searchads": "Paid Search",
    "paidsocial": "Paid Social", "socialpaid": "Paid Social", "socialads": "Paid Social",
    "organic": "Organic", "seo": "Organic", "organicsearch": "Organic", "organicdirect": "Organic",
    "emailreferral": "Email/Referral", "email": "Email/Referral", "referral": "Email/Referral",
    "wholesalerep": "Wholesale Rep", "rep": "Wholesale Rep", "salesrep": "Wholesale Rep",
}
REGION_MAP = {
    "northeast": "Northeast", "ne": "Northeast",
    "southeast": "Southeast", "se": "Southeast",
    "midwest": "Midwest", "mw": "Midwest",
    "southwest": "Southwest", "sw": "Southwest",
    "west": "West", "w": "West", "westcoast": "West",
}
SEGMENT_MAP = {"consumer": "Consumer", "b2c": "Consumer", "dtc": "Consumer",
               "wholesale": "Wholesale", "b2b": "Wholesale"}
ORDER_CHANNEL_MAP = {"online": "Online", "web": "Online", "ecommerce": "Online",
                     "wholesale": "Wholesale", "b2bportal": "Wholesale"}
CATEGORY_MAP = {
    "outdoorfurniture": "Outdoor Furniture", "patiofurniture": "Outdoor Furniture",
    "grillsoutdoorcooking": "Grills & Outdoor Cooking",
    "patiogardendecor": "Patio & Garden Decor", "gardendecor": "Patio & Garden Decor",
    "outdoorlighting": "Outdoor Lighting", "lighting": "Outdoor Lighting",
    "kitchendining": "Kitchen & Dining",
    "beddingtextiles": "Bedding & Textiles", "textiles": "Bedding & Textiles",
    "campingtravel": "Camping & Travel", "camping": "Camping & Travel",
}
OPEX_CATEGORY_MAP = {"marketing": "Marketing", "payroll": "Payroll", "rentfacilities": "Rent & Facilities",
                     "fulfillment": "Fulfillment", "softwareit": "Software & IT", "ga": "G&A"}


def std(value, mapping, table, field, counter):
    k = key(value)
    if k not in mapping:
        return None
    out = mapping[k]
    if value != out:
        counter[field] += 1
    return out


def dedupe_exact(rows, table):
    seen, out = set(), []
    for r in rows:
        t = tuple(r.values())
        if t in seen:
            continue
        seen.add(t)
        out.append(r)
    note(table, "Removed exact duplicate rows", len(rows) - len(out))
    return out


# ------------------------------------------------------------------ products
raw = read("products.csv")
rows = dedupe_exact(raw, "products")
fixed = Counter()
prods = {}
for r in rows:
    sku = r["sku"].strip().upper()
    if sku != r["sku"]:
        fixed["sku"] += 1
    if sku in prods:
        fixed["dup_sku"] += 1
        continue
    cat = std(r["category"], CATEGORY_MAP, "products", "category", fixed)
    lp = r["list_price"]
    price = parse_money(lp)
    if "$" in lp or "," in lp:
        fixed["price_text"] += 1
    prods[sku] = {"sku": sku, "product_name": r["product_name"].strip(), "category": cat,
                  "unit_cost": parse_money(r["unit_cost"]), "list_price": price}
# impute missing unit cost from the category median cost-to-list ratio
ratios = defaultdict(list)
for p in prods.values():
    if p["unit_cost"] is not None:
        ratios[p["category"]].append(p["unit_cost"] / p["list_price"])
for p in prods.values():
    if p["unit_cost"] is None:
        p["unit_cost"] = round(p["list_price"] * statistics.median(ratios[p["category"]]), 2)
        fixed["cost_imputed"] += 1
note("products", "Trimmed/upper-cased SKU codes", fixed["sku"])
note("products", "Removed duplicate SKU rows (near-duplicates)", fixed["dup_sku"])
note("products", "Mapped category aliases/casing to 7 standard categories", fixed["category"])
note("products", "Parsed list prices stored as text with $ or commas", fixed["price_text"])
note("products", "Imputed missing unit_cost from category median cost/list ratio", fixed["cost_imputed"])
products = sorted(prods.values(), key=lambda p: p["sku"])
write("products.csv", ["sku", "product_name", "category", "unit_cost", "list_price"], products)
summary["products"] = (len(raw), len(products))

# ------------------------------------------------------------------ customers
raw = read("customers.csv")
rows = dedupe_exact(raw, "customers")
fixed = Counter()
custs = {}
for r in rows:
    cid = r["customer_id"].strip().upper()
    if cid in custs:
        fixed["near_dup"] += 1
        continue
    d = parse_date(r["signup_date"])
    if d and r["signup_date"].strip() != d.isoformat():
        fixed["date_fmt"] += 1
    region_raw = r["region"]
    region = std(region_raw, REGION_MAP, "customers", "region", fixed) if region_raw.strip() else None
    if region is None:
        fixed["region_missing"] += 1
    custs[cid] = {"customer_id": cid, "signup_date": d,
                  "acquisition_channel": std(r["acquisition_channel"], CHANNEL_MAP, "customers", "channel", fixed),
                  "region": region,
                  "segment": std(r["segment"], SEGMENT_MAP, "customers", "segment", fixed)}
note("customers", "Removed near-duplicate rows (same customer_id, different casing/spacing)", fixed["near_dup"])
note("customers", "Converted signup_date from MM/DD/YYYY or 'Mon DD, YYYY' to ISO YYYY-MM-DD", fixed["date_fmt"])
note("customers", "Mapped acquisition_channel aliases/casing to 5 standard channels", fixed["channel"])
note("customers", "Mapped region abbreviations/aliases/casing to 5 standard regions", fixed["region"])
note("customers", "Mapped segment aliases (B2C/DTC/B2B) to Consumer/Wholesale", fixed["segment"])

# ------------------------------------------------------------------ orders
raw = read("orders.csv")
rows = dedupe_exact(raw, "orders")
fixed = Counter()
ords = {}
for r in rows:
    oid = r["order_id"].strip().upper()
    if oid in ords:
        fixed["near_dup"] += 1
        continue
    cid = r["customer_id"].strip().upper()
    if cid != r["customer_id"]:
        fixed["cid"] += 1
    d = parse_date(r["order_date"])
    if d and r["order_date"].strip() != d.isoformat():
        fixed["date_fmt"] += 1
    if d is None or not (WINDOW_START <= d <= ASOF):
        fixed["out_window"] += 1
        ords[oid] = None          # remember the id so its line items are dropped too
        continue
    # discount: stored as 0.15, 15 or 15%
    ds = r["discount_pct"].strip()
    if ds == "":
        disc = 0.0
        fixed["disc_missing"] += 1
    else:
        v = float(ds.rstrip("%"))
        if ds.endswith("%") or v > 1:
            v = v / 100
            fixed["disc_scale"] += 1
        if v < 0 or v > 0.6:
            fixed["disc_impossible"] += 1
            v = None
        disc = v
    ship = parse_money(r["shipping_cost"])
    if ship is not None and ship < 0:
        ship = -ship
        fixed["ship_negative"] += 1
    rf = r["returned_flag"].strip().upper()
    returned = 1 if rf in ("Y", "YES", "1", "TRUE") else 0
    if rf not in ("Y", "N"):
        fixed["ret_flag"] += 1
    region = std(r["region"], REGION_MAP, "orders", "region", fixed) if r["region"].strip() else None
    ords[oid] = {"order_id": oid, "customer_id": cid, "order_date": d,
                 "channel": std(r["channel"], ORDER_CHANNEL_MAP, "orders", "channel", fixed),
                 "region": region, "discount_pct": disc, "shipping_cost": ship, "returned": returned}
dropped_ids = {k for k, v in ords.items() if v is None}
orders = {k: v for k, v in ords.items() if v is not None}
missing_cust = [o for o in orders.values() if o["customer_id"] not in custs]
for o in missing_cust:
    del orders[o["order_id"]]
# fill missing order region from the customer's region
for o in orders.values():
    if o["region"] is None and custs[o["customer_id"]]["region"] is not None:
        o["region"] = custs[o["customer_id"]]["region"]
        fixed["region_missing"] += 1
# impossible discounts -> median discount of the same channel & month
by_cm = defaultdict(list)
for o in orders.values():
    if o["discount_pct"] is not None:
        by_cm[(o["channel"], o["order_date"].strftime("%Y-%m"))].append(o["discount_pct"])
for o in orders.values():
    if o["discount_pct"] is None:
        o["discount_pct"] = statistics.median(by_cm[(o["channel"], o["order_date"].strftime("%Y-%m"))])

note("orders", "Removed near-duplicate rows (same order_id with different spacing/casing)", fixed["near_dup"])
note("orders", "Trimmed/upper-cased customer_id so it matches the customer table", fixed["cid"])
note("orders", "Converted order_date to ISO YYYY-MM-DD", fixed["date_fmt"])
note("orders", "Dropped orders dated outside the reporting window (year typos such as 2014/2035/2062)", fixed["out_window"])
note("orders", "Dropped orders whose customer_id is not in the customer table", len(missing_cust))
note("orders", "Mapped channel aliases (Web, E-commerce, B2B Portal) to Online/Wholesale", fixed["channel"])
note("orders", "Mapped region abbreviations/aliases/casing to 5 standard regions", fixed["region"])
note("orders", "Filled missing ship-to region from the customer record", fixed["region_missing"])
note("orders", "Rescaled discounts entered as whole numbers or with % (15 or 15% -> 0.15)", fixed["disc_scale"])
note("orders", "Set blank discount_pct to 0 (no promo code recorded)", fixed["disc_missing"])
note("orders", "Replaced impossible discounts (<0% or >60%) with channel-month median", fixed["disc_impossible"])
note("orders", "Converted negative shipping_cost (sign error) to positive", fixed["ship_negative"])
note("orders", "Standardized returned_flag (Yes/1/TRUE/No/0/FALSE/blank) to 1/0", fixed["ret_flag"])

# ------------------------------------------------------------------ order items
raw = read("order_items.csv")
rows = dedupe_exact(raw, "order_items")
fixed = Counter()
items = []
for r in rows:
    oid = r["order_id"].strip().upper()
    sku = r["sku"].strip().upper()
    if sku != r["sku"]:
        fixed["sku"] += 1
    if oid in dropped_ids:
        fixed["parent_dropped"] += 1
        continue
    if oid not in orders:
        fixed["orphan"] += 1
        continue
    if sku not in prods:
        fixed["bad_sku"] += 1
        continue
    qty = int(r["qty"])
    if qty <= 0:
        fixed["qty"] += 1
        continue
    up_raw = r["unit_price"]
    if "$" in up_raw or "," in up_raw:
        fixed["price_text"] += 1
    items.append({"order_id": oid, "sku": sku, "qty": qty, "unit_price": parse_money(up_raw)})
# same order + SKU appearing twice after SKU codes are standardized
seen, dedup = set(), []
for it in items:
    k = (it["order_id"], it["sku"])
    if k in seen:
        fixed["dup_line"] += 1
        continue
    seen.add(k)
    dedup.append(it)
items = dedup
# impute missing unit price: median price of that SKU in the same order channel
px = defaultdict(list)
for it in items:
    if it["unit_price"] is not None:
        px[(it["sku"], orders[it["order_id"]]["channel"])].append(it["unit_price"])
for it in items:
    if it["unit_price"] is None:
        k = (it["sku"], orders[it["order_id"]]["channel"])
        it["unit_price"] = statistics.median(px[k]) if px[k] else prods[it["sku"]]["list_price"]
        fixed["price_missing"] += 1
note("order_items", "Trimmed/upper-cased SKU codes", fixed["sku"])
note("order_items", "Dropped line items whose order was dropped (out-of-window date)", fixed["parent_dropped"])
note("order_items", "Dropped orphan line items (order_id not in orders export)", fixed["orphan"])
note("order_items", "Dropped line items with an unknown SKU", fixed["bad_sku"])
note("order_items", "Dropped line items with zero or negative quantity", fixed["qty"])
note("order_items", "Removed near-duplicate lines (same order_id + SKU after standardizing)", fixed["dup_line"])
note("order_items", "Parsed unit prices stored as text with $ or commas", fixed["price_text"])
note("order_items", "Imputed missing unit_price with the SKU's median price in the same channel", fixed["price_missing"])

# orders with no surviving line items cannot be valued
with_items = {it["order_id"] for it in items}
empty = [k for k in orders if k not in with_items]
for k in empty:
    del orders[k]
note("orders", "Dropped orders left with no valid line items", len(empty))

# missing shipping cost -> median shipping for same channel and same number of line items
lines_per = Counter(it["order_id"] for it in items)
sh = defaultdict(list)
for o in orders.values():
    if o["shipping_cost"] is not None:
        sh[(o["channel"], min(lines_per[o["order_id"]], 4))].append(o["shipping_cost"])
n = 0
for o in orders.values():
    if o["shipping_cost"] is None:
        o["shipping_cost"] = round(statistics.median(sh[(o["channel"], min(lines_per[o["order_id"]], 4))]), 2)
        n += 1
note("orders", "Imputed missing shipping_cost with channel x line-count median", n)

# ------------------------------------------------------------------ customer fixes that need orders
first_order = {}
for o in sorted(orders.values(), key=lambda o: o["order_date"]):
    first_order.setdefault(o["customer_id"], o["order_date"])
cust_regions = defaultdict(Counter)
for o in orders.values():
    if o["region"] is not None:
        cust_regions[o["customer_id"]][o["region"]] += 1
fut = after = reg = 0
for c in custs.values():
    fo = first_order.get(c["customer_id"])
    if c["signup_date"] is None or c["signup_date"] > ASOF:
        c["signup_date"] = fo
        fut += 1
    elif fo and c["signup_date"] > fo:
        c["signup_date"] = fo
        after += 1
    if c["region"] is None:
        regs = cust_regions.get(c["customer_id"])
        c["region"] = regs.most_common(1)[0][0] if regs else "Unknown"
        reg += 1
note("customers", "Signup date in the future (e.g. 2099): replaced with first order date (blank if never ordered)", fut)
note("customers", "Signup date after first order (impossible): replaced with first order date", after)
note("customers", "Filled missing region from the customer's most common ship-to region ('Unknown' if no orders)", reg)
# orders whose ship-to region AND customer region were both blank: use the customer's filled region
n = 0
for o in orders.values():
    if o["region"] is None:
        o["region"] = custs[o["customer_id"]]["region"]
        n += 1
note("orders", "Filled remaining blank ship-to regions after the customer region was filled", n)
customers = sorted(custs.values(), key=lambda c: c["customer_id"])
for c in customers:
    c["signup_date"] = c["signup_date"].isoformat() if c["signup_date"] else ""
write("customers.csv", ["customer_id", "signup_date", "acquisition_channel", "region", "segment"], customers)
summary["customers"] = (0, len(customers))

olist = sorted(orders.values(), key=lambda o: o["order_id"])
for o in olist:
    o["order_date"] = o["order_date"].isoformat()
    o["discount_pct"] = round(o["discount_pct"], 4)
write("orders.csv", ["order_id", "customer_id", "order_date", "channel", "region", "discount_pct",
                     "shipping_cost", "returned"], olist)
summary["orders"] = (0, len(olist))
items = [it for it in items if it["order_id"] in orders]
items.sort(key=lambda it: (it["order_id"], it["sku"]))
write("order_items.csv", ["order_id", "sku", "qty", "unit_price"], items)
summary["order_items"] = (0, len(items))

# ------------------------------------------------------------------ marketing spend
raw = read("marketing_spend.csv")
rows = dedupe_exact(raw, "marketing_spend")
fixed = Counter()
ms = {}
for r in rows:
    m = r["month"].strip()
    if not re.match(r"^\d{4}-\d{2}$", m):
        m = datetime.strptime(m, "%b-%Y").strftime("%Y-%m")
        fixed["month"] += 1
    ch = std(r["channel"], CHANNEL_MAP, "marketing_spend", "channel", fixed)
    if "$" in r["spend"] or "," in r["spend"]:
        fixed["money"] += 1
    k = (m, ch)
    if k in ms:
        fixed["dup"] += 1
        continue
    ms[k] = {"month": m, "channel": ch, "spend": parse_money(r["spend"])}
note("marketing_spend", "Converted month labels like 'Jan-2024' to YYYY-MM", fixed["month"])
note("marketing_spend", "Mapped channel aliases/casing to 5 standard channels", fixed["channel"])
note("marketing_spend", "Parsed spend stored as text with $ or commas", fixed["money"])
note("marketing_spend", "Removed duplicate month x channel rows after standardizing", fixed["dup"])
mrows = sorted(ms.values(), key=lambda r: (r["month"], r["channel"]))
write("marketing_spend.csv", ["month", "channel", "spend"], mrows)
summary["marketing_spend"] = (len(raw), len(mrows))

# ------------------------------------------------------------------ operating expenses
raw = read("operating_expenses.csv")
rows = dedupe_exact(raw, "operating_expenses")
fixed = Counter()
ox = {}
for r in rows:
    cat = std(r["category"], OPEX_CATEGORY_MAP, "operating_expenses", "category", fixed)
    if "$" in r["amount"] or "," in r["amount"]:
        fixed["money"] += 1
    k = (r["month"].strip(), cat, r["subcategory"].strip())
    if k in ox:
        fixed["dup"] += 1
        continue
    ox[k] = {"month": k[0], "category": cat, "subcategory": k[2], "amount": parse_money(r["amount"])}
note("operating_expenses", "Standardized category casing/whitespace", fixed["category"])
note("operating_expenses", "Parsed amounts stored as text with $ or commas", fixed["money"])
note("operating_expenses", "Removed duplicate month x category x subcategory rows after standardizing", fixed["dup"])
xrows = sorted(ox.values(), key=lambda r: (r["month"], r["category"], r["subcategory"]))
write("operating_expenses.csv", ["month", "category", "subcategory", "amount"], xrows)
summary["operating_expenses"] = (len(raw), len(xrows))

# ------------------------------------------------------------------ cleaning log
raw_counts = {t: sum(1 for _ in open(RAW / f"{t}.csv")) - 1 for t in summary}
lines = ["# Cleaning log", "",
         "Generated by `scripts/02_clean_data.py`. Raw files are the synthetic \"as exported\" data in "
         "`data/raw/`; clean files are in `data/clean/`. Rules run in the order listed.", "",
         "## Row counts", "", "| Table | Raw rows | Clean rows | Removed |", "|---|---:|---:|---:|"]
for t in ["customers", "products", "orders", "order_items", "marketing_spend", "operating_expenses"]:
    rc, cc = raw_counts[t], summary[t][1]
    lines.append(f"| {t} | {rc:,} | {cc:,} | {rc - cc:,} |")
lines += ["", "## Rules applied", "", "| Table | Rule | Rows affected |", "|---|---|---:|"]
for t, rule, n in log:
    lines.append(f"| {t} | {rule} | {n:,} |")
lines += ["", "Notes:",
          "- Reporting window is 2024-01-01 to 2026-11-30 (FY2026 is year-to-date; December 2026 is not closed).",
          "- A returned order is treated as a full refund. The analysis layer (sql/01_schema.sql) applies the "
          "return assumptions: 35% of returned goods are unsellable and written off, and return freight costs the "
          "same as outbound freight.", ""]
(ROOT / "data" / "cleaning_log.md").write_text("\n".join(lines))

# machine-readable copy for the Excel Data_Quality sheet
with open(CLEAN.parent / "cleaning_log.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["table", "rule", "rows_affected"])
    w.writerows(log)

# ------------------------------------------------------------------ data dictionary
DD = """# Data dictionary

All data is **synthetic**, generated by `scripts/01_generate_data.py` for a fictional company,
Larkspur Home & Outdoor Co. Clean tables live in `data/clean/`; raw exports with deliberate quality
problems live in `data/raw/` (same columns, messier values).

Reporting window: 2024-01-01 to 2026-11-30 (FY2024, FY2025, FY2026 year-to-date).

## customers.csv  (one row per customer account)
| Column | Type | Meaning |
|---|---|---|
| customer_id | text (PK) | Customer or wholesale account ID, e.g. C100231 |
| signup_date | date | Date the account was created. Blank for a few sign-ups with no valid date and no orders. Accounts created before 2024-01-01 are the existing customer base. |
| acquisition_channel | text | How the customer was acquired: Paid Search, Paid Social, Organic, Email/Referral, Wholesale Rep |
| region | text | Home region: Northeast, Southeast, Midwest, Southwest, West (Unknown if never recorded and never ordered) |
| segment | text | Consumer (direct-to-consumer) or Wholesale (independent retailer account) |

## products.csv  (one row per SKU)
| Column | Type | Meaning |
|---|---|---|
| sku | text (PK) | Product code, e.g. HO-1042 |
| product_name | text | Product name |
| category | text | One of 7 merchandise categories |
| unit_cost | decimal (USD) | Landed product cost per unit |
| list_price | decimal (USD) | Current consumer list price per unit |

## orders.csv  (one row per order)
| Column | Type | Meaning |
|---|---|---|
| order_id | text (PK) | Order number, e.g. SO-104377 |
| customer_id | text (FK customers) | Ordering customer / account |
| order_date | date | Order date |
| channel | text | Sales channel: Online (website) or Wholesale (B2B portal / rep order) |
| region | text | Ship-to region |
| discount_pct | decimal 0-1 | Order-level promotional / volume discount applied to all lines (0.15 = 15%) |
| shipping_cost | decimal (USD) | Outbound freight paid by the company (customers get free shipping) |
| returned | 0/1 | 1 if the order was returned and refunded in full |

## order_items.csv  (one row per order line)
| Column | Type | Meaning |
|---|---|---|
| order_id | text (FK orders) | Order number |
| sku | text (FK products) | Product |
| qty | integer | Units ordered |
| unit_price | decimal (USD) | Price per unit before the order-level discount (consumer = list price, wholesale = wholesale price) |

## marketing_spend.csv  (one row per month x acquisition channel)
| Column | Type | Meaning |
|---|---|---|
| month | text YYYY-MM | Month |
| channel | text | Acquisition channel the spend is attributed to |
| spend | decimal (USD) | Media, agency, platform, referral-credit or (for Wholesale Rep) trade show + rep commission spend |

## operating_expenses.csv  (one row per month x expense line)
| Column | Type | Meaning |
|---|---|---|
| month | text YYYY-MM | Month |
| category | text | Marketing, Payroll, Rent & Facilities, Fulfillment, Software & IT, G&A |
| subcategory | text | Detail line. Marketing lines match marketing_spend channels plus a non-attributable "Brand & Creative" line |
| amount | decimal (USD) | Expense amount |

## Derived measures (built in `sql/01_schema.sql`, table `fact_order_lines` / `fact_orders`)
| Measure | Definition |
|---|---|
| gross_sales | qty x unit_price |
| discount_amt | gross_sales x discount_pct |
| net_sales | gross_sales - discount_amt |
| refund_amt | net_sales if the order was returned, else 0 |
| net_revenue (**Revenue**) | net_sales - refund_amt |
| product_cogs | qty x unit_cost; for returned orders only the 35% written-off share is a cost (the rest is restocked) |
| freight | outbound shipping_cost, doubled for returned orders (return label), allocated to lines by gross-sales share |
| gross_profit | net_revenue - product_cogs - freight |
| gross margin % | gross_profit / net_revenue |
| operating profit | gross_profit - operating expenses |
| new-customer order | the customer's first order in the data **and** signup on/after 2024-01-01 |
| discount band | 0%, 1-9%, 10-14%, 15-19%, 20-24%, 25%+ |
"""
(ROOT / "data" / "data_dictionary.md").write_text(DD)

for t, (r, c) in summary.items():
    print(f"{t}: raw={raw_counts[t]} clean={c}")
