from pathlib import Path
import pandas as pd
from leaklens_core import prepare_data,load_model,score_data
BASE=Path(__file__).resolve().parent
MODEL=BASE/'models'/'leak_model.pkl'
def predict_from_csv(csv_file):
    if not MODEL.exists(): raise FileNotFoundError('Train first: python train_model.py')
    try: raw=pd.read_csv(csv_file)
    except Exception as exc: raise ValueError(f'Unable to read CSV: {exc}') from exc
    df,quality=prepare_data(raw); model,features=load_model(MODEL)
    return score_data(df,model,features),quality
