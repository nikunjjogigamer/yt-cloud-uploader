import json
import os
import urllib.parse
import requests
import streamlit as st

DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def get_client_config() -> dict:
    raw_json = st.secrets["GOOGLE_CLIENT_SECRET_JSON"]
    data = json.loads(raw_json)
    return data.get("web") or data.get("installed")


def get_auth_url(redirect_uri: str, service: str) -> str:
    cfg = get_client_config()
    scope = DRIVE_SCOPE if service == "drive" else YOUTUBE_SCOPE
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": scope,
        "state": service,
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"


def exchange_code_for_tokens(code: str, redirect_uri: str) -> dict:
    cfg = get_client_config()
    res = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=30,
    )
    res.raise_for_status()
    return res.json()


def refresh_access_token(creds: dict) -> str:
    if "refresh_token" not in creds:
        return creds["access_token"]
    cfg = get_client_config()
    res = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "refresh_token": creds["refresh_token"],
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    if res.ok:
        creds["access_token"] = res.json()["access_token"]
    return creds["access_token"]


def _headers(creds: dict) -> dict:
    token = refresh_access_token(creds)
    return {"Authorization": f"Bearer {token}"}


def get_or_create_folder(drive_creds: dict, folder_name: str) -> str:
    q = (
        f"name = '{folder_name}' and "
        "mimeType = 'application/vnd.google-apps.folder' and "
        "trashed = false"
    )
    res = requests.get(
        "https://www.googleapis.com/drive/v3/files",
        headers=_headers(drive_creds),
        params={"q": q, "spaces": "drive", "fields": "files(id, name)"},
        timeout=30,
    )
    res.raise_for_status()
    files = res.json().get("files", [])
    if files:
        return files[0]["id"]

    create_res = requests.post(
        "https://www.googleapis.com/drive/v3/files",
        headers={**_headers(drive_creds), "Content-Type": "application/json"},
        json={"name": folder_name, "mimeType": "application/vnd.google-apps.folder"},
        params={"fields": "id"},
        timeout=30,
    )
    create_res.raise_for_status()
    return create_res.json()["id"]


def list_incoming_videos(drive_creds: dict, incoming_folder_id: str, sort_oldest_first: bool = True) -> list:
    order_by = "createdTime asc" if sort_oldest_first else "name asc"
    q = (
        f"'{incoming_folder_id}' in parents and "
        "mimeType contains 'video/' and "
        "trashed = false"
    )
    res = requests.get(
        "https://www.googleapis.com/drive/v3/files",
        headers=_headers(drive_creds),
        params={
            "q": q,
            "orderBy": order_by,
            "spaces": "drive",
            "fields": "files(id, name, createdTime, size)",
        },
        timeout=30,
    )
    res.raise_for_status()
    return res.json().get("files", [])


def download_drive_file(drive_creds: dict, file_id: str, dest_path: str):
    with requests.get(
        f"https://www.googleapis.com/drive/v3/files/{file_id}",
        headers=_headers(drive_creds),
        params={"alt": "media"},
        stream=True,
        timeout=300,
    ) as r:
        r.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)


def move_drive_file(drive_creds: dict, file_id: str, old_parent_id: str, new_parent_id: str):
    res = requests.patch(
        f"https://www.googleapis.com/drive/v3/files/{file_id}",
        headers=_headers(drive_creds),
        params={
            "addParents": new_parent_id,
            "removeParents": old_parent_id,
            "fields": "id, parents",
        },
        timeout=30,
    )
    res.raise_for_status()


def upload_scheduled_video(
    yt_creds: dict,
    video_path: str,
    title: str,
    description: str,
    hashtags: str,
    publish_at_iso: str,
) -> str:
    full_description = f"{description.strip()}\n\n{hashtags.strip()}".strip()
    file_size = os.path.getsize(video_path)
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

    init_res = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        headers={
            **_headers(yt_creds),
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/*",
        },
        params={"uploadType": "resumable", "part": "snippet,status"},
        json=body,
        timeout=60,
    )
    init_res.raise_for_status()
    upload_url = init_res.headers["Location"]

    with open(video_path, "rb") as f:
        up_res = requests.put(
            upload_url,
            headers={
                "Content-Length": str(file_size),
                "Content-Type": "video/*",
            },
            data=f,
            timeout=600,
        )
    up_res.raise_for_status()
    return up_res.json()["id"]
