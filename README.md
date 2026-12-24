# Zippto Night Owl

Are late-night orders making or losing money? Night contribution margin is Rs -21.52 per order; day is Rs +97.17.

- Report: [report/report.pdf](report/report.pdf)
- CFO memo: [report/cfo_memo.pdf](report/cfo_memo.pdf)
- Answers with queries: [outputs/answers.md](outputs/answers.md)
- Live dashboard: ADD-STREAMLIT-LINK-HERE

## Reproduce
Download and unzip the dataset into `raw/`, then:

    pip install -r requirements.txt matplotlib reportlab statsmodels
    python run_pipeline.py raw
    python experiment.py
    python build_report.py
    streamlit run app.py
