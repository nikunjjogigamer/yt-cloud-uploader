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
        "prompt": "select_account consent",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"
