"""Experiment readout, scenarios and bonus analyses. Run after run_pipeline.py."""
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats

ROOT = Path(__file__).parent
src = ROOT / "data"
o = pd.read_csv(src / "orders_clean.csv.gz", parse_dates=["day"])
import sqlite3
con = sqlite3.connect(src / "zippto.db")
users = pd.read_sql("SELECT a.customer_id, a.experiment_group g, c.city, c.signup_date FROM assignment a JOIN customers c USING(customer_id)", con).set_index("customer_id")
LAUNCH = pd.Timestamp("2026-09-28")
post, pre = o[o.since_launch == 1], o[o.since_launch == 0]
night, day = post[post.period == "night"], post[post.period == "day"]

def per_user(s):
    return s.reindex(users.index).fillna(0)

u = users.copy()
u["converted"] = per_user(night.groupby("customer_id").size()).gt(0).astype(float)
u["night_orders"] = per_user(night.groupby("customer_id").size())
u["day_orders"] = per_user(day.groupby("customer_id").size())
u["all_orders"] = u.night_orders + u.day_orders
# variable margin = before fixed night store cost
post = post.assign(var_margin=post.margin + post.store_cost - 0)
u["night_var_margin"] = per_user(post[post.period == "night"].groupby("customer_id").var_margin.sum())
u["all_var_margin"] = per_user(post.groupby("customer_id").var_margin.sum())
u["pre_orders"] = per_user(pre.groupby("customer_id").size())
u["pre_gmv"] = per_user(pre.groupby("customer_id").gmv.sum())
u["signup_age_days"] = (LAUNCH - pd.to_datetime(u.signup_date)).dt.days
T, C = u[u.g == "free_delivery"], u[u.g == "control"]

def compare(name, a, b):
    d = a.mean() - b.mean()
    se = np.sqrt(a.var() / len(a) + b.var() / len(b))
    return dict(metric=name, free_delivery=a.mean(), control=b.mean(), diff=d, ci_low=d - 1.96 * se,
                ci_high=d + 1.96 * se, lift_pct=100 * d / b.mean(), p_value=2 * stats.norm.sf(abs(d / se)))

# 1. Randomisation
n_t, n_c = len(T), len(C)
balance = pd.DataFrame([compare(k, T[k], C[k]) for k in ["pre_orders", "pre_gmv", "signup_age_days"]])
srm_p = stats.chisquare([n_t, n_c]).pvalue
city_tab = pd.crosstab(u.city, u.g)
city_p = stats.chi2_contingency(city_tab)[1]

# 2. Effects (ITT: all assigned users)
effects = [compare(n, T[c], C[c]) for n, c in [
    ("Night conversion (share with >=1 night order)", "converted"),
    ("Night orders per assigned user", "night_orders"),
    ("Day orders per assigned user", "day_orders"),
    ("All orders per assigned user", "all_orders"),
    ("Night variable margin per user (Rs)", "night_var_margin"),
    ("Total variable margin per user (Rs)", "all_var_margin")]]

def per_order(name, col):
    """Per-order mean with user-clustered (delta method) standard error."""
    res = {}
    for g in ["free_delivery", "control"]:
        x = post[(post.period == "night") & (post.experiment_group == g)].groupby("customer_id")[col].agg(["sum", "size"])
        r = x["sum"].sum() / x["size"].sum()
        z = x["sum"] - r * x["size"]
        res[g] = (r, z.var() / (len(x) * x["size"].mean() ** 2))
    (a, va), (b, vb) = res["free_delivery"], res["control"]
    d, se = a - b, np.sqrt(va + vb)
    return dict(metric=name, free_delivery=a, control=b, diff=d, ci_low=d - 1.96 * se, ci_high=d + 1.96 * se,
                lift_pct=100 * d / abs(b), p_value=2 * stats.norm.sf(abs(d / se)))

effects += [per_order("Night AOV (Rs)", "gmv"), per_order("Night variable margin per order (Rs)", "var_margin")]
effects = pd.DataFrame(effects)

# 3. Novelty: weekly lift
night = post[post.period == "night"].assign(week=lambda d: (d.day - LAUNCH).dt.days // 7 + 1)
weekly = []
for w, x in night.groupby("week"):
    n = per_user(x.groupby("customer_id").size())
    r = compare(f"week {w}", n[users.g == "free_delivery"], n[users.g == "control"])
    r["week"] = w
    weekly.append(r)
weekly = pd.DataFrame(weekly)
trend = stats.linregress(weekly.week, weekly.lift_pct)
# user-level slope test of (week number) x (group)
uw = night.groupby(["customer_id", "week"]).size().unstack(fill_value=0).reindex(users.index).fillna(0)
wk = uw.columns.values.astype(float) - uw.columns.values.mean()
slopes = pd.Series(uw.values @ wk / (wk ** 2).sum(), index=users.index)
slope_test = compare("change in night orders/user per week", slopes[users.g == "free_delivery"], slopes[users.g == "control"])

# 4. Scenarios for 8 weeks: if ALL users got one policy
store = {c: 2300.0 * 4 * 56 for c in sorted(o.city.unique())}
sc = []
for g, label in [("control", "Charge Rs 25 night fee to all"), ("free_delivery", "Free night delivery to all")]:
    x = post[(post.period == "night") & (post.experiment_group == g)]
    scale = len(users) / (users.g == g).sum()
    for city in store:
        y = x[x.city == city]
        orders, vm = len(y) * scale, y.var_margin.sum() * scale
        sc.append(dict(policy=label, city=city, orders=orders, variable_margin=vm, store_cost=store[city],
                       profit=vm - store[city], breakeven_orders_per_store_night=2300 / (vm / orders),
                       actual_orders_per_store_night=orders / 224))
sc = pd.DataFrame(sc)

# 5. Bonus: day behaviour of night adopters (difference-in-differences, correlational)
adopt = u.night_orders > 0
pre_day = per_user(pre.groupby("customer_id").size()) / 8
post_day = u.day_orders / 8
did = pd.DataFrame({"night adopters": [pre_day[adopt].mean(), post_day[adopt].mean()],
                    "non adopters": [pre_day[~adopt].mean(), post_day[~adopt].mean()]},
                   index=["day orders/user/week before", "day orders/user/week after"]).T

# 6. Bonus: 4-week night demand forecast (weekday mean of the last 4 weeks), backtested on the last 2 weeks
daily = night.groupby("day").size().asfreq("D", fill_value=0)
def fc(history, horizon):
    last = history[-28:]
    m = last.groupby(last.index.dayofweek).mean()
    idx = pd.date_range(history.index[-1] + pd.Timedelta(days=1), periods=horizon)
    return pd.Series(m.reindex(idx.dayofweek).values, index=idx)
bt = fc(daily[:-14], 14)
mape = float((abs(bt - daily[-14:]) / daily[-14:]).mean() * 100)
forecast = fc(daily, 28).round(0).rename("forecast_night_orders")

out = ROOT / "outputs"
for name, df in dict(balance=balance, effects=effects, weekly_lift=weekly, scenarios=sc, day_behaviour=did).items():
    df.round(4).to_csv(out / f"{name}.csv", index=(name == "day_behaviour"))
forecast.to_csv(out / "night_forecast.csv", index_label="date")
daily.rename("night_orders").to_csv(out / "night_daily.csv", index_label="date")
summary = dict(n_free=n_t, n_control=n_c, srm_p=srm_p, city_balance_p=city_p, trend_slope=trend.slope,
               trend_p=trend.pvalue, user_slope_diff=slope_test["diff"], user_slope_p=slope_test["p_value"], forecast_mape=mape)
pd.Series(summary).to_csv(out / "experiment_summary.csv", header=False)
if __name__ == "__main__":
    pd.set_option("display.width", 250)
    for x in (balance, effects, weekly, sc, did): print(x.round(4).to_string(), "\n")
    print(summary); print(forecast.resample("W").sum(), daily.resample("W").sum())
