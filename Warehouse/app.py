import streamlit as st
from streamlit_cookies_manager import EncryptedCookieManager

from login import login, logout
from products import load_products_from_db


st.set_page_config(
    page_title="ระบบจัดการสินค้า",
    page_icon="📦",
    layout="wide",
)


cookies = EncryptedCookieManager(
    prefix="catbox_",
    password=st.secrets["cookie_password"],
)

if not cookies.ready():
    st.stop()


# =========================
# ตรวจสอบ Login
# =========================
if "authenticated" not in st.session_state:
    st.session_state["authenticated"] = False

if "user_id" not in st.session_state:
    st.session_state["user_id"] = None


# Remember me
if not st.session_state["authenticated"] and cookies.get("user_id"):
    try:
        st.session_state["user_id"] = int(cookies["user_id"])
        st.session_state["authenticated"] = True
    except (ValueError, TypeError):
        cookies.pop("user_id", None)
        cookies.save()


# =========================
# ยังไม่ได้ Login
# =========================
if not st.session_state["authenticated"]:
    login(cookies)
    st.stop()


# =========================
# Login แล้ว
# =========================
if "products" not in st.session_state:
    st.session_state.products = load_products_from_db()


# =========================
# Sidebar
# =========================
with st.sidebar:
    st.write(f"ผู้ใช้งาน: Admin {st.session_state['user_id']}")

    if st.button("ออกจากระบบ", width="stretch"):
        logout(cookies)


# =========================
# Navigation
# =========================
pages = {
    "เมนู": [
        st.Page("home.py", title="สินค้าในคลัง", icon="📋"),
        st.Page("store.py", title="หน้าร้าน", icon="🏪"),
        st.Page("sales.py", title="ยอดขาย", icon="📊"),
    ]
}

pg = st.navigation(pages)
pg.run()
