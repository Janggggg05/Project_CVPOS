import bcrypt
import streamlit as st


def login(cookies):
    st.markdown(
        "<h1 style='text-align: center;'>Welcome to CATBOX!</h1>",
        unsafe_allow_html=True
    )

    col1, col2, col3 = st.columns([10, 5, 10])

    with col2:
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        login_bt = st.button("Login", width="stretch")
        remem_user = st.checkbox("Remember me")

    if login_bt:
        user_id = verify_login(username, password)

        if user_id:
            if remem_user:
                cookies["user_id"] = str(user_id)
                cookies.save()

            st.session_state["authenticated"] = True
            st.session_state["user_id"] = user_id
            st.rerun()

        else:
            st.error("Login failed")


def verify_login(username, password):
    admins = {
        st.secrets["admin1"]["username"]: (
            1,
            st.secrets["admin1"]["password_hash"]
        ),
        st.secrets["admin2"]["username"]: (
            2,
            st.secrets["admin2"]["password_hash"]
        ),
    }

    if username in admins:
        user_id, hashed = admins[username]

        if bcrypt.checkpw(
            password.encode(),
            hashed.encode()
        ):
            return user_id

    return None


def logout(cookies):
    cookies.pop("user_id", None)
    cookies.save()

    st.session_state["authenticated"] = False
    st.session_state.pop("user_id", None)

    st.rerun()