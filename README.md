# Monthly Revenue Tracker

A local browser app: enter monthly revenue, see it as a live line chart.
Your data is stored in `revenue.csv` in this folder and never leaves your PC.

## First-time setup
```
pip install -r requirements.txt
```

## Start
Double-click `run.bat`, or run:
```
python -m streamlit run app.py
```
Your browser opens at http://localhost:8501. Close the black window to stop the app.

## Use
- **Add / update a month**: pick a month and year, enter revenue, then click Save. Saving a month that already exists overwrites it.
- **All months table**: edit any cell (including past months). Changes save automatically and the chart updates straight away. Use the `+` row to add a month, or select rows and press Delete to remove them.
- **Currency**: change `CURRENCY` at the top of `app.py`.
- `revenue.csv` opens in Excel. Keep the columns `month` (YYYY-MM) and `revenue`.
