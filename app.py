from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from generate_data import generate_data
from leaklens_core import prepare_data,train_detector,score_data,save_model,load_model
from database import (init_db,create_user,list_users,set_user_active,add_reading,list_readings,
 readings_as_dataframe,upsert_alert,list_alerts,add_inspection,list_inspections)
from auth import show_login,show_user_sidebar
BASE=Path(__file__).resolve().parent; MODEL=BASE/'models'/'leak_model.pkl'; DEMO=BASE/'data'/'water_usage_demo.csv'
st.set_page_config(page_title='LeakLens | Water Intelligence',page_icon='💧',layout='wide')
init_db()
st.markdown('''<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');
html,body,[class*="css"]{font-family:'DM Sans',sans-serif}.stApp{background:#f4f8fc}
[data-testid="stSidebar"]{background:#102e49}[data-testid="stSidebar"] *{color:#eef7ff}
.hero{padding:23px 28px;border-radius:18px;color:white;background:linear-gradient(115deg,#123b63,#1685b7);margin-bottom:16px}
.hero h1{color:white;margin:0;font-size:2rem}.hero p{color:#d8efff;margin:6px 0 0}
.kpi{background:white;border:1px solid #e3edf5;border-radius:14px;padding:15px;min-height:100px}
.klabel{font-size:.8rem;color:#667d90;font-weight:600}.kvalue{font-size:1.45rem;font-weight:800;color:#153c5b;margin-top:6px}.knote{font-size:.72rem;color:#8395a5}
/* Heading visibility fix */
.stApp h1,
.stApp h2,
.stApp h3,
.stApp h4 {
    color: #153c5b !important;
}

/* Hero heading remains white */
.hero h1 {
    color: white !important;
}
</style>''',unsafe_allow_html=True)
if not show_login(): st.stop()
user=st.session_state['user']
def kpi(label,value,note): st.markdown(f'<div class="kpi"><div class="klabel">{label}</div><div class="kvalue">{value}</div><div class="knote">{note}</div></div>',unsafe_allow_html=True)
with st.sidebar:
    st.markdown('## 💧 LeakLens'); show_user_sidebar(); st.divider()
    pages=['Overview','Explore Data','Anomaly Alerts','MLOps & Monitoring','About']
    if user['role']=='warden': pages=['Daily Readings','User Management']+pages
    else: pages=['Maintenance Workbench']+pages
    page=st.radio('NAVIGATION',pages)
    upload=st.file_uploader('Upload hostel water CSV',type=['csv'])
    if upload is not None:
        try: st.session_state['active_upload']=pd.read_csv(upload)
        except Exception as e: st.error(f'Could not read CSV: {e}')
    if st.button('Generate synthetic demo dataset',use_container_width=True):
        demo=generate_data(); demo.to_csv(DEMO,index=False); st.session_state['demo_data']=demo; st.rerun()
    st.caption('Synthetic demo readings are illustrative, not real hostel measurements.')

if page=='Daily Readings':
    st.markdown('<div class="hero"><h1>🧾 Daily Water Meter Readings</h1><p>Record the cumulative reading from the single main meter</p></div>',unsafe_allow_html=True)
    st.info('Use the same unit each day. First entry is a baseline; later entries calculate daily consumption from the difference.')
    with st.form('reading_form',clear_on_submit=True):
        date=st.date_input('Reading date',value=pd.Timestamp.today().date(),max_value=pd.Timestamp.today().date())
        meter=st.number_input('Cumulative meter reading (litres)',min_value=0.0,step=100.0)
        occupancy=st.number_input('Residents present',min_value=1,value=1,step=1)
        submit=st.form_submit_button('Save reading',type='primary')
    if submit:
        try:
            result=add_reading(date.isoformat(),meter,occupancy,user['id'])
            st.success('Baseline saved. Next reading will calculate daily usage.' if result['is_baseline'] else f"Saved: {result['daily_consumption_liters']:,.0f} L daily use.")
        except ValueError as e: st.error(str(e))
    hist=pd.DataFrame(list_readings())
    if not hist.empty: st.dataframe(hist,use_container_width=True,hide_index=True)
    st.stop()

if page=='User Management':
    st.markdown('<div class="hero"><h1>👥 User Management</h1><p>Create and manage authorised staff accounts</p></div>',unsafe_allow_html=True)
    with st.form('new_user',clear_on_submit=True):
        name=st.text_input('Full name'); uname=st.text_input('Username'); role=st.selectbox('Role',['maintenance','warden'])
        pw=st.text_input('Password (8+ characters)',type='password'); confirm=st.text_input('Confirm password',type='password')
        submit=st.form_submit_button('Create account',type='primary')
    if submit:
        if pw!=confirm: st.error('Passwords do not match.')
        else:
            try: create_user(uname,name,role,pw); st.success('Account created.')
            except ValueError as e: st.error(str(e))
    users=list_users(); st.dataframe(pd.DataFrame(users),use_container_width=True,hide_index=True)
    manageable=[x for x in users if x['id']!=user['id']]
    if manageable:
        selected=st.selectbox('Select account',manageable,format_func=lambda x:f"{x['full_name']} — {x['role']}")
        if st.button('Deactivate' if selected['active'] else 'Reactivate'):
            set_user_active(selected['id'],not bool(selected['active'])); st.rerun()
    st.stop()

if page=='Maintenance Workbench':
    st.markdown('<div class="hero"><h1>🛠️ Maintenance Workbench</h1><p>Review unusual-usage alerts and record physical inspection outcomes</p></div>',unsafe_allow_html=True)
    alerts=list_alerts()
    if not alerts: st.info('No database inspection alerts yet. Warden-entered readings are screened after enough history is available.')
    else:
        st.dataframe(pd.DataFrame(alerts),use_container_width=True,hide_index=True)
        chosen=st.selectbox('Select alert',alerts,format_func=lambda x:f"{x['reading_date']} — {x['status']} — {x['workflow_status']}")
        with st.form('inspection'):
            findings=st.text_area('Inspection findings'); action=st.text_area('Action taken')
            outcome=st.selectbox('Outcome',['Resolved','No issue found','Inspection in progress'])
            submit=st.form_submit_button('Save inspection record',type='primary')
        if submit:
            try: add_inspection(chosen['id'],user['id'],findings,action,outcome); st.success('Inspection record saved.'); st.rerun()
            except ValueError as e: st.error(str(e))
    inspections=list_inspections()
    if inspections: st.subheader('Inspection history'); st.dataframe(pd.DataFrame(inspections),use_container_width=True,hide_index=True)
    st.stop()

# Select a single active source. Database readings are preferred when no CSV upload is active.
try:
    if st.session_state.get('active_upload') is not None: raw=st.session_state['active_upload']; source='Uploaded CSV'
    else:
        raw=readings_as_dataframe(); source='Warden-entered database readings'
        if raw.empty:
            raw=st.session_state.get('demo_data'); source='Synthetic demonstration data'
            if raw is None and DEMO.exists(): raw=pd.read_csv(DEMO)
    if raw is None: raise ValueError('Upload a CSV, enter readings, or generate synthetic demo data from the sidebar.')
    df,quality=prepare_data(raw)
    if len(df)<8: raise ValueError('At least 8 valid daily readings are required. Add more readings or use demo data.')
    if not MODEL.exists():
        model,features=train_detector(df); save_model(model,features,MODEL)
    else: model,features=load_model(MODEL)
    scored=score_data(df,model,features)
except Exception as e:
    st.markdown('<div class="hero"><h1>💧 LeakLens</h1><p>Water consumption analysis and early-warning support</p></div>',unsafe_allow_html=True)
    st.warning(str(e)); st.info('Add at least 8 valid daily readings, upload a CSV, or generate demo data.'); st.stop()

if source=='Warden-entered database readings':
    for _,r in scored.iterrows():
        if r.alert_status=='Unusual Consumption – Inspection Recommended':
            upsert_alert(r.date.date().isoformat(),r.alert_status,r.alert_reason,r.suggested_action)
alerts=scored[scored.alert_status=='Unusual Consumption – Inspection Recommended']
st.markdown('<div class="hero"><h1>💧 LeakLens</h1><p>Monitor water consumption, identify unusual patterns, and support timely inspection</p></div>',unsafe_allow_html=True)
st.caption(f'Data source: {source} | Scope: one main meter / whole-hostel totals')

if page=='Overview':
    latest=scored.iloc[-1]; cols=st.columns(5)
    metrics=[('Total consumption',f"{scored.daily_consumption_liters.sum():,.0f} L",'Across analysed records'),('Daily average',f"{scored.daily_consumption_liters.mean():,.0f} L",'Per reading'),('Latest usage',f"{latest.daily_consumption_liters:,.0f} L",latest.date.strftime('%d %b %Y')),('Peak usage',f"{scored.daily_consumption_liters.max():,.0f} L",'Highest daily reading'),('Inspection alerts',str(len(alerts)),'Inspection recommended')]
    for c,m in zip(cols,metrics):
        with c: kpi(*m)
    a,b=st.columns([1.5,1])
    with a: st.subheader('Daily consumption trend'); st.plotly_chart(px.area(scored,x='date',y='daily_consumption_liters',color_discrete_sequence=['#1685b7']),use_container_width=True)
    with b:
        st.subheader('Weekday vs weekend'); means=scored.groupby('day_type',as_index=False).daily_consumption_liters.mean()
        st.plotly_chart(px.bar(means,x='day_type',y='daily_consumption_liters',color='day_type',color_discrete_map={'Weekday':'#2d78a8','Weekend':'#59b7c8'}),use_container_width=True)
    st.subheader('Expected vs observed consumption'); fig=go.Figure()
    fig.add_scatter(x=scored.date,y=scored.daily_consumption_liters,name='Observed')
    fig.add_scatter(x=scored.date,y=scored.expected_consumption_liters,name='Historical expected',line={'dash':'dash'})
    fig.update_layout(height=320,paper_bgcolor='white',plot_bgcolor='white',yaxis_title='Litres'); st.plotly_chart(fig,use_container_width=True)
    st.subheader('Recent unusual usage')
    if alerts.empty: st.success('No unusual consumption requiring inspection was flagged.')
    else: st.dataframe(alerts[['date','daily_consumption_liters','expected_consumption_liters','day_type','alert_reason']].tail(10),use_container_width=True,hide_index=True)
elif page=='Explore Data':
    st.subheader('Exploratory data analysis')
    lo,hi=scored.date.min().date(),scored.date.max().date(); dr=st.date_input('Date range',value=(lo,hi),min_value=lo,max_value=hi)
    view=scored.copy()
    if isinstance(dr,tuple) and len(dr)==2: view=view[(view.date.dt.date>=dr[0])&(view.date.dt.date<=dr[1])]
    if view.empty: st.warning('No rows in selected date range.'); st.stop()
    c1,c2=st.columns(2)
    with c1: st.plotly_chart(px.histogram(view,x='daily_consumption_liters',nbins=25,title='Consumption distribution'),use_container_width=True)
    with c2: st.plotly_chart(px.box(view,x='day_type',y='daily_consumption_liters',color='day_type',title='Weekday/weekend comparison'),use_container_width=True)
    c3,c4=st.columns(2)
    with c3: st.plotly_chart(px.scatter(view,x='occupancy',y='daily_consumption_liters',color='day_type',hover_data=['date'],title='Occupancy vs consumption'),use_container_width=True)
    with c4:
        weekly=view.assign(week=view.date.dt.to_period('W').astype(str)).groupby('week',as_index=False).daily_consumption_liters.mean()
        st.plotly_chart(px.line(weekly,x='week',y='daily_consumption_liters',markers=True,title='Weekly average'),use_container_width=True)
    st.dataframe(view,use_container_width=True,hide_index=True)
    st.download_button('Download processed CSV',view.to_csv(index=False).encode(), 'leaklens_processed.csv','text/csv')
elif page=='Anomaly Alerts':
    st.subheader('Unusual consumption and inspection support')
    cat=st.selectbox('Filter category',['All']+sorted(scored.alert_status.unique()))
    view=scored if cat=='All' else scored[scored.alert_status==cat]
    st.dataframe(view[['date','daily_consumption_liters','expected_consumption_liters','usage_deviation_pct','occupancy','day_type','alert_status','alert_reason','suggested_action']],use_container_width=True,hide_index=True)
    st.info('An alert is an early-warning signal, not proof of a leak or confirmed water wastage. Verify the meter and context, then inspect physically.')
    st.download_button('Download alert history',view.to_csv(index=False).encode(),'leaklens_alert_history.csv','text/csv')
elif page=='MLOps & Monitoring':
    st.subheader('MLOps & monitoring'); a,b,c=st.columns(3)
    with a:kpi('Model','Isolation Forest','Unsupervised detection')
    with b:kpi('Rows analysed',f'{len(scored):,}','Current dataset')
    with c:kpi('Inspection alert share',f'{len(alerts)/len(scored)*100:.1f}%','Context + model screening')
    st.subheader('Data quality'); st.json(quality)
    st.plotly_chart(px.line(scored,x='date',y='usage_deviation_pct',markers=True,title='Deviation from expected usage (%)').add_hline(y=35,line_dash='dash'),use_container_width=True)
    st.write('Features:',', '.join(features)); st.caption('Model is loaded from disk. Retrain after reviewing new representative data; synthetic events are not verified labels.')
    if st.button('Retrain model and log experiment'):
        new_model,new_features=train_detector(df); save_model(new_model,new_features,MODEL,{'model_name':'IsolationForest','training_rows':len(df)})
        try:
            import mlflow
            mlflow.set_experiment('LeakLens')
            with mlflow.start_run(): mlflow.log_param('model','IsolationForest'); mlflow.log_param('features',','.join(new_features)); mlflow.log_metric('training_rows',len(df)); mlflow.log_artifact(str(MODEL))
            st.success('Model retrained and MLflow run logged.')
        except Exception as e: st.warning(f'Model saved locally; MLflow unavailable: {e}')
        st.rerun()
    st.code('mlflow ui',language='bash')
else:
    st.subheader('About LeakLens')
    st.write('LeakLens analyses hostel water-consumption readings to identify unusual usage early and support timely inspection and corrective action that may help reduce water wastage.')
    st.markdown('''**Workflow**\n1. Ingest manual main-meter readings or CSV data.\n2. Validate data and calculate daily use from cumulative readings where required.\n3. Compare usage with historical weekday/weekend patterns and occupancy.\n4. Use Isolation Forest and contextual comparison to flag unusual patterns.\n5. Review alerts and record inspection outcomes.\n\n**Limitations**\n- One main meter means whole-hostel totals only.\n- The app cannot locate the source or prove a leak/wastage.\n- Synthetic/demo events are simulated, not verified incidents.\n- Real-world usefulness needs validation with actual meter readings and inspection feedback.''')
