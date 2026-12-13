import io
import json
import streamlit as st
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

SCOPES = [
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/youtube.upload",
]


def get_client_config() -> dict:
    raw_json = st.secrets["GOOGLE_CLIENT_SECRET_JSON"]
    return json.loads(raw_json)


def build_oauth_flow(redirect_uri: str) -> Flow:
    client_config = get_client_config()
    flow = Flow.from_client_config(client_config, scopes=SCOPES, redirect_uri=redirect_uri)
    return flow


def get_google_services(creds_dict: dict):
    creds = Credentials.from_authorized_user_info(creds_dict, SCOPES)
    drive = build("drive", "v3", credentials=creds)
    youtube = build("youtube", "v3", credentials=creds)
    return drive, youtube


def get_or_create_folder(drive, folder_name: str) -> str:
    query = (
        f"name = '{folder_name}' and "
        "mimeType = 'application/vnd.google-apps.folder' and "
        "trashed = false"
    )
    res = drive.files().list(q=query, spaces="drive", fields="files(id, name)").execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]

    meta = {"name": folder_name, "mimeType": "application/vnd.google-apps.folder"}
    folder = drive.files().create(body=meta, fields="id").execute()
    return folder["id"]


def list_incoming_videos(drive, incoming_folder_id: str, sort_oldest_first: bool = True) -> list:
    order_by = "createdTime asc" if sort_oldest_first else "name asc"
    query = (
        f"'{incoming_folder_id}' in parents and "
        "mimeType contains 'video/' and "
        "trashed = false"
    )
    res = drive.files().list(
        q=query,
        orderBy=order_by,
        spaces="drive",
        fields="files(id, name, createdTime, size)",
    ).execute()
    return res.get("files", [])


def download_drive_file(drive, file_id: str, dest_path: str):
    request = drive.files().get_media(fileId=file_id)
    with io.FileIO(dest_path, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()


def move_drive_file(drive, file_id: str, old_parent_id: str, new_parent_id: str):
    drive.files().update(
        fileId=file_id,
        addParents=new_parent_id,
        removeParents=old_parent_id,
        fields="id, parents",
    ).execute()


def upload_scheduled_video(
    youtube,
    video_path: str,
    title: str,
    description: str,
    hashtags: str,
    publish_at_iso: str,
) -> str:
    full_description = f"{description.strip()}\n\n{hashtags.strip()}".strip()
    body = {
        "snippet": {
            "title": title[:100],
            "description": full_description,
            "categoryId": "20",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at_iso,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(video_path, chunksize=4 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]
