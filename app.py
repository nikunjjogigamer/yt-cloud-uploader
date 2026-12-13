import json
import os
import tempfile
from datetime import datetime, time, timedelta
import streamlit as st

st.set_page_config(page_title="Cloud YouTube Gaming Scheduler", layout="wide")
st.title("Cloud YouTube Gaming Auto-Analyzer & Scheduler")

app_password = st.secrets.get("APP_PASSWORD", "")
if app_password:
    if "authenticated_user" not in st.session_state:
        st.session_state.authenticated_user = False
    if not st.session_state.authenticated_user:
        pwd = st.text_input("Enter Dashboard Passcode", type="password")
        if st.button("Unlock"):
            if pwd == app_password:
                st.session_state.authenticated_user = True
                st.rerun()
            else:
                st.error("Incorrect passcode.")
        st.stop()

from analyzer import analyze_gaming_video
from cloud_services import (
    build_oauth_flow,
    download_drive_file,
    get_google_services,
    get_or_create_folder,
    list_incoming_videos,
    move_drive_file,
    upload_scheduled_video,
)

redirect_uri = st.secrets["REDIRECT_URI"]

if "code" in st.query_params and "google_creds" not in st
