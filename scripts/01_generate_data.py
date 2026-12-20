"""
01_generate_data.py - Generate the synthetic "as exported" raw data for the
Business Performance & Financial Analytics project.

Company (fictional): Larkspur Home & Outdoor Co. - a home & outdoor goods
retailer that sells direct-to-consumer online and wholesale to independent
retailers through sales reps. Revenue is roughly $9-12M a year.

Reporting window: FY2024 and FY2025 (full calendar years) plus FY2026
year-to-date through 2026-11-30 (the books for December 2026 are not closed).

Everything here is synthetic. Nothing comes from a real company.

Assumptions baked into the simulation (the analysis should be able to find them):
  * Seasonality: holiday peak in Nov/Dec (Q4) plus a spring/early-summer bump
    for outdoor categories.
  * Revenue grows ~13-16% a year, but promotional discounting gets heavier every
    year, so gross margin erodes.
  * Outdoor Furniture is the largest category by revenue but has the lowest
    product margin, heavy freight, and a return rate ~3x the rest of the catalog,
    so its margin after returns is thin.
  * Paid Social is scaled up aggressively; its cost per acquired customer rises
    each year and its customers re-order less often than other channels.
  * The Southeast region grows faster and discounts less than other regions.
  * Wholesale is priced near cost x 1.4 (lower margin) but accounts re-order
    every ~5-6 weeks (high retention).
  * Fulfillment (3PL + warehouse) cost per order rises ~19% a year and a second
    warehouse opens mid-2025, so that department grows much faster than revenue.

Raw files deliberately contain export problems that 02_clean_data.py fixes:
duplicates, mixed date formats, inconsistent labels/aliases, mixed number
formats, missing values, and a handful of impossible values.
"""
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

START = date(2024, 1, 1)
ASOF = date(2026, 11, 30)

# Month-of-year demand multipliers (consumer). Q4 holiday peak + spring bump.
SEASON = {1: .80, 2: .76, 3: .92, 4: 1.02, 5: 1.14, 6: 1.08, 7: .95, 8: .88,
          9: .84, 10: .95, 11: 1.52, 12: 1.68}
REGIONS = ["Northeast", "Southeast", "Midwest", "Southwest", "West"]
CHANNELS = ["Paid Search", "Paid Social", "Organic", "Email/Referral"]

# Probability that a consumer places another order after each order, by channel.
P_REPEAT = {"Paid Search": .37, "Paid Social": .24, "Organic": .43, "Email/Referral": .48}


def years_since_start(d):
    return (d - START).days / 365.25


def month_list():
    out, y, m = [], 2024, 1
    while (y, m) <= (2026, 11):
        out.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


MONTHS = month_list()


def days_in_month(y, m):
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return (nxt - date(y, m, 1)).days


def random_day(y, m):
    """Random day in month, weighted toward Black Friday / Cyber Week and early December."""
    n = days_in_month(y, m)
    w = []
    for d in range(1, n + 1):
        wt = 1.0
        if m == 11 and d >= 20:
            wt = 2.3
        if m == 12 and d <= 3:
            wt = 2.0
        if m == 12 and d >= 22:
            wt = 0.45
        w.append(wt)
    return date(y, m, random.choices(range(1, n + 1), weights=w)[0])


def season_accept(d):
    return random.random() < SEASON[d.month] / 1.55


# ---------------------------------------------------------------- products
COLLECTIONS = ["Harbor", "Ridgeline", "Coastal", "Alder", "Summit", "Birch", "Canyon", "Meadow",
               "Driftwood", "Willow", "Granite", "Juniper", "Sable", "Linden"]
CATS = {
    # name: (n_skus, price_lo, price_hi, cost_ratio_lo, cost_ratio_hi, consumer_weight, wholesale_weight, nouns)
    "Outdoor Furniture": (18, 279, 1899, .42, .47, .17, .07,
                          ["Teak Lounge Chair", "Sectional Sofa", "Dining Set", "Adirondack Chair", "Chaise Lounge",
                           "Bistro Set", "Porch Swing", "Daybed", "Bar Stool Pair", "Loveseat", "Coffee Table",
                           "Rocking Chair"]),
    "Grills & Outdoor Cooking": (14, 149, 1299, .37, .42, .14, .06,
                                 ["Gas Grill", "Pellet Smoker", "Pizza Oven", "Charcoal Kettle", "Griddle Station",
                                  "Fire Pit Table", "Grill Cart", "Smoker Box"]),
    "Patio & Garden Decor": (20, 24, 189, .26, .31, .19, .26,
                             ["Planter Set", "Wind Chime", "Garden Stool", "Bird Bath", "Lantern Pair",
                              "Trellis Panel", "Outdoor Rug", "Wall Planter", "Garden Statue", "Doormat"]),
    "Outdoor Lighting": (16, 29, 249, .28, .33, .15, .20,
                         ["String Lights", "Solar Path Lights", "Wall Sconce", "Post Lantern", "LED Torch Set",
                          "Hanging Lantern", "Deck Light Kit", "Table Lamp"]),
    "Kitchen & Dining": (20, 18, 149, .30, .35, .14, .20,
                         ["Melamine Plate Set", "Tumbler Set", "Serving Board", "Pitcher", "Salad Bowl",
                          "Ice Bucket", "Utensil Set", "Napkin Set", "Drink Dispenser", "Cooler Bag"]),
    "Bedding & Textiles": (18, 39, 279, .24, .29, .13, .16,
                           ["Throw Blanket", "Outdoor Pillow Pair", "Hammock", "Quilt Set", "Seat Cushion",
                            "Beach Towel Set", "Linen Sheet Set", "Table Runner", "Pouf"]),
    "Camping & Travel": (18, 29, 449, .34, .39, .08, .05,
                         ["Camp Chair", "Two-Person Tent", "Sleeping Bag", "Daypack", "Camp Stove",
                          "Insulated Bottle", "Picnic Basket", "Camp Table", "Headlamp"]),
}


PRICE_SCALE = 1.15   # price ranges above are FY2023 catalog ranges; the FY2024 catalog is ~15% higher


def build_products():
    products, sku_n = [], 1001
    for cat, (n, lo, hi, cr_lo, cr_hi, _, _, nouns) in CATS.items():
        used = set()
        for i in range(n):
            while True:
                name = f"{random.choice(COLLECTIONS)} {random.choice(nouns)}"
                if name not in used:
                    used.add(name)
                    break
            price = math.exp(random.uniform(math.log(lo * PRICE_SCALE), math.log(hi * PRICE_SCALE)))
            price = round(price) - 0.01 if price > 100 else round(price) - 0.01
            cost = round(price * random.uniform(cr_lo, cr_hi), 2)
            products.append({"sku": f"HO-{sku_n}", "name": name, "category": cat,
                             "unit_cost": cost, "list_price": round(price, 2),
                             "pop": random.paretovariate(1.6)})  # popularity weight
            sku_n += 1
    return products


PRODUCTS = build_products()
BY_CAT = {c: [p for p in PRODUCTS if p["category"] == c] for c in CATS}


def wholesale_price(p):
    # Wholesale is priced at roughly cost x 1.5, never above 70% of list.
    return round(min(p["unit_cost"] * 1.50, p["list_price"] * 0.70), 2)


# ---------------------------------------------------------------- customers & orders
customers = []   # dicts
orders = []      # dicts with lines
cust_seq = [100001]
order_seq = [100001]


def new_cust_id():
    cid = f"C{cust_seq[0]}"
    cust_seq[0] += 1
    return cid


def pick_region(d):
    t = years_since_start(d)
    w = {"Northeast": .24, "Southeast": .19 + .045 * t, "Midwest": .20, "Southwest": .16, "West": .21}
    return random.choices(list(w), weights=list(w.values()))[0]


def draw_discount(d, channel, region, first_order):
    levels = [0, .05, .10, .15, .20, .25, .30, .35]
    t = years_since_start(d)
    w = [46 - 9.5 * t, 8, 20, 12 + 1.5 * t, 8 + 2.6 * t, 4 + 2.6 * t, 1.5 + 1.7 * t, .5 + 1.0 * t]
    promo = (d.month == 11 and d.day >= 20) or (d.month == 12 and d.day <= 3)
    if promo:
        w = [w[0] * .45] + w[1:4] + [x * 1.9 for x in w[4:]]
    if channel == "Paid Social" and first_order:
        w = [w[0] * .55] + w[1:4] + [x * 1.5 for x in w[4:]]
    if region == "Southeast":
        w = w[:4] + [x * .72 for x in w[4:]]
    return random.choices(levels, weights=[max(x, .1) for x in w])[0]


def consumer_lines(region):
    n = random.choices([1, 2, 3, 4], weights=[55, 30, 12, 3])[0]
    lines = {}
    cats = list(CATS)
    cw = [CATS[c][5] for c in cats]
    if region == "Southeast":   # bigger outdoor baskets in the Southeast
        cw = [w * (1.25 if c in ("Outdoor Furniture", "Grills & Outdoor Cooking") else 1) for c, w in zip(cats, cw)]
    for _ in range(n):
        cat = random.choices(cats, weights=cw)[0]
        p = random.choices(BY_CAT[cat], weights=[x["pop"] for x in BY_CAT[cat]])[0]
        big = cat in ("Outdoor Furniture", "Grills & Outdoor Cooking")
        qty = 1 if big and random.random() < .9 else random.choices([1, 2, 3, 4], weights=[80, 14, 4, 2])[0]
        if p["sku"] in lines:
            lines[p["sku"]]["qty"] += qty
        else:
            lines[p["sku"]] = {"sku": p["sku"], "qty": qty, "unit_price": p["list_price"], "p": p}
    return list(lines.values())


def consumer_shipping(lines, d):
    t = years_since_start(d)
    s = 7.5 + random.uniform(0, 4)
    for l in lines:
        cat = l["p"]["category"]
        if cat == "Outdoor Furniture":
            s += l["qty"] * random.uniform(48, 95)
        elif cat == "Grills & Outdoor Cooking":
            s += l["qty"] * random.uniform(24, 50)
        else:
            s += l["qty"] * 1.5
    return round(s * (1.05 ** t), 2)


def make_consumer_order(cust, d, first_order):
    region = cust["region"] if random.random() < .96 else random.choice(REGIONS)
    lines = consumer_lines(region)
    disc = draw_discount(d, cust["channel"], region, first_order)
    has_furn = any(l["p"]["category"] == "Outdoor Furniture" for l in lines)
    p_ret = .15 if has_furn else .042
    if disc >= .25:
        p_ret += .01
    if cust["channel"] == "Paid Social":
        p_ret *= 1.2
    oid = f"SO-{order_seq[0]}"
    order_seq[0] += 1
    orders.append({"order_id": oid, "customer_id": cust["id"], "date": d, "channel": "Online",
                   "region": region, "discount": disc, "shipping": consumer_shipping(lines, d),
                   "returned": random.random() < p_ret, "lines": lines, "segment": "Consumer",
                   "acq": cust["channel"]})


def next_order_date(d, mean_gap=105):
    nd = d + timedelta(days=int(10 + random.expovariate(1 / mean_gap)))
    while not season_accept(nd):
        nd += timedelta(days=int(5 + random.expovariate(1 / 35)))
    return nd


def run_chain(cust, first_date, first_is_new):
    d = first_date
    first = first_is_new
    while d <= ASOF:
        make_consumer_order(cust, d, first)
        first = False
        if random.random() >= P_REPEAT[cust["channel"]]:
            break
        d = next_order_date(d)


def fmt_signup(d):
    return d


# Existing consumer base (signed up before the reporting window).
for _ in range(7500):
    ch = random.choices(CHANNELS, weights=[.33, .14, .31, .22])[0]
    signup = date(2019, 6, 1) + timedelta(days=random.randint(0, (date(2023, 12, 31) - date(2019, 6, 1)).days))
    cust = {"id": new_cust_id(), "signup": signup, "channel": ch, "region": pick_region(date(2023, 1, 1)),
            "segment": "Consumer"}
    customers.append(cust)
    if random.random() < .55:
        d = START + timedelta(days=int(random.expovariate(1 / 330)))
        while not season_accept(d):
            d += timedelta(days=int(5 + random.expovariate(1 / 35)))
        run_chain(cust, d, False)

# New consumer customers acquired each month, by channel.
BASE_NEW = {"Paid Search": 180, "Paid Social": 102, "Organic": 128, "Email/Referral": 76}
GROWTH = {"Paid Search": 1.13, "Paid Social": 1.40, "Organic": 1.16, "Email/Referral": 1.19}
new_by_month_channel = {}
for (y, m) in MONTHS:
    mid = date(y, m, 15)
    t = years_since_start(mid)
    for ch in CHANNELS:
        n = BASE_NEW[ch] * SEASON[m] * (GROWTH[ch] ** t) * random.gauss(1, .05)
        n = max(0, int(round(n)))
        new_by_month_channel[(y, m, ch)] = n
        for _ in range(n):
            d = random_day(y, m)
            if d > ASOF:
                d = ASOF
            signup = d if random.random() < .8 else d - timedelta(days=random.randint(1, 45))
            if signup < START:
                signup = d
            cust = {"id": new_cust_id(), "signup": signup, "channel": ch, "region": pick_region(d),
                    "segment": "Consumer"}
            customers.append(cust)
            run_chain(cust, d, True)
        # Newsletter / account sign-ups that never purchased (about 9%).
        for _ in range(int(n * .09)):
            sd = random_day(y, m)
            customers.append({"id": new_cust_id(), "signup": min(sd, ASOF), "channel": ch,
                              "region": pick_region(sd), "segment": "Consumer"})

# ---------------------------------------------------------------- wholesale
W_CAT = list(CATS)
W_W = [CATS[c][6] for c in W_CAT]


def make_wholesale_order(acct, d):
    n = random.randint(4, 8)
    lines = {}
    for _ in range(n):
        cat = random.choices(W_CAT, weights=W_W)[0]
        p = random.choices(BY_CAT[cat], weights=[x["pop"] for x in BY_CAT[cat]])[0]
        qty = random.choice([2, 2, 4, 4, 6]) if cat in ("Outdoor Furniture", "Grills & Outdoor Cooking") \
            else random.choice([4, 6, 6, 8, 12, 12])
        if p["sku"] in lines:
            lines[p["sku"]]["qty"] += qty
        else:
            lines[p["sku"]] = {"sku": p["sku"], "qty": qty, "unit_price": wholesale_price(p), "p": p}
    lines = list(lines.values())
    value = sum(l["qty"] * l["unit_price"] for l in lines)
    disc = random.choices([0, .02, .05], weights=[70, 15, 15])[0]
    oid = f"SO-{order_seq[0]}"
    order_seq[0] += 1
    orders.append({"order_id": oid, "customer_id": acct["id"], "date": d, "channel": "Wholesale",
                   "region": acct["region"], "discount": disc,
                   "shipping": round(40 + value * .018 * (1.05 ** years_since_start(d)), 2),
                   "returned": random.random() < .015, "lines": lines, "segment": "Wholesale",
                   "acq": "Wholesale Rep"})


W_SEASON = {1: .8, 2: 1.05, 3: 1.15, 4: 1.1, 5: .95, 6: .85, 7: .85, 8: 1.1, 9: 1.2, 10: 1.15, 11: .9, 12: .7}


def wholesale_chain(acct, d):
    while d <= ASOF:
        make_wholesale_order(acct, d)
        if random.random() > .982:
            break
        d = d + timedelta(days=int(random.gammavariate(4, 9.5)) + 7)
        while random.random() > W_SEASON[d.month] / 1.2:
            d += timedelta(days=7)


new_wholesale_by_month = {}
for _ in range(68):   # existing wholesale accounts
    acct = {"id": new_cust_id(), "signup": date(2020, 1, 1) + timedelta(days=random.randint(0, 1430)),
            "channel": "Wholesale Rep", "region": random.choice(REGIONS), "segment": "Wholesale"}
    customers.append(acct)
    wholesale_chain(acct, START + timedelta(days=random.randint(0, 40)))
for (y, m) in MONTHS:
    t = years_since_start(date(y, m, 15))
    n = sum(1 for _ in range(6) if random.random() < (2.6 * 1.15 ** t) / 6)
    new_wholesale_by_month[(y, m)] = n
    for _ in range(n):
        d = random_day(y, m)
        acct = {"id": new_cust_id(), "signup": d - timedelta(days=random.randint(0, 20)),
                "channel": "Wholesale Rep", "region": pick_region(d), "segment": "Wholesale"}
        if acct["signup"] < START:
            acct["signup"] = d
        customers.append(acct)
        wholesale_chain(acct, d)

orders = [o for o in orders if START <= o["date"] <= ASOF]
orders.sort(key=lambda o: (o["date"], o["order_id"]))
for i, o in enumerate(orders):          # order numbers are issued sequentially by date
    o["order_id"] = f"SO-{100001 + i}"

# ---------------------------------------------------------------- monthly financial drivers
def ym(d):
    return (d.year, d.month)


month_stats = {k: {"rev": 0.0, "c_orders": 0, "w_orders": 0, "w_rev": 0.0} for k in MONTHS}
for o in orders:
    gross = sum(l["qty"] * l["unit_price"] for l in o["lines"])
    net = 0 if o["returned"] else gross * (1 - o["discount"])
    s = month_stats[ym(o["date"])]
    s["rev"] += net
    if o["segment"] == "Consumer":
        s["c_orders"] += 1
    else:
        s["w_orders"] += 1
        s["w_rev"] += net

# Marketing spend by channel (drives CAC). CAC = spend / new customers.
CAC0 = {"Paid Search": 66, "Paid Social": 56, "Organic": 14, "Email/Referral": 21}
CAC_G = {"Paid Search": 1.05, "Paid Social": 1.29, "Organic": 1.02, "Email/Referral": 1.03}
marketing = []
for (y, m) in MONTHS:
    t = years_since_start(date(y, m, 15))
    q4 = 1.15 if m in (11, 12) else 1.0
    for ch in CHANNELS:
        newc = new_by_month_channel[(y, m, ch)]
        spend = newc * CAC0[ch] * (CAC_G[ch] ** t) * (q4 if ch.startswith("Paid") else 1) * random.gauss(1, .06)
        marketing.append({"month": f"{y}-{m:02d}", "channel": ch, "spend": round(spend, 2)})
    # Wholesale rep program: trade shows + rep commissions (8% of wholesale sales).
    s = month_stats[(y, m)]
    # Wholesale account acquisition: trade shows (Jan & Aug) + rep recruiting/sampling.
    trade = 14000 if m in (1, 8) else 2600
    marketing.append({"month": f"{y}-{m:02d}", "channel": "Wholesale Rep",
                      "spend": round(trade * (1.06 ** t) + random.uniform(-300, 300), 2)})

opex = []
for (y, m) in MONTHS:
    mo = f"{y}-{m:02d}"
    t = years_since_start(date(y, m, 15))
    s = month_stats[(y, m)]
    for r in [x for x in marketing if x["month"] == mo]:
        opex.append({"month": mo, "category": "Marketing", "subcategory": r["channel"], "amount": r["spend"]})
    opex.append({"month": mo, "category": "Marketing", "subcategory": "Wholesale Rep Commissions",
                 "amount": round(s["w_rev"] * .07, 2)})   # 7% commission on wholesale sales
    opex.append({"month": mo, "category": "Marketing", "subcategory": "Brand & Creative",
                 "amount": round(14500 * (1.04 ** (y - 2024)) * random.gauss(1, .08), 2)})
    payroll = 104000 * (1.05 if y >= 2025 else 1) * (1.04 if y >= 2026 else 1)
    payroll += 11000 if m in (11, 12) else 0
    opex.append({"month": mo, "category": "Payroll", "subcategory": "Salaries & Benefits",
                 "amount": round(payroll * random.gauss(1, .015), 2)})
    rent = 19500 * (1.03 ** (y - 2024))
    opex.append({"month": mo, "category": "Rent & Facilities", "subcategory": "Office & Showroom Lease",
                 "amount": round(rent, 2)})
    cpo = 10.5 * (1.19 ** t)
    fixed = 12000 + (9500 if (y, m) >= (2025, 7) else 0)   # second warehouse opens Jul-2025
    opex.append({"month": mo, "category": "Fulfillment", "subcategory": "3PL Pick/Pack & Warehouse",
                 "amount": round(s["c_orders"] * cpo + s["w_orders"] * 45 * (1.08 ** t) + fixed, 2)})
    opex.append({"month": mo, "category": "Software & IT", "subcategory": "SaaS & Hosting",
                 "amount": round(10500 * (1.12 ** t) * random.gauss(1, .03), 2)})
    opex.append({"month": mo, "category": "G&A", "subcategory": "Insurance, Legal & Admin",
                 "amount": round(13500 * (1.04 ** t) * random.gauss(1, .07), 2)})

# ---------------------------------------------------------------- write messy raw files
def messy_date(d):
    r = random.random()
    if r < .80:
        return d.isoformat()
    if r < .92:
        return d.strftime("%m/%d/%Y")
    return d.strftime("%b %d, %Y")


def messy_text(s, aliases=None, p_alias=.04, p_case=.04, p_space=.03):
    if aliases and random.random() < p_alias:
        s = random.choice(aliases)
    if random.random() < p_case:
        s = random.choice([s.lower(), s.upper()])
    if random.random() < p_space:
        s = random.choice([" " + s, s + " ", " " + s + "  "])
    return s


CH_ALIASES = {"Paid Search": ["SEM", "paid search", "Paid-Search", "Search Ads"],
              "Paid Social": ["Social - Paid", "paid social", "Paid-Social", "Social Ads"],
              "Organic": ["SEO", "organic search", "Organic/Direct"],
              "Email/Referral": ["Email", "Referral", "email / referral"],
              "Wholesale Rep": ["Rep", "wholesale rep", "Sales Rep"]}
REG_ALIASES = {"Northeast": ["NE", "North East"], "Southeast": ["SE", "South East"],
               "Midwest": ["MW", "Mid-West"], "Southwest": ["SW", "South West"], "West": ["W", "West Coast"]}
SEG_ALIASES = {"Consumer": ["B2C", "consumer", "DTC"], "Wholesale": ["B2B", "wholesale"]}

# Customers
rows = []
first_order = {}
for o in orders:
    first_order.setdefault(o["customer_id"], o["date"])
for c in customers:
    signup = c["signup"]
    region = messy_text(c["region"], REG_ALIASES[c["region"]])
    if random.random() < .02:
        region = ""
    row = [c["id"], messy_date(signup), messy_text(c["channel"], CH_ALIASES[c["channel"]]), region,
           messy_text(c["segment"], SEG_ALIASES[c["segment"]], p_alias=.03)]
    rows.append(row)
# impossible values: signup date in the future / after first order
for row in random.sample(rows, 25):
    row[1] = random.choice(["2027-03-14", "2031-01-01", "12/31/2099"])
for row in random.sample(rows, 15):
    cid = row[0]
    if cid in first_order:
        row[1] = (first_order[cid] + timedelta(days=random.randint(3, 60))).isoformat()
dups = [list(r) for r in random.sample(rows, int(len(rows) * .01))]
near = []
for r in random.sample(rows, int(len(rows) * .005)):
    n = list(r)
    n[3] = (n[3].lower() + " ") if n[3] else n[3]
    n[2] = n[2].upper()
    near.append(n)
rows = rows + dups + near
random.shuffle(rows)
with open(RAW / "customers.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["customer_id", "signup_date", "acquisition_channel", "region", "segment"])
    w.writerows(rows)

# Products
CAT_ALIASES = {"Outdoor Furniture": ["Patio Furniture", "outdoor furniture"],
               "Grills & Outdoor Cooking": ["Grills/Outdoor Cooking", "grills & outdoor cooking"],
               "Patio & Garden Decor": ["Garden Decor", "patio & garden decor"],
               "Outdoor Lighting": ["Lighting", "outdoor lighting"],
               "Kitchen & Dining": ["Kitchen/Dining", "kitchen & dining"],
               "Bedding & Textiles": ["Textiles", "bedding & textiles"],
               "Camping & Travel": ["Camping", "camping & travel"]}
prows = []
for p in PRODUCTS:
    price = f"${p['list_price']:,.2f}" if random.random() < .15 else f"{p['list_price']:.2f}"
    prows.append([messy_text(p["sku"], p_case=.06, p_space=.05), p["name"],
                  messy_text(p["category"], CAT_ALIASES[p["category"]], p_alias=.12, p_case=.0),
                  f"{p['unit_cost']:.2f}", price])
for r in random.sample(prows, 3):
    r[3] = ""
prows.append(list(random.choice(prows)))   # duplicated product row
random.shuffle(prows)
with open(RAW / "products.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["sku", "product_name", "category", "unit_cost", "list_price"])
    w.writerows(prows)

# Orders + order items
orows, irows = [], []
for o in orders:
    d = o["discount"]
    r = random.random()
    if r < .84:
        disc = f"{d:.2f}" if d else random.choice(["0", "0.00"])
    elif r < .94:
        disc = f"{round(d * 100)}"
    else:
        disc = f"{round(d * 100)}%"
    if random.random() < .004:
        disc = ""
    ship = f"{o['shipping']:.2f}"
    if random.random() < .008:
        ship = ""
    elif random.random() < .002:
        ship = f"-{o['shipping']:.2f}"
    ret = random.choice(["Y", "Yes", "1", "TRUE"]) if o["returned"] else random.choice(["N", "N", "N", "No", "0", "FALSE", ""])
    region = messy_text(o["region"], REG_ALIASES[o["region"]])
    if random.random() < .015:
        region = ""
    cid = o["customer_id"]
    if random.random() < .006:
        cid = random.choice([cid.lower(), " " + cid, cid + " "])
    chan = messy_text(o["channel"], {"Online": ["Web", "online", "E-commerce"],
                                     "Wholesale": ["B2B Portal", "wholesale"]}[o["channel"]])
    orows.append([o["order_id"], cid, messy_date(o["date"]), chan, region, disc, ship, ret])
    for l in o["lines"]:
        up = f"{l['unit_price']:.2f}"
        if random.random() < .03:
            up = f"${l['unit_price']:,.2f}"
        if random.random() < .003:
            up = ""
        irows.append([o["order_id"], messy_text(l["sku"], p_case=.03, p_space=.02), str(l["qty"]), up])

# impossible / out-of-window dates (typos in the year)
for r in random.sample(orows, 18):
    r[2] = r[2].replace("2024", "2014").replace("2025", "2035").replace("2026", "2062")
# impossible discount values
for r in random.sample(orows, 9):
    r[5] = random.choice(["150", "1.5", "-10"])
# impossible item quantities
for r in random.sample(irows, 40):
    r[2] = random.choice(["0", "-1", "-2"])
od = [list(r) for r in random.sample(orows, int(len(orows) * .01))]
on = []
for r in random.sample(orows, int(len(orows) * .004)):
    n = list(r)
    n[0] = " " + n[0].lower() + " "
    on.append(n)
orows = orows + od + on
random.shuffle(orows)
idup = [list(r) for r in random.sample(irows, int(len(irows) * .01))]
# orphan line items (order header never exported)
orphans = [[f"SO-{900000 + i}", random.choice(PRODUCTS)["sku"], "1", "49.99"] for i in range(30)]
irows = irows + idup + orphans
random.shuffle(irows)
with open(RAW / "orders.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["order_id", "customer_id", "order_date", "channel", "region", "discount_pct", "shipping_cost",
                "returned_flag"])
    w.writerows(orows)
with open(RAW / "order_items.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["order_id", "sku", "qty", "unit_price"])
    w.writerows(irows)

# Marketing spend
mrows = []
for r in marketing:
    y, m = map(int, r["month"].split("-"))
    month = r["month"] if random.random() < .8 else date(y, m, 1).strftime("%b-%Y")
    spend = f"{r['spend']:.2f}" if random.random() < .8 else f"${r['spend']:,.2f}"
    mrows.append([month, messy_text(r["channel"], CH_ALIASES[r["channel"]], p_alias=.08), spend])
mrows += [list(r) for r in random.sample(mrows, 3)]
with open(RAW / "marketing_spend.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["month", "channel", "spend"])
    w.writerows(mrows)

# Operating expenses
xrows = []
for r in opex:
    amt = f"{r['amount']:.2f}" if random.random() < .85 else f"${r['amount']:,.2f}"
    xrows.append([r["month"], messy_text(r["category"], p_case=.05, p_space=.04), r["subcategory"], amt])
xrows += [list(r) for r in random.sample(xrows, 4)]
with open(RAW / "operating_expenses.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["month", "category", "subcategory", "amount"])
    w.writerows(xrows)

print(f"customers={len(customers)} products={len(PRODUCTS)} orders={len(orders)} "
      f"items={sum(len(o['lines']) for o in orders)}")
for y in (2024, 2025, 2026):
    rev = sum(month_stats[k]["rev"] for k in MONTHS if k[0] == y)
    print(y, f"net revenue ~ ${rev:,.0f}")
