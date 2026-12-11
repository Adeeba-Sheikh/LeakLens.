from pathlib import Path
import hashlib,hmac,secrets,sqlite3
BASE=Path(__file__).resolve().parent; DB_PATH=BASE/'data'/'leaklens.db'
def get_connection():
    DB_PATH.parent.mkdir(parents=True,exist_ok=True); c=sqlite3.connect(DB_PATH,timeout=20); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def _hash(password,salt=None):
    salt=salt or secrets.token_bytes(16); return salt,hashlib.pbkdf2_hmac('sha256',password.encode(),salt,200000)
def init_db():
    with get_connection() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,full_name TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('warden','maintenance')),password_salt BLOB NOT NULL,password_hash BLOB NOT NULL,active INTEGER NOT NULL DEFAULT 1,created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')
        c.execute('''CREATE TABLE IF NOT EXISTS readings(id INTEGER PRIMARY KEY,reading_date TEXT UNIQUE NOT NULL,meter_reading REAL,daily_consumption_liters REAL NOT NULL,occupancy INTEGER NOT NULL,entered_by INTEGER,is_baseline INTEGER NOT NULL DEFAULT 0,created_at TEXT DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(entered_by) REFERENCES users(id))''')
        c.execute('''CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY,reading_id INTEGER NOT NULL UNIQUE,status TEXT NOT NULL,reason TEXT,suggested_action TEXT,workflow_status TEXT DEFAULT 'New',assigned_to INTEGER,created_at TEXT DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(reading_id) REFERENCES readings(id),FOREIGN KEY(assigned_to) REFERENCES users(id))''')
        c.execute('''CREATE TABLE IF NOT EXISTS inspections(id INTEGER PRIMARY KEY,alert_id INTEGER NOT NULL,maintenance_user_id INTEGER NOT NULL,findings TEXT,action_taken TEXT,outcome TEXT,completed_at TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(alert_id) REFERENCES alerts(id),FOREIGN KEY(maintenance_user_id) REFERENCES users(id))''')
        cols={r['name'] for r in c.execute('PRAGMA table_info(readings)')}
        if 'is_baseline' not in cols: c.execute('ALTER TABLE readings ADD COLUMN is_baseline INTEGER NOT NULL DEFAULT 0')
        if c.execute('SELECT COUNT(*) n FROM users').fetchone()['n']==0:
            for u,n,r,p in [('warden','Hostel Warden','warden','Warden@123'),('maintenance','Maintenance Staff','maintenance','Maint@123')]:
                s,h=_hash(p); c.execute('INSERT INTO users(username,full_name,role,password_salt,password_hash) VALUES(?,?,?,?,?)',(u,n,r,s,h))
        c.commit()
def authenticate_user(username,password):
    with get_connection() as c: u=c.execute('SELECT * FROM users WHERE username=?',(username.strip().lower(),)).fetchone()
    if not u or not u['active']: return None
    _,candidate=_hash(password,u['password_salt'])
    if not hmac.compare_digest(candidate,u['password_hash']): return None
    return {k:u[k] for k in ('id','username','full_name','role')}
def create_user(username,full_name,role,password):
    username=username.strip().lower(); full_name=full_name.strip(); role=role.strip().lower()
    if not username or not full_name: raise ValueError('Name and username are required.')
    if role not in ('warden','maintenance'): raise ValueError('Choose a valid role.')
    if len(password)<8: raise ValueError('Password must contain at least 8 characters.')
    s,h=_hash(password)
    try:
        with get_connection() as c: c.execute('INSERT INTO users(username,full_name,role,password_salt,password_hash) VALUES(?,?,?,?,?)',(username,full_name,role,s,h)); c.commit()
    except sqlite3.IntegrityError as e: raise ValueError('Username already exists.') from e
def list_users():
    with get_connection() as c: return [dict(r) for r in c.execute('SELECT id,username,full_name,role,active,created_at FROM users ORDER BY created_at DESC')]
def set_user_active(uid,active):
    with get_connection() as c: c.execute('UPDATE users SET active=? WHERE id=?',(int(bool(active)),int(uid))); c.commit()
def add_reading(reading_date,meter_reading,occupancy,entered_by):
    if float(meter_reading)<=0: raise ValueError('Meter reading must be greater than zero.')
    if int(occupancy)<=0: raise ValueError('Occupancy must be greater than zero.')
    with get_connection() as c:
        prev=c.execute('SELECT reading_date,meter_reading FROM readings WHERE meter_reading IS NOT NULL ORDER BY reading_date DESC LIMIT 1').fetchone()
        if prev and reading_date<=prev['reading_date']: raise ValueError('Choose a date later than the latest saved reading.')
        baseline=prev is None; daily=0 if baseline else float(meter_reading)-float(prev['meter_reading'])
        if not baseline and daily<=0: raise ValueError('New cumulative meter reading must exceed the previous reading.')
        try:
            c.execute('INSERT INTO readings(reading_date,meter_reading,daily_consumption_liters,occupancy,entered_by,is_baseline) VALUES(?,?,?,?,?,?)',(reading_date,float(meter_reading),daily,int(occupancy),int(entered_by),int(baseline))); c.commit()
        except sqlite3.IntegrityError as e: raise ValueError('Reading date already exists or account reference is invalid.') from e
    return {'daily_consumption_liters':daily,'is_baseline':baseline}
def list_readings():
    with get_connection() as c: return [dict(r) for r in c.execute('SELECT r.*,u.full_name entered_by_name FROM readings r LEFT JOIN users u ON r.entered_by=u.id ORDER BY reading_date DESC')]
def readings_as_dataframe():
    import pandas as pd
    with get_connection() as c: rows=[dict(r) for r in c.execute("SELECT reading_date date,daily_consumption_liters,occupancy FROM readings WHERE is_baseline=0 ORDER BY reading_date")]
    return pd.DataFrame(rows)
def upsert_alert(date,status,reason,action):
    with get_connection() as c:
        r=c.execute('SELECT id FROM readings WHERE reading_date=?',(date,)).fetchone()
        if not r:return
        c.execute('''INSERT INTO alerts(reading_id,status,reason,suggested_action) VALUES(?,?,?,?) ON CONFLICT(reading_id) DO UPDATE SET status=excluded.status,reason=excluded.reason,suggested_action=excluded.suggested_action''',(r['id'],status,reason,action)); c.commit()
def list_alerts():
    with get_connection() as c: return [dict(r) for r in c.execute('''SELECT a.*,r.reading_date,r.daily_consumption_liters,r.occupancy FROM alerts a JOIN readings r ON r.id=a.reading_id ORDER BY r.reading_date DESC''')]
def update_alert_workflow(alert_id,status,assigned_to=None):
    allowed={'New','Assigned','Inspection in progress','Resolved','No issue found'}
    if status not in allowed: raise ValueError('Invalid workflow status.')
    with get_connection() as c: c.execute('UPDATE alerts SET workflow_status=?,assigned_to=? WHERE id=?',(status,assigned_to,int(alert_id))); c.commit()
def add_inspection(alert_id,user_id,findings,action_taken,outcome):
    if not findings.strip(): raise ValueError('Inspection findings are required.')
    with get_connection() as c:
        c.execute('INSERT INTO inspections(alert_id,maintenance_user_id,findings,action_taken,outcome,completed_at) VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)',(int(alert_id),int(user_id),findings.strip(),action_taken.strip(),outcome))
        c.execute('UPDATE alerts SET workflow_status=? WHERE id=?',(outcome,int(alert_id))); c.commit()
def list_inspections():
    with get_connection() as c: return [dict(r) for r in c.execute('''SELECT i.*,u.full_name maintenance_name,r.reading_date FROM inspections i JOIN users u ON u.id=i.maintenance_user_id JOIN alerts a ON a.id=i.alert_id JOIN readings r ON r.id=a.reading_id ORDER BY i.created_at DESC''')]
