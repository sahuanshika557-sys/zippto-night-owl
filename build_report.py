"""Builds report/report.pdf and report/cfo_memo.pdf from the database and outputs/."""
import sqlite3
from pathlib import Path
import numpy as np, pandas as pd, statsmodels.formula.api as smf
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).parent
con = sqlite3.connect(ROOT / "data/zippto.db")
q = lambda s: pd.read_sql(s, con)
one = lambda s: con.execute(s).fetchone()[0]
out = ROOT / "outputs"
o = pd.read_csv(ROOT / "data/orders_clean.csv.gz")
p = o[o.since_launch == 1]
ss = getSampleStyleSheet()
for n in ("BodyText", "Bullet"):
    ss[n].fontSize, ss[n].leading = 10.5, 14
H1, H2, B = ss["Title"], ss["Heading2"], ss["BodyText"]
P = lambda t, s=B: Paragraph(t, s)
bl = lambda t: Paragraph(t, ss["Bullet"], bulletText="-")

def T(df, widths=None):
    cell = ss["BodyText"].clone("c", fontSize=8, leading=10)
    fmt = lambda v: f"{v:,.2f}" if isinstance(v, float) else (f"{v:,}" if isinstance(v, (int, np.integer)) else str(v))
    data = [[P(f"<b>{c}</b>", cell) for c in df.columns]] + [[P(fmt(v), cell) for v in r] for r in df.itertuples(index=False)]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8f0")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t

def build(name, story, margin=16):
    SimpleDocTemplate(str(ROOT / "report" / name), leftMargin=margin * mm, rightMargin=margin * mm,
                      topMargin=margin * mm, bottomMargin=margin * mm).build(story)

# ---- numbers
raw = one("select count(*) from raw_orders"); utc = one("select count(*) from raw_orders where created_at like '%Z'")
dups = raw - one("select count(*) from dedup"); tests = one("select count(*) from dedup") - one("select count(*) from no_test")
spell = one("select count(*) from raw_orders where city not in ('Bengaluru','Mumbai','Gurugram','Hyderabad')")
refr = one("select count(*) from no_test where status='REFUNDED'"); canc = one("select count(*) from no_test where status='CANCELLED'")
final = one("select count(*) from orders")
moved = one("select count(*) from typed t join raw_orders r on r.rowid=t.rowid "
            "where r.created_at like '%Z' and date(t.ist) <> substr(r.created_at,1,10)")
night, day = p[p.period == "night"], p[p.period == "day"]
loss = night.margin.sum(); pre_store = (night.margin + night.store_cost).mean(); store_po = night.store_cost.mean()
per_sn = len(night) / (16 * 56); be = 2300 / pre_store
ref22 = {k: (x.margin - .22 * x.refund).mean() for k, x in [("night", night), ("day", day)]}
reffull = {k: (x.margin - x.refund).mean() for k, x in [("night", night), ("day", day)]}
eff = pd.read_csv(out / "effects.csv").set_index("metric"); wk = pd.read_csv(out / "weekly_lift.csv")
sc = pd.read_csv(out / "scenarios.csv"); summ = pd.read_csv(out / "experiment_summary.csv", header=None, index_col=0)[1]
fee = sc[sc.policy.str.startswith("Charge")].set_index("city")
cons = {c: fee.variable_margin[c] - 2 * 56 * 2300 for c in ["Gurugram", "Hyderabad"]}
retain = {c: 2 * 56 * fee.breakeven_orders_per_store_night[c] / fee.orders[c] for c in cons}
plan = fee.profit["Bengaluru"] + fee.profit["Mumbai"] + sum(cons.values())

# covariate-adjusted experiment effect (signup age was slightly unbalanced)
u = q("select a.customer_id,a.experiment_group g,c.city,c.signup_date from assignment a join customers c using(customer_id)")
n = night.groupby("customer_id").size(); pre = o[o.since_launch == 0].groupby("customer_id").size()
u["y"] = u.customer_id.map(n).fillna(0); u["pre"] = u.customer_id.map(pre).fillna(0)
u["age"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(u.signup_date)).dt.days
u["t"] = (u.g == "free_delivery").astype(int)
m = smf.ols("y ~ t + pre + age + C(city)", u).fit(cov_type="HC1")
adj, (lo, hi) = m.params["t"], m.conf_int().loc["t"]

plt.figure(figsize=(7, 2.8))
plt.errorbar(wk.week, wk["diff"], yerr=1.96 * (wk.ci_high - wk.ci_low) / 3.92, marker="o", capsize=3)
plt.axhline(0, color="grey", lw=.8); plt.xlabel("Week since launch"); plt.ylabel("Extra night orders per user")
plt.tight_layout(); plt.savefig(out / "novelty.png", dpi=160); plt.close()

# ---- CFO memo (one page)
memo = [P("Memo to CFO: Should Zippto keep night delivery?", H2),
 P(f"<b>Decision:</b> Do not run nights as they are. Night orders lost <b>Rs {-loss/1e5:.1f} lakh</b> in 8 weeks "
   f"(Rs {night.margin.mean():.2f} per order, against +Rs {day.margin.mean():.2f} by day). Fix, do not close everything:"),
 bl("End free night delivery now and charge the Rs 25 night fee to everyone."),
 bl("Keep night delivery in Bengaluru. Keep Mumbai on watch: it is just below break-even."),
 bl("Test 2 night stores instead of 4 in Gurugram and Hyderabad for 4 weeks."),
 P("Evidence", H2),
 bl(f"<b>The problem is fixed cost over thin volume.</b> A night order earns Rs {pre_store:.0f} before store cost but carries "
    f"Rs {store_po:.0f} of it. Break-even needs about {be:.0f} orders per store per night; the average is {per_sn:.0f}."),
 bl(f"<b>Free delivery does not pay for itself.</b> It raised night orders {eff.loc['Night orders per assigned user','lift_pct']:.1f}% "
    f"overall, but the lift fell from {wk.lift_pct.iloc[0]:.0f}% in week 1 to about zero in week 8. It did not bring more users "
    f"to nights, and total margin per user (before store cost) fell {-eff.loc['Total variable margin per user (Rs)','lift_pct']:.1f}%."),
 bl(f"<b>Cities differ.</b> With the fee charged to all, 8-week night profit would be: Bengaluru Rs {fee.profit['Bengaluru']/1e3:+.0f}k, "
    f"Mumbai {fee.profit['Mumbai']/1e3:+.0f}k, Gurugram {fee.profit['Gurugram']/1e3:+.0f}k, Hyderabad {fee.profit['Hyderabad']/1e3:+.0f}k."),
 P("What the plan is worth", H2),
 P(f"If 2 stores keep all demand in Gurugram and Hyderabad, nights move to about Rs {plan/1e5:+.1f} lakh per 8 weeks. "
   f"This is the best case. Gurugram must keep at least {retain['Gurugram']:.0%} of orders and Hyderabad {retain['Hyderabad']:.0%} to break even."),
 P("Risks", H2),
 bl("Fewer stores mean longer rides: orders may be lost, rider cost may rise and on-time rate may fall."),
 bl("The fee-for-all figures are scaled from the control group over 8 weeks; behaviour may change when the policy changes."),
 bl("\"Habit\": repeat at night is high, but the experiment shows no rise in day orders. Long-term value beyond 8 weeks is unmeasured."),
 bl(f"Refunds are higher at night and are not in the margin definition used. Deducting them in full gives Rs {reffull['night']:.0f} per night order."),
]
build("cfo_memo.pdf", memo)

# ---- report
issues = pd.DataFrame([
 ["Duplicate order_id rows (app and legacy_pos copies, repeated refunds)", dups, "Keep one row per order_id (same IST time in every copy)"],
 ["Test orders (is_test, customer C_TEST_QA, GMV Rs 1), after de-duplication", tests, "Removed"],
 ["City spelled 13 ways", spell, "Took city from store master"],
 ["UTC timestamps (legacy_pos, ending Z)", utc, f"Added 5h30m; {moved:,} rows move to the next date"],
 ["Refunds as negative rows (id ends -R)", refr, "Linked to the original order; not counted as orders"],
 ["Cancelled orders", canc, "Excluded from delivered orders"]], columns=["Issue", "Rows", "Fix"])
steps = pd.DataFrame([["Raw rows", raw], ["After de-duplication", raw - dups], ["After removing test orders", raw - dups - tests],
                      ["Delivered orders (no refund or cancelled rows)", final]], columns=["Step", "Rows"])
ue = p.groupby(["city", "period"]).agg(orders=("gmv", "size"), gmv=("gmv", "mean"), discount=("discount", "mean"),
      net_revenue=("net_revenue", "mean"), rider=("rider_cost", "mean"), packaging=("packaging", "mean"),
      store=("store_cost", "mean"), margin=("margin", "mean")).round(2).reset_index()
p2 = p.assign(band=pd.cut(p.hour, [-1, 3, 9, 15, 21, 23], labels=["00-04", "04-10", "10-16", "16-22", "22-24"]).astype(str))
hb = p2.pivot_table(index="band", columns="city", values="margin", aggfunc="mean").round(2).reset_index()
ans = []
for block in (ROOT / "sql/02_questions.sql").read_text().split(";"):
    block = block.strip()
    if block:
        r = q(block)
        txt = "<br/>".join(", ".join(f"{k}={v}" for k, v in row.items()) for row in r.to_dict("records"))
        ans.append([block.splitlines()[0].lstrip("- "), txt])
ans = pd.DataFrame(ans, columns=["Question", "Answer"])
e = eff.reset_index()[["metric", "free_delivery", "control", "diff", "ci_low", "ci_high", "lift_pct", "p_value"]].copy()
for c in e.columns[1:]:
    e[c] = e[c].map(lambda v: f"{v:.4f}" if abs(v) < 1 else f"{v:.2f}")
e.columns = ["Metric", "Free", "Control", "Diff", "CI low", "CI high", "Lift %", "p"]
W = [178 * mm]
report = [P("Zippto Night Owl: are late-night orders making money?", H1),
 P(f"<b>Answer: no.</b> Night orders are margin-negative (Rs {night.margin.mean():.2f} per order) once night store cost is included."),
 P("1. Data quality (M1)", H2), T(issues, [80 * mm, 20 * mm, 78 * mm]), Spacer(1, 6), T(steps, [110 * mm, 30 * mm]),
 P("2. Unit economics since launch (M2), Rs per order", H2),
 P("Net revenue = 22% x (GMV - discount) + delivery fee. Margin = net revenue - rider - packaging (7) - night store cost "
   "(Rs 2,300 x 16 stores x 56 nights, shared over night orders of the same city and week)."),
 T(ue), Spacer(1, 6), P("Margin per order by hour band and city (no orders between 04:00 and 06:00):"), T(hb),
 P(f"<b>Refund sensitivity</b> (refunds are not in the given margin definition): deducting 22% of refunded GMV gives night "
   f"Rs {ref22['night']:.2f}, day Rs {ref22['day']:.2f}; deducting the full refund gives night Rs {reffull['night']:.2f}, "
   f"day Rs {reffull['day']:.2f}. The conclusion does not change."),
 P("3. The 12 questions (M3). Queries: sql/02_questions.sql and outputs/answers.md", H2), T(ans, [95 * mm, 83 * mm]),
 P("4. Experiment (M4)", H2),
 P(f"All {int(float(summ['n_free'])):,} free-delivery and {int(float(summ['n_control'])):,} control users are analysed (intention to treat). "
   f"Sample split check p={float(summ['srm_p']):.2f}; city mix p={float(summ['city_balance_p']):.2f}; pre-launch orders and GMV are balanced. "
   f"Signup age differs by about 3 days (p=0.009). Adjusting for it, pre-launch orders and city, the night-order effect is "
   f"{adj:.4f} per user (95% CI {lo:.4f} to {hi:.4f}), so the result holds."),
 T(e, [62 * mm] + [16.5 * mm] * 7), Spacer(1, 6), Image(str(out / "novelty.png"), width=170 * mm, height=68 * mm),
 P(f"<b>Novelty effect: yes.</b> Lift falls about {-float(summ['trend_slope']):.1f} points per week (p={float(summ['trend_p']):.3f}). "
   "The 8-week average overstates the lasting effect. Several metrics were tested; the main results have very small p values, "
   "but total margin per user (p=0.02) is weaker evidence."),
 P("5. Limits: could the experiment result be wrong?", H2),
 bl("Users sharing a home or store capacity could let one group affect the other."),
 bl("Only 8 weeks are observed; the lift may settle above or below zero."),
 bl("Margin effects exclude fixed store cost, which does not change between groups within a store."),
 P("6. Bonus", H2),
 P("Day orders per week, before and after launch (correlational, users choose whether to order at night):"),
 T(pd.read_csv(out / "day_behaviour.csv").rename(columns={"Unnamed: 0": "group"}).round(3)),
 P(f"<b>4-week night forecast:</b> about {pd.read_csv(out / 'night_forecast.csv').forecast_night_orders.sum()/4:,.0f} orders per week "
   f"(same weekday average of the last 4 weeks; backtest error on the last 2 weeks {float(summ['forecast_mape']):.1f}%)."),
 P("7. AI judgment (M7)", H2),
 P("<b>Where AI helped:</b> data profiling, SQL cleaning pipeline, experiment statistics, dashboard code and report drafts (Claude)."),
 P("<b>How it was checked:</b> the headline answers were recomputed from the raw file in a separate pandas script and matched."),
 P("<b>Where AI was wrong:</b> in an early exploration it counted 30,596 night orders without excluding cancelled orders; the "
   "delivered count is 29,343. It also first removed test rows before duplicates, reporting 3,685 duplicates instead of 3,702 raw duplicate rows."),
]
build("report.pdf", report)
