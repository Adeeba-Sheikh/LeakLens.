import streamlit as st
from database import authenticate_user

def show_login():
    if st.session_state.get('user'): return True
    st.markdown('''<style>.login-wrap{max-width:480px;margin:5vh auto;padding:28px;background:white;border:1px solid #e2edf5;border-radius:18px}.login-title{font-size:2rem;font-weight:800;color:#153c5b}.login-sub{color:#71869a}</style><div class="login-wrap"><div class="login-title">💧 LeakLens</div><div class="login-sub">Hostel water management workspace</div></div>''',unsafe_allow_html=True)
    _,center,_=st.columns([1,2,1])
    with center:
        with st.form('login_form'):
            username=st.text_input('Username'); password=st.text_input('Password',type='password')
            submitted=st.form_submit_button('Sign in',use_container_width=True,type='primary')
        if submitted:
            user=authenticate_user(username,password)
            if user: st.session_state['user']=user; st.rerun()
            else: st.error('Incorrect username/password, or account is inactive.')
        with st.expander('Local demo login details'):
            st.caption('Warden: `warden` / `Warden@123`'); st.caption('Maintenance: `maintenance` / `Maint@123`')
            st.warning('Local demo credentials only. Change them before any real deployment.')
    return False

def show_user_sidebar():
    user=st.session_state.get('user')
    if user:
        st.caption(f"Signed in as **{user['full_name']}** · {user['role'].title()}")
        if st.button('Log out',use_container_width=True): st.session_state.pop('user',None); st.rerun()
