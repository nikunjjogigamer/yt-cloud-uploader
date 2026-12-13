import json
import os
import tempfile
from datetime import datetime, time, timedelta
import streamlit as st

st.set_page_config(page_title="Cloud YouTube Gaming Scheduler", layout="wide")
st.title("Cloud YouTube Gaming Auto-Analyzer & Scheduler")

# Password gate runs FIRST before importing any Google SDKs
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

# Lazy-load Google SDK modules only after passcode unlock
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

# Handle OAuth redirect callback
if "code" in st.query_params and "google_creds" not in st.session_state:
    flow = build_oauth_flow(redirect_uri)
    flow.fetch_token(code=st.query_params["code"])
    st.session_state.google_creds = json.loads(flow.credentials.to_json())
    st.query_params.clear()
    st.rerun()

if "google_creds" not in st.session_state:
    st.info("Step 1: Connect your Google Drive & YouTube account to load your `YT_Incoming` folder.")
    flow = build_oauth_flow(redirect_uri)
    auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")
    st.link_button("Connect Google Drive & YouTube", auth_url, type="primary")
    st.stop()

drive, youtube = get_google_services(st.session_state.google_creds)
incoming_id = get_or_create_folder(drive, "YT_Incoming")
uploaded_id = get_or_create_folder(drive, "YT_Uploaded")

with st.sidebar:
    st.header("Schedule Settings")
    start_date = st.date_input("1st Video Publish Date", value=datetime.now().date() + timedelta(days=1))
    publish_time = st.time_input("Daily Publish Time (IST)", value=time(18, 0))
    sort_by = st.selectbox("Video Order", ["Oldest File First", "Filename (A-Z)"])
    scan_clicked = st.button("1. Scan & Analyze Drive Videos", type="primary", use_container_width=True)

drive_files = list_incoming_videos(drive, incoming_id, sort_oldest_first=(sort_by == "Oldest File First"))
st.info(f"Found **{len(drive_files)}** video(s) in Google Drive `YT_Incoming` folder.")

if "analyzed_videos" not in
