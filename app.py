    if "drive" not in saved:
        st.info("Step 1 of 2: Connect Google Drive to access your `YT_Incoming` folder.")
        st.link_button("1. Connect Google Drive", get_auth_url(redirect_uri, "drive"), type="primary")
        st.stop()

    if "youtube" not in saved:
        st.success("Google Drive connected!")
        st.info("Step 2 of 2: Connect YouTube so the app can upload and schedule your videos.")
        st.link_button("2. Connect YouTube Channel", get_auth_url(redirect_uri, "youtube"), type="primary")
        st.stop()
