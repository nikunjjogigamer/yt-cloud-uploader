import json
import os
import requests
import shutil
import subprocess
import tempfile
import time
import streamlit as st


def get_video_duration_seconds(video_path: str) -> float:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path,
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    return float(result.stdout.strip())


def classify_video_format(duration_sec: float) -> str:
    return "Shorts" if duration_sec <= 180.0 else "Long-Form"


def analyze_gaming_video(video_path: str, original_filename: str) -> dict:
    api_key = st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing in Streamlit Secrets.")

    duration_sec = get_video_duration_seconds(video_path)
    video_format = classify_video_format(duration_sec)

    ext = os.path.splitext(original_filename)[1] or ".mp4"
    tmp_fd, safe_temp_path = tempfile.mkstemp(prefix="yt_upload_", suffix=ext)
    os.close(tmp_fd)
    shutil.copy2(video_path, safe_temp_path)

    file_uri = None
    file_name = None

    try:
        file_size = os.path.getsize(safe_temp_path)
        start_headers = {
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(file_size),
            "X-Goog-Upload-Header-Content-Type": "video/mp4",
            "Content-Type": "application/json",
        }
        start_res = requests.post(
            f"https://generativelanguage.googleapis.com/upload/v1beta/files?key={api_key}",
            headers=start_headers,
            json={"file": {"display_name": os.path.basename(safe_temp_path)}},
            timeout=60,
        )
        start_res.raise_for_status()
        upload_url = start_res.headers["X-Goog-Upload-URL"]

        with open(safe_temp_path, "rb") as f:
            upload_res = requests.post(
                upload_url,
                headers={
                    "Content-Length": str(file_size),
                    "X-Goog-Upload-Offset": "0",
                    "X-Goog-Upload-Command": "upload, finalize",
                },
                data=f,
                timeout=300,
            )
        upload_res.raise_for_status()
        file_info = upload_res.json().get("file", {})
        file_uri = file_info["uri"]
        file_name = file_info["name"]

        state = file_info.get("state", "PROCESSING")
        while state == "PROCESSING":
            time.sleep(5)
            check_res = requests.get(
                f"https://generativelanguage.googleapis.com/v1beta/{file_name}?key={api_key}",
                timeout=30,
            )
            check_res.raise_for_status()
            state = check_res.json().get("state", "FAILED")

        if state != "ACTIVE":
            raise RuntimeError(f"Gemini video processing failed: {state}")

        format_rules = (
            "This is a YouTube SHORTS video (3 minutes or shorter). Keep the title punchy, high-curiosity, "
            "and under 55 characters so it does not get cut off on mobile. Always include #Shorts in the hashtags."
            if video_format == "Shorts"
            else "This is a LONG-FORM YouTube gaming video (longer than 3 minutes). Write a high-CTR gaming title "
                 "(55-70 characters) highlighting the key challenge, clutch moment, or outcome, plus an engaging 2-3 sentence description."
        )

        prompt = f"""
        Watch and listen to this gaming video carefully. Identify the game being played, 
        key action moments, wins/fails, scores, or funny highlights.

        {format_rules}

        Return ONLY a valid JSON object with these exact keys:
        {{
          "title": "Highly clickable YouTube title (without hashtags inside the title unless natural)",
          "description": "Engaging YouTube description summarizing the gameplay",
          "hashtags": "#Gaming #Gameplay #YourRelevantTags"
        }}
        """

        gen_res = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}",
            json={
                "contents": [
                    {
                        "parts": [
                            {"file_data": {"mime_type": "video/mp4", "file_uri": file_uri}},
                            {"text": prompt},
                        ]
                    }
                ],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": 0.7,
                },
            },
            timeout=120,
        )
        gen_res.raise_for_status()
        raw_text = gen_res.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(raw_text)

    finally:
        if file_name:
            try:
                requests.delete(
                    f"https://generativelanguage.googleapis.com/v1beta/{file_name}?key={api_key}",
                    timeout=15,
                )
            except Exception:
                pass
        if os.path.exists(safe_temp_path):
            try:
                os.remove(safe_temp_path)
            except Exception:
                pass

    return {
        "duration_sec": round(duration_sec, 1),
        "category": video_format,
        "title": data.get("title", original_filename),
        "description": data.get("description", ""),
        "hashtags": data.get("hashtags", "#Gaming"),
    }
