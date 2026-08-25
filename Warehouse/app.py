import streamlit as st
from streamlit_cookies_manager import EncryptedCookieManager

from login import login, logout


# -----------------------------
# Cookie
# -----------------------------

cookies = EncryptedCookieManager(
    prefix="catbox_",
    password=st.secrets["cookie_password"]
)

if not cookies.ready():
    st.stop()


# -----------------------------
# Session
# -----------------------------

if "authenticated" not in st.session_state:
    st.session_state["authenticated"] = False


# -----------------------------
# ตรวจ Remember me
# -----------------------------

if not st.session_state["authenticated"]:

    if "user_id" in cookies:
        st.session_state["authenticated"] = True
        st.session_state["user_id"] = int(cookies["user_id"])


# -----------------------------
# Login
# -----------------------------

if not st.session_state["authenticated"]:
    login(cookies)
    st.stop()


# -----------------------------
# App หลัก
# -----------------------------

st.title("CATBOX")

st.write(
    f"Logged in as user ID: "
    f"{st.session_state['user_id']}"
)


# -----------------------------
# Logout
# -----------------------------

if st.button("Logout"):
    logout(cookies)