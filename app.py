import json
import os
import tempfile
from datetime import datetime, time, timedelta
import streamlit as st

st.set_page_config(page_title="Cloud YouTube Gaming Scheduler", layout="wide")
st.title("Cloud YouTube Gaming Auto-Analyzer & Scheduler")

app_password = st.secrets.get("APP_PASSWORD", "")
if app_password:
    if not st.session_state.get("authenticated_user", False):
        with st.form("login_form"):
            pwd = st.text_input("Enter Dashboard Passcode", type="password")
            submitted = st.form_submit_button("Unlock", type="primary")
            if submitted:
                if pwd == app_password:
                    st.session_state.authenticated_user = True
                    st.rerun()
                else:
                    st.error("Incorrect passcode.")
        st.stop()
