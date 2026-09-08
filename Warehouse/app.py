import streamlit as st

from login import login, logout
from products import load_products_from_db


# =========================================================
# ตั้งค่าหน้าเว็บ
# =========================================================
st.set_page_config(
    page_title="V-POS",
    page_icon="📦",
    layout="wide",
)


# =========================================================
# ตรวจสอบสถานะ Login
# =========================================================
if "authenticated" not in st.session_state:
    st.session_state["authenticated"] = False

if "user_id" not in st.session_state:
    st.session_state["user_id"] = None


# =========================================================
# ยังไม่ได้ Login
# =========================================================
if not st.session_state["authenticated"]:
    login()
    st.stop()


# =========================================================
# Login แล้ว
# =========================================================
if "products" not in st.session_state:
    st.session_state.products = load_products_from_db()


# =========================================================
# Sidebar
# =========================================================
with st.sidebar:
    st.markdown("### V-POS")
    user_id = st.session_state["user_id"]
    if user_id == 1:
        username = st.secrets["admin1"]["username"]
    elif user_id == 2:
        username = st.secrets["admin2"]["username"]
    else:
        username = "ไม่ทราบชื่อผู้ใช้"
    st.write(f"ผู้ใช้งาน: {username}")

    st.divider()

    if st.button("ออกจากเว็บ", width="stretch"):
        logout()


# =========================================================
# Navigation
# =========================================================
pages = {
    "เมนู": [
        st.Page("home.py", title="สินค้าในคลัง", icon="📋"),
        st.Page("store.py", title="หน้าร้าน", icon="🏪"),
        st.Page("sales.py", title="ยอดขาย", icon="📊"),
    ]
}

pg = st.navigation(pages)
pg.run()
