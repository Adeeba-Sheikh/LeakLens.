from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
DATE_NAMES=['date','reading_date','day','timestamp']
USAGE_NAMES=['daily_consumption_liters','daily_consumption','consumption_liters','water_consumption','water_usage','consumption','usage_liters']
CUM_NAMES=['cumulative_reading_liters','cumulative_reading','meter_reading','total_meter_reading','cumulative_consumption']
OCC_NAMES=['occupancy','residents','resident_count','people','number_of_residents']
FEATURES=['daily_consumption_liters','occupancy','is_weekend','previous_day_usage','rolling_usage_average']

def find_col(cols,names):
    lookup={str(c).strip().lower().replace(' ','_'):c for c in cols}
    return next((lookup[n] for n in names if n in lookup),None)

def prepare_data(raw):
    if raw is None or raw.empty: raise ValueError('The CSV is empty.')
    df=raw.copy(); df.columns=[str(c).strip() for c in df.columns]
    dc,uc,cc,oc=(find_col(df.columns,x) for x in [DATE_NAMES,USAGE_NAMES,CUM_NAMES,OCC_NAMES])
    if dc is None: raise ValueError('A date column is required, e.g. date.')
    if uc is None and cc is None: raise ValueError('Provide daily_consumption_liters or cumulative meter_reading.')
    df['date']=pd.to_datetime(df[dc],errors='coerce').dt.normalize()
    invalid_dates=int(df.date.isna().sum()); df=df.dropna(subset=['date']).sort_values('date',kind='stable')
    duplicates=int(df.duplicated('date',keep='last').sum()); df=df.drop_duplicates('date',keep='last').copy()
    if uc is not None:
        df['daily_consumption_liters']=pd.to_numeric(df[uc],errors='coerce'); source='Daily consumption column'
    else:
        cumulative=pd.to_numeric(df[cc],errors='coerce')
        # Negative/zero meter differences are invalid and excluded; never silently converted.
        df['daily_consumption_liters']=cumulative.diff(); source='Calculated from cumulative meter readings'
    missing=int(df.daily_consumption_liters.isna().sum())
    invalid=int((df.daily_consumption_liters<=0).fillna(False).sum())
    df=df.dropna(subset=['daily_consumption_liters']); df=df[df.daily_consumption_liters>0].copy()
    occ_found=oc is not None
    if occ_found:
        df['occupancy']=pd.to_numeric(df[oc],errors='coerce').clip(lower=0)
        med=df.occupancy.median(); df['occupancy']=df.occupancy.fillna(med if pd.notna(med) else 0)
    else: df['occupancy']=0.0
    if df.empty: raise ValueError('No valid positive daily consumption values remain after validation.')
    df=df.sort_values('date').set_index('date')
    calendar=pd.date_range(df.index.min(),df.index.max(),freq='D')
    d=df.reindex(calendar); d.index.name='date'
    d['is_weekend']=(d.index.dayofweek>=5).astype(int)
    d['day_type']=np.where(d.is_weekend.eq(1),'Weekend','Weekday')
    d['occupancy']=d.occupancy.ffill().fillna(0)
    d['previous_day_usage']=d.daily_consumption_liters.shift(1)
    d['rolling_usage_average']=d.daily_consumption_liters.shift(1).rolling(7,min_periods=2).mean()
    past=d.daily_consumption_liters.shift(1).expanding(min_periods=1).mean()
    d['previous_day_usage']=d.previous_day_usage.fillna(past)
    d['rolling_usage_average']=d.rolling_usage_average.fillna(past)
    out=d.dropna(subset=['daily_consumption_liters']).reset_index()
    out['previous_day_usage']=out.previous_day_usage.fillna(out.daily_consumption_liters)
    out['rolling_usage_average']=out.rolling_usage_average.fillna(out.daily_consumption_liters)
    quality={'rows_received':int(len(raw)),'rows_analysed':int(len(out)),'invalid_dates':invalid_dates,
             'duplicate_dates':duplicates,'missing_or_unusable_usage_values':missing,
             'zero_or_negative_usage':invalid,'missing_calendar_days':int(calendar.size-len(out)),
             'occupancy_column_found':bool(occ_found),'usage_source':source,
             'data_type':'Synthetic/demo' if 'is_simulated_event' in raw.columns else 'Uploaded/provided'}
    return out,quality

def add_expected(df,min_history=3):
    out=df.sort_values('date').copy(); history=[]; expected=[]
    for _,r in out.iterrows():
        comparable=[h for h in history if h['weekend']==int(r.is_weekend)][-28:]
        if len(comparable)>=min_history: baseline=float(np.median([h['usage'] for h in comparable]))
        elif history: baseline=float(np.median([h['usage'] for h in history[-14:]]))
        else: baseline=float(r.daily_consumption_liters)
        occupied=[h for h in comparable if h['occupancy']>0]
        if len(occupied)>=min_history and float(r.occupancy)>0:
            per_person=float(np.median([h['usage']/h['occupancy'] for h in occupied]))
            baseline=.7*baseline+.3*per_person*float(r.occupancy)
        expected.append(max(1,baseline))
        history.append({'usage':float(r.daily_consumption_liters),'weekend':int(r.is_weekend),'occupancy':float(r.occupancy)})
    out['expected_consumption_liters']=expected
    out['usage_deviation_pct']=(out.daily_consumption_liters-out.expected_consumption_liters)/out.expected_consumption_liters.clip(lower=1)*100
    return out

def train_detector(df,contamination=.04):
    if len(df)<8: raise ValueError('At least 8 valid daily records are required.')
    X=df[FEATURES].replace([np.inf,-np.inf],np.nan).fillna(0)
    model=IsolationForest(n_estimators=200,contamination=contamination,random_state=42).fit(X)
    return model,FEATURES

def score_data(df,model,features=FEATURES):
    out=add_expected(df); X=out[features].replace([np.inf,-np.inf],np.nan).fillna(0)
    out['anomaly_prediction']=model.predict(X); out['anomaly_score']=model.decision_function(X)
    statuses=[]; reasons=[]; actions=[]
    for _,r in out.iterrows():
        dev=float(r.usage_deviation_pct); model_flag=int(r.anomaly_prediction)==-1
        if dev>=35 and model_flag:
            s='Unusual Consumption – Inspection Recommended'; why=f'{dev:.1f}% above historical comparable-day estimate; model also marked the pattern unusual.'
            action='Verify the meter and occupancy, review recent activity, and arrange a physical inspection.'
        elif dev>=60:
            s='Unusual Consumption – Inspection Recommended'; why=f'{dev:.1f}% above historical comparable-day estimate; manual review is recommended.'
            action='Verify the reading and recent activity; ask maintenance to inspect if unexplained.'
        elif int(r.is_weekend)==1 and dev>0:
            s='Higher but Expected Weekend Usage'; why='Above baseline, but not sufficiently unusual to trigger an inspection alert.'
            action='Compare with other weekends and continue monitoring.'
        else:
            s='Normal Usage'; why='No strong unusual-usage signal was identified from available history.'
            action='Continue routine monitoring.'
        statuses.append(s); reasons.append(why); actions.append(action)
    out['alert_status']=statuses; out['alert_reason']=reasons; out['suggested_action']=actions
    return out

def save_model(model,features,path,metadata=None):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    joblib.dump({'model':model,'features':list(features),'metadata':metadata or {'model_name':'IsolationForest','schema_version':2}},p)

def load_model(path):
    bundle=joblib.load(path); return bundle['model'],bundle['features']
