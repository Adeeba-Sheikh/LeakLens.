# LeakLens — Hostel Water Consumption Monitoring

LeakLens is an AI/ML-based early-warning prototype. It analyses hostel water consumption, flags unusual patterns for review, and supports timely inspection and corrective action that may help reduce water wastage.

## Scope and limitations
- First version analyses total usage from one main meter for the whole hostel.
- It cannot identify a floor, room, bathroom, pipe, or exact source of unusual usage.
- An alert is not proof of leakage or confirmed water wastage.
- Inputs are manual readings or CSV uploads; live IoT integration is not included.
- Demo data and simulated high-usage events are synthetic, not verified real-world incidents.

## Windows setup (VS Code terminal / PowerShell)
```powershell
cd path\to\LeakLens_Updated
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python generate_data.py
python train_model.py
streamlit run app.py
```
If PowerShell blocks activation, use Command Prompt and run `.venv\Scripts\activate.bat`.

## Local demo accounts
- Warden: `warden` / `Warden@123`
- Maintenance: `maintenance` / `Maint@123`

These credentials are for local testing only. Change them before any real deployment. SQLite creates `data/leaklens.db` automatically.

## CSV format
Use either daily consumption:
```csv
date,daily_consumption_liters,occupancy
2026-01-01,4200,80
2026-01-02,4300,82
```
Or cumulative meter readings:
```csv
date,meter_reading,occupancy
2026-01-01,100000,80
2026-01-02,104300,82
```
The first cumulative reading is a baseline and does not provide a daily usage value. Each later daily value is the difference from the previous cumulative reading. Non-positive differences are excluded and reported in data quality information.

## Project files
- `app.py`: Streamlit interface and role-based pages
- `auth.py`, `database.py`: login, SQLite storage, user and inspection workflows
- `leaklens_core.py`: validation, historical features, expected-usage comparison, Isolation Forest
- `generate_data.py`: reproducible synthetic demo data
- `train_model.py`: chronological holdout training and optional MLflow tracking
- `predict.py`: reusable CSV prediction function
- `context.md`: project problem statement, boundaries and technical decisions

## MLOps notes
The Isolation Forest is unsupervised. The chronological holdout is used for a transparent workflow check; it does not establish real-world accuracy. Synthetic event flags are not treated as confirmed leak labels. MLflow tracking is optional at runtime; if unavailable, the model is still saved locally using Joblib.
