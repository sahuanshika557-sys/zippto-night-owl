"""Raw CSVs -> SQLite -> cleaned tables -> answers. Usage: python run_pipeline.py <folder with the dataset>"""
import json, sqlite3, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).parent
src = Path(sys.argv[1] if len(sys.argv) > 1 else "raw")
db = ROOT / "data" / "zippto.db"
db.unlink(missing_ok=True)
con = sqlite3.connect(db)
for table, name in {"raw_orders": "orders", "stores": "stores", "customers": "customers",
                    "assignment": "experiment_assignment", "rider_cost": "cost_rider_by_hour"}.items():
    text = table in ("raw_orders", "stores")
    df = pd.read_csv(src / f"{name}.csv", dtype=str if text else None, keep_default_na=not text)
    if table == "rider_cost":
        df = df.rename(columns={"rider_cost_per_order": "rider_cost"})
    df.to_sql(table, con, index=False)
con.executescript((ROOT / "sql/01_clean.sql").read_text())
con.commit()

blocks = [b.strip() for b in (ROOT / "sql/02_questions.sql").read_text().split(";") if b.strip()]
md = ["# Answer table\n"]
for q in blocks:
    res = pd.read_sql(q, con)
    title = q.splitlines()[0].lstrip("- ")
    md.append(f"## {title}\n\n```\n{res.to_string(index=False)}\n```\n\n```sql\n{q};\n```\n")
    print(title); print(res.to_string(index=False), "\n")
(ROOT / "outputs/answers.md").write_text("\n".join(md))

cols = ["order_id", "customer_id", "store_id", "city", "day", "hour", "period", "since_launch", "gmv", "discount",
        "delivery_fee", "refund", "on_time", "experiment_group", "net_revenue", "rider_cost", "packaging", "store_cost", "margin"]
pd.read_sql(f"SELECT {','.join(cols)} FROM orders_margin", con).round(3).to_csv(
    ROOT / "data/orders_clean.csv.gz", index=False)
