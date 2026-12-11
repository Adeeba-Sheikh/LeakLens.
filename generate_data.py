from pathlib import Path
import numpy as np
import pandas as pd
BASE=Path(__file__).resolve().parent

def generate_data(days=240, seed=42):
    rng=np.random.default_rng(seed)
    dates=pd.date_range(end=pd.Timestamp.today().normalize(), periods=days, freq='D')
    rows=[]
    for date in dates:
        weekend=date.dayofweek>=5
        occupancy=int(rng.integers(65,101))
        normal=occupancy*(48 if weekend else 39)*(1+0.04*np.sin(2*np.pi*date.dayofyear/365))
        usage=max(500, normal+rng.normal(0,normal*.07))
        simulated=rng.random()<.035
        if simulated: usage*=rng.uniform(1.65,2.15)
        rows.append({'date':date,'daily_consumption_liters':round(float(usage),1),'occupancy':occupancy,
                     'is_simulated_event':bool(simulated),'simulated_event_type':'simulated_high_usage' if simulated else 'none',
                     'dataset_type':'synthetic_demo'})
    return pd.DataFrame(rows)

if __name__=='__main__':
    p=BASE/'data'/'water_usage_demo.csv'; p.parent.mkdir(exist_ok=True)
    generate_data().to_csv(p,index=False); print(f'Synthetic demo data saved: {p}')
