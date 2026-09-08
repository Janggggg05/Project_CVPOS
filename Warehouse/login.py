import bcrypt
import streamlit as st


def login():
    st.markdown(
        "<h1 style='text-align: center;'>Welcome to V-POS!</h1>",
        unsafe_allow_html=True
    )

    col1, col2, col3 = st.columns([10, 5, 10])

    with col2:
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        login_bt = st.button("Login", width="stretch")

    if login_bt:
        user_id = verify_login(username, password)

        if user_id is not None:
            st.session_state["authenticated"] = True
            st.session_state["user_id"] = user_id
            st.session_state["username"] = username
            st.rerun()
        else:
            st.error("Login failed")


def verify_login(username: str, password: str):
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

    # ไม่มี username นี้
    if username not in admins:
        return None

    user_id, hashed = admins[username]

    # ป้องกัน None / ช่องว่างจาก secrets.toml
    hashed = str(hashed).strip()

    # ถ้า hash ถูกเก็บมาเป็น "b'...'" ให้เอา b' ' ออก
    if hashed.startswith("b'") and hashed.endswith("'"):
        hashed = hashed[2:-1]

    elif hashed.startswith('b"') and hashed.endswith('"'):
        hashed = hashed[2:-1]

    try:
        password_bytes = password.encode("utf-8")
        hashed_bytes = hashed.encode("utf-8")

        if bcrypt.checkpw(password_bytes, hashed_bytes):
            return user_id

    except (ValueError, TypeError) as e:
        print(
            f"[verify_login] Invalid bcrypt hash "
            f"for user '{username}': {e}"
        )

    return None


def logout():
    st.session_state["authenticated"] = False
    st.session_state.pop("user_id", None)
    st.session_state.pop("username", None)
    st.session_state.pop("products", None)

    st.rerun()
