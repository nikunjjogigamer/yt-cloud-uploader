import json
import os
import tempfile
from datetime import datetime, time, timedelta
import streamlit as st

st.set_page_config(page_title="Cloud YouTube Gaming Scheduler", layout="wide")
st.title("Cloud YouTube Gaming Auto-Analyzer & Scheduler")

TOKEN_CACHE_FILE = "/tmp/yt_cloud_tokens.json"


def load_saved_tokens() -> dict:
    if os.path.exists(TOKEN_CACHE_FILE):
        try:
            with open(TOKEN_CACHE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_tokens(data: dict):
    with open(TOKEN_CACHE_FILE, "w") as f:
        json.dump(data, f)


try:
    from analyzer import analyze_gaming_video
    from cloud_services import (
        download_drive_file,
        exchange_code_for_tokens,
        get_auth_url,
        get_or_create_folder,
        list_incoming_videos,
        move_drive_file,
        upload_scheduled_video,
    )

    redirect_uri = st.secrets["REDIRECT_URI"]
    saved = load_saved_tokens()

    # 1. Capture OAuth redirect code FIRST before password rerun wipes query_params
    if "code" in st.query_params:
        service_state = st.query_params.get("state", "drive")
        tokens = exchange_code_for_tokens(st.query_params["code"], redirect_uri)
        saved[service_state] = tokens
        save_tokens(saved)
        st.session_state.authenticated_user = True
        st.query_params.clear()
        st.rerun()

    # 2. Password gate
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

    # 3. Same-tab OAuth links (prevents opening duplicate Streamlit tabs)
    if "drive" not in saved:
        st.info("Step 1 of 2: Connect Google Drive to access your `YT_Incoming` folder.")
        drive_url = get_auth_url(redirect_uri, "drive")
        st.markdown(
            f'<a href="{drive_url}" target="_self" style="display:inline-block;padding:0.5rem 1rem;'
            f'background-color:#ff4b4b;color:white;text-decoration:none;border-radius:0.5rem;font-weight:600;">'
            f'1. Connect Google Drive</a>',
            unsafe_allow_html=True,
        )
        st.stop()

    if "youtube" not in saved:
        st.success("Google Drive connected!")
        st.info("Step 2 of 2: Connect YouTube so the app can upload and schedule your videos.")
        yt_url = get_auth_url(redirect_uri, "youtube")
        st.markdown(
            f'<a href="{yt_url}" target="_self" style="display:inline-block;padding:0.5rem 1rem;'
            f'background-color:#ff4b4b;color:white;text-decoration:none;border-radius:0.5rem;font-weight:600;">'
            f'2. Connect YouTube Channel</a>',
            unsafe_allow_html=True,
        )
        st.stop()

    drive_creds = saved["drive"]
    yt_creds = saved["youtube"]

    incoming_id = get_or_create_folder(drive_creds, "YT_Incoming")
    uploaded_id = get_or_create_folder(drive_creds, "YT_Uploaded")

    with st.sidebar:
        st.header("Schedule Settings")
        start_date = st.date_input("1st Video Publish Date", value=datetime.now().date() + timedelta(days=1))
        publish_time = st.time_input("Daily Publish Time (IST)", value=time(18, 0))
        sort_by = st.selectbox("Video Order", ["Oldest File First", "Filename (A-Z)"])
        scan_clicked = st.button("1. Scan & Analyze Drive Videos", type="primary", use_container_width=True)

        st.divider()
        if st.button("Disconnect Accounts"):
            if os.path.exists(TOKEN_CACHE_FILE):
                os.remove(TOKEN_CACHE_FILE)
            st.rerun()

    drive_files = list_incoming_videos(drive_creds, incoming_id, sort_oldest_first=(sort_by == "Oldest File First"))
    st.info(f"Found **{len(drive_files)}** video(s) in Google Drive `YT_Incoming` folder.")

    if "analyzed_videos" not in st.session_state:
        st.session_state.analyzed_videos = []

    if scan_clicked:
        if not drive_files:
            st.warning("Upload your gaming videos to the `YT_Incoming` folder in Google Drive first.")
        else:
            results = []
            progress = st.progress(0)
            for idx, f_meta in enumerate(drive_files):
                fname = f_meta["name"]
                with st.spinner(f"Cloud analyzing ({idx + 1}/{len(drive_files)}): {fname}..."):
                    ext = os.path.splitext(fname)[1] or ".mp4"
                    tmp_fd, tmp_path = tempfile.mkstemp(prefix="gdrive_", suffix=ext)
                    os.close(tmp_fd)
                    try:
                        download_drive_file(drive_creds, f_meta["id"], tmp_path)
                        meta = analyze_gaming_video(tmp_path, fname)
                        assigned_date = start_date + timedelta(days=idx)
                        results.append({
                            "drive_id": f_meta["id"],
                            "filename": fname,
                            "duration_sec": meta["duration_sec"],
                            "category": meta["category"],
                            "title": meta["title"],
                            "description": meta["description"],
                            "hashtags": meta["hashtags"],
                            "publish_date": assigned_date,
                            "publish_time": publish_time,
                            "approved": True,
                        })
                    except Exception as e:
                        st.error(f"Failed to analyze {fname}: {e}")
                    finally:
                        if os.path.exists(tmp_path):
                            os.remove(tmp_path)
                progress.progress((idx + 1) / len(drive_files))

            st.session_state.analyzed_videos = results
            st.success("Cloud analysis complete! Review and edit below before uploading.")

    if st.session_state.analyzed_videos:
        st.subheader("Review & Approve Scheduled Queue")

        for i, item in enumerate(st.session_state.analyzed_videos):
            with st.container(border=True):
                col1, col2, col3 = st.columns([2, 4, 2])

                with col1:
                    st.markdown(f"**File:** `{item['filename']}`")
                    st.markdown(f"**Length:** `{item['duration_sec']}s`")
                    item["category"] = st.selectbox(
                        "Detected Type",
                        ["Shorts", "Long-Form"],
                        index=0 if item["category"] == "Shorts" else 1,
                        key=f"cat_{i}",
                    )
                    item["approved"] = st.checkbox("Approve for Upload", value=item["approved"], key=f"app_{i}")

                with col2:
                    item["title"] = st.text_input("Clickable Title", value=item["title"], key=f"title_{i}")
                    item["hashtags"] = st.text_input("Hashtags", value=item["hashtags"], key=f"tags_{i}")
                    item["description"] = st.text_area("Description", value=item["description"], height=80, key=f"desc_{i}")

                with col3:
                    item["publish_date"] = st.date_input("Publish Date", value=item["publish_date"], key=f"date_{i}")
                    item["publish_time"] = st.time_input("Publish Time (IST)", value=item["publish_time"], key=f"time_{i}")

        if st.button("2. Approve & Upload Selected to YouTube", type="primary"):
            approved_items = [v for v in st.session_state.analyzed_videos if v["approved"]]
            if not approved_items:
                st.warning("No videos are checked for approval.")
            else:
                for item in approved_items:
                    dt_combined = datetime.combine(item["publish_date"], item["publish_time"])
                    iso_timestamp = dt_combined.strftime("%Y-%m-%dT%H:%M:%S+05:30")

                    with st.spinner(f"Streaming {item['filename']} from Drive to YouTube ({iso_timestamp})..."):
                        ext = os.path.splitext(item["filename"])[1] or ".mp4"
                        tmp_fd, tmp_path = tempfile.mkstemp(prefix="yt_up_", suffix=ext)
                        os.close(tmp_fd)
                        try:
                            download_drive_file(drive_creds, item["drive_id"], tmp_path)
                            video_id = upload_scheduled_video(
                                yt_creds=yt_creds,
                                video_path=tmp_path,
                                title=item["title"],
                                description=item["description"],
                                hashtags=item["hashtags"],
                                publish_at_iso=iso_timestamp,
                            )
                            move_drive_file(drive_creds, item["drive_id"], incoming_id, uploaded_id)
                            st.success(f"Uploaded **{item['filename']}** (Video ID: `{video_id}`) -> Scheduled for `{iso_timestamp}`")
                        except Exception as e:
                            st.error(f"Upload failed for {item['filename']}: {e}")
                        finally:
                            if os.path.exists(tmp_path):
                                os.remove(tmp_path)

                st.session_state.analyzed_videos = []

except Exception as e:
    st.exception(e)
