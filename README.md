# Zippto Night Owl

**Are late-night grocery orders making or losing money?**

**Live dashboard:** https://zipptoradhika.streamlit.app/

Zippto launched midnight to 4 AM delivery in 4 cities and waived the delivery fee for a random half of users. This project looks at 16 weeks of orders to decide whether nights are worth it.

## Quick links

| What | Link |
|---|---|
| Live dashboard | https://zipptoradhika.streamlit.app/ |
| Full report | [report.pdf](report.pdf) |
| CFO memo (1 page) | [cfo_memo.pdf](cfo_memo.pdf) |
| 12 answers with queries | [answers.md](answers.md) |

## The short answer

**Night orders are losing money.**

| Since launch (28 Sep 2026) | Night | Day |
|---|---|---|
| Margin per order | **Rs -21.52** | Rs 97.17 |
| Average order value | Rs 475.08 | Rs 575.30 |
| On-time delivery | 80.31% | 66.58% |
| Refund rate | 2.72% | 1.81% |

## What I found

1. **Too few orders to cover store costs.** A store needs about 47 night orders to break even, but gets about 33.
2. **Free delivery wore off.** The lift in night orders fell from 37% in week 1 to about zero in week 8.
3. **Cities are very different.** Bengaluru and Mumbai are close to break-even. Gurugram and Hyderabad lose much more.

## Recommendation

- Stop free night delivery.
- Keep nights in Bengaluru, and watch Mumbai.
- Test 2 night stores instead of 4 in Gurugram and Hyderabad.

## Data cleaning

| Problem | Rows |
|---|---|
| Duplicate orders | 3,702 |
| Test orders | 900 |
| UTC timestamps converted to IST | 102,224 |
| Refund rows linked to their orders | 10,005 |
| City names with wrong spellings | 102,359 |

Result: **316,981 delivered orders**.

## Files

| File | What it does |
|---|---|
| `01_clean.sql`, `02_questions.sql` | Cleaning steps and the 12 queries |
| `run_pipeline.py` | Cleans the data and answers the questions |
| `experiment.py` | Free delivery vs control analysis |
| `app.py` | Streamlit dashboard |
| `build_report.py` | Creates the PDF report and memo |

## How to run

1. Download the [dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) and extract it into a folder named `raw/`.
2. Create folders `sql`, `data`, `outputs` and `report`, and move the two `.sql` files into `sql`.
3. Run:

```bash
pip install -r requirements.txt matplotlib reportlab statsmodels
python run_pipeline.py raw
python experiment.py
python build_report.py
streamlit run app.py
```

**Tools:** Python, SQL (SQLite), pandas, SciPy, Streamlit. Built with help from AI (Claude), details in the report.
