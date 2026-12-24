import pandas as pd
import streamlit as st
import os

_read = pd.read_csv
pd.read_csv = lambda p, **k: _read(p if os.path.exists(p) else os.path.basename(p), **k)

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
LAUNCH = pd.Timestamp("2026-09-28")


@st.cache_data
def load():
    d = pd.read_csv("data/orders_clean.csv.gz", parse_dates=["day"])
    d["week"] = (d.day - pd.to_timedelta(d.day.dt.dayofweek, unit="D")).dt.strftime("%Y-%m-%d")
    d["hour_band"] = pd.cut(d.hour, [-1, 3, 9, 15, 21, 23],
                            labels=["00-04 night", "04-10", "10-16", "16-22", "22-24"]).astype(str)
    d["experiment_group"] = d.experiment_group.fillna("unassigned")
    return d


def kpis(x):
    night = x[(x.period == "night") & (x.since_launch == 1)].groupby("customer_id").size()
    return {
        "Orders": f"{len(x):,}",
        "GMV (Rs)": f"{x.gmv.sum():,.0f}",
        "AOV (Rs)": f"{x.gmv.mean():,.1f}",
        "Margin / order (Rs)": f"{x.margin.mean():,.2f}",
        "Night repeat rate": f"{(night >= 2).mean():.1%}" if len(night) else "n/a",
        "On-time": f"{x.on_time.mean():.1%}",
    }


def table(x, by):
    g = x.groupby(by)
    return pd.DataFrame({"orders": g.size(), "gmv": g.gmv.sum(), "aov": g.gmv.mean(),
                         "margin_per_order": g.margin.mean(), "total_margin": g.margin.sum(),
                         "on_time_pct": g.on_time.mean() * 100}).round(2)


d = load()
st.title("Zippto Night Owl: are late-night orders making money?")

st.sidebar.header("Filters")
since = st.sidebar.checkbox("Only since night launch (28 Sep)", True)
base = d[d.since_launch == 1] if since else d
selected = {}
for col, label in [("city", "City"), ("hour_band", "Hour band"), ("week", "Week starting"),
                   ("experiment_group", "Experiment group")]:
    selected[col] = st.sidebar.multiselect(label, sorted(base[col].unique()))
f = base
for col, values in selected.items():
    if values:
        f = f[f[col].isin(values)]
if f.empty:
    st.warning("No orders match these filters.")
    st.stop()

overview, drill, experiment, forecast = st.tabs(["Overview", "Drill-down", "Experiment", "Night forecast"])

with overview:
    for column, (name, value) in zip(st.columns(6), kpis(f).items()):
        column.metric(name, value)
    st.subheader("Night vs day")
    st.dataframe(table(f, "period"))
    st.subheader("Margin per order by hour (Rs)")
    st.bar_chart(f.groupby("hour").margin.mean())
    left, right = st.columns(2)
    left.subheader("Weekly orders")
    left.bar_chart(f.groupby(["week", "period"]).size().unstack(), stack=False)
    right.subheader("Weekly margin per order (Rs)")
    right.bar_chart(f.groupby(["week", "period"]).margin.mean().unstack(), stack=False)
    st.subheader("City x day/night")
    st.dataframe(table(f, ["city", "period"]))
    st.caption("Margin = 22% x (GMV - discount) + delivery fee - rider - packaging - night store cost. "
               "Night store cost is shared over night orders of the same city and week. Refunds are not deducted.")

with drill:
    city = st.selectbox("1. City", sorted(f.city.unique()))
    x = f[f.city == city]
    st.dataframe(table(x, "store_id"))
    store = st.selectbox("2. Store", sorted(x.store_id.unique()))
    x = x[x.store_id == store]
    st.dataframe(table(x, "day"))
    day = st.selectbox("3. Day", sorted(x.day.dt.date.unique()))
    st.dataframe(x[x.day.dt.date == day][["order_id", "hour", "gmv", "discount", "delivery_fee",
                                          "refund", "on_time", "margin", "experiment_group"]])

with experiment:
    st.caption("Whole experiment (all assigned users). Sidebar filters do not apply to this tab.")
    st.dataframe(pd.read_csv("outputs/effects.csv"))
    st.subheader("Lift in night orders per user by week (%)")
    st.line_chart(pd.read_csv("outputs/weekly_lift.csv").set_index("week")[["lift_pct"]])
    st.subheader("8-week profit if everyone got one policy (Rs)")
    st.dataframe(pd.read_csv("outputs/scenarios.csv"))

with forecast:
    st.subheader("Night orders: actual and 4-week forecast")
    a = pd.read_csv("outputs/night_daily.csv", index_col="date", parse_dates=True)
    b = pd.read_csv("outputs/night_forecast.csv", index_col="date", parse_dates=True)
    st.line_chart(a.join(b, how="outer"))
    st.caption("Forecast = average of the same weekday over the last 4 weeks.")
