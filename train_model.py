from pathlib import Path
import pandas as pd
from generate_data import generate_data
from leaklens_core import prepare_data,train_detector,save_model,score_data
BASE=Path(__file__).resolve().parent; DATA=BASE/'data'/'water_usage_demo.csv'; MODEL=BASE/'models'/'leak_model.pkl'
def main():
    DATA.parent.mkdir(parents=True,exist_ok=True)
    if not DATA.exists(): generate_data().to_csv(DATA,index=False)
    raw=pd.read_csv(DATA); df,quality=prepare_data(raw)
    if len(df)<20: raise ValueError('At least 20 valid rows recommended for training and chronological holdout.')
    split=max(8,int(len(df)*.8)); train=df.iloc[:split]; test=df.iloc[split:]
    model,features=train_detector(train); scored=score_data(test,model,features)
    save_model(model,features,MODEL,{'model_name':'IsolationForest','training_rows':len(train),'evaluation_rows':len(test),'schema_version':2})
    print(f'Model saved: {MODEL}\nTraining rows: {len(train)} | Holdout rows: {len(test)}')
    print('Data quality:',quality)
    print('Holdout inspection-support flags:',int((scored.alert_status=='Unusual Consumption – Inspection Recommended').sum()))
    try:
        import mlflow
        mlflow.set_experiment('LeakLens')
        with mlflow.start_run():
            mlflow.log_param('model','IsolationForest'); mlflow.log_param('features',','.join(features))
            mlflow.log_param('split','chronological_80_20'); mlflow.log_metric('training_rows',len(train))
            mlflow.log_metric('evaluation_rows',len(test)); mlflow.log_metric('excluded_rows',len(raw)-len(df))
            mlflow.log_artifact(str(MODEL)); mlflow.log_artifact(str(DATA))
        print('MLflow run logged. View with: mlflow ui')
    except Exception as exc: print('MLflow logging skipped:',exc)
if __name__=='__main__': main()
