import json
import os
import urllib.parse
import requests
import streamlit as st

DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def get_client_config() -> dict:
    raw = st.secrets["GOOGLE_CLIENT_SECRET_JSON"]
    data = json.loads(raw) if isinstance(raw, str) else dict(raw)
    return data.get("web") or data.get("installed")


def get_auth_url(redirect_uri: str, service: str) -> str:
    cfg = get_client_config()
    scope = DRIVE_SCOPE if service == "drive" else YOUTUBE_SCOPE
    params = {
        "client_id": cfg["client_id"].strip(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": scope,
        "state": service,
        "access_type": "offline",
        "prompt": "select_account consent",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"


def exchange_code_for_tokens(code: str, redirect_uri: str) -> dict:
    cfg = get_client_config()
    res = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": cfg["client_id"].strip(),
            "client_secret": cfg["client_secret"].strip(),
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=30,
    )
    if not res.ok:
        raise RuntimeError(f"OAuth code exchange failed ({res.status_code}): {res.text}")
    return res.json()


def refresh_access_token(creds: dict) -> str:
    if "refresh_token" not in creds:
        return creds["access_token"]
    cfg = get_client_config()
    refresh_tok = creds["refresh_token"].strip()
    res = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": cfg["client_id"].strip(),
            "client_secret": cfg["client_secret"].strip(),
            "refresh_token": refresh_tok,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    if not res.ok:
        raise RuntimeError(f"Google token refresh failed ({res.status_code}): {res.text}")
    creds["access_token"] = res.json()["access_token"]
    return creds["access_token"]


def _headers(creds: dict) -> dict:
    token = refresh_access_token(creds)
    return {"Authorization": f"Bearer {token}"}


def get_or_create_folder(creds: dict, folder_name: str) -> str:
    headers = _headers(creds)
    query = (
        f"name='{folder_name}' and "
        "mimeType='application/vnd.google-apps.folder' and "
        "trashed=false"
    )
    res = requests.get(
        "https://www.googleapis.com/drive/v3/files",
        headers=headers,
        params={"q": query, "spaces": "drive", "fields": "files(id, name)"},
        timeout=30,
    )
    if not res.ok:
        raise RuntimeError(f"Drive folder search failed ({res.status_code}): {res.text}")
    files = res.json().get("files", [])
    if files:
        return files[0]["id"]

    create_res = requests.post(
        "https://www.googleapis.com/drive/v3/files",
        headers={**headers, "Content-Type": "application/json"},
        params={"fields": "id"},
        json={"name": folder_name, "mimeType": "application/vnd.google-apps.folder"},
        timeout=30,
    )
    if not create_res.ok:
        raise RuntimeError(f"Drive folder creation failed ({create_res.status_code}): {create_res.text}")
    return create_res.json()["id"]


def list_incoming_videos(creds: dict, folder_id: str, sort_oldest_first: bool = True) -> list:
    headers = _headers(creds)
    query = f"'{folder_id}' in parents and mimeType contains 'video/' and trashed=false"
    order_by = "createdTime asc" if sort_oldest_first else "name asc"
    res = requests.get(
        "https://www.googleapis.com/drive/v3/files",
        headers=headers,
        params={
            "q": query,
            "orderBy": order_by,
            "fields": "files(id, name, createdTime, size)",
            "pageSize": 100,
        },
        timeout=30,
    )
    if not res.ok:
        raise RuntimeError(f"Drive file listing failed ({res.status_code}): {res.text}")
    return res.json().get("files", [])


def download_drive_file(creds: dict, file_id: str, local_path: str):
    headers = _headers(creds)
    with requests.get(
        f"https://www.googleapis.com/drive/v3/files/{file_id}",
        headers=headers,
        params={"alt": "media"},
        stream=True,
        timeout=300,
    ) as res:
        if not res.ok:
            raise RuntimeError(f"Drive download failed ({res.status_code}): {res.text}")
        with open(local_path, "wb") as f:
            for chunk in res.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)


def move_drive_file(creds: dict, file_id: str, old_parent_id: str, new_parent_id: str):
    headers = _headers(creds)
    res = requests.patch(
        f"https://www.googleapis.com/drive/v3/files/{file_id}",
        headers=headers,
        params={
            "addParents": new_parent_id,
            "removeParents": old_parent_id,
            "fields": "id, parents",
        },
        timeout=30,
    )
    if not res.ok:
        raise RuntimeError(f"Drive file move failed ({res.status_code}): {res.text}")


def upload_scheduled_video(
    yt_creds: dict,
    video_path: str,
    title: str,
    description: str,
    hashtags: str,
    publish_at_iso: str,
) -> str:
    headers = _headers(yt_creds)
    full_description = f"{description.strip()}\n\n{hashtags.strip()}".strip()
    tags_list = [t.lstrip("#") for t in hashtags.split() if t.startswith("#")]

    body = {
        "snippet": {
            "title": title[:100],
            "description": full_description,
            "tags": tags_list,
            "categoryId": "20",  # Gaming
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at_iso,
            "selfDeclaredMadeForKids": False,
        },
    }

    file_size = os.path.getsize(video_path)
    init_res = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        headers={
            **headers,
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/*",
        },
        params={"uploadType": "resumable", "part": "snippet,status"},
        json=body,
        timeout=60,
    )
    if not init_res.ok:
        raise RuntimeError(f"YouTube upload init failed ({init_res.status_code}): {init_res.text}")

    upload_url = init_res.headers["Location"]
    with open(video_path, "rb") as f:
        upload_res = requests.put(
            upload_url,
            headers={
                "Content-Length": str(file_size),
                "Content-Type": "video/*",
            },
            data=f,
            timeout=600,
        )
    if not upload_res.ok:
        raise RuntimeError(f"YouTube upload failed ({upload_res.status_code}): {upload_res.text}")
    return upload_res.json()["id"]
