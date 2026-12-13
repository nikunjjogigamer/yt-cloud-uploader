    if "drive" not in saved:
        st.info("Step 1 of 2: Connect Google Drive to access your `YT_Incoming` folder.")
        drive_url = get_auth_url(redirect_uri, "drive")
        st.markdown(
            f'<a href="{drive_url}" target="_top" style="display:inline-block;padding:0.5rem 1rem;'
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
            f'<a href="{yt_url}" target="_top" style="display:inline-block;padding:0.5rem 1rem;'
            f'background-color:#ff4b4b;color:white;text-decoration:none;border-radius:0.5rem;font-weight:600;">'
            f'2. Connect YouTube Channel</a>',
            unsafe_allow_html=True,
        )
        st.stop()
