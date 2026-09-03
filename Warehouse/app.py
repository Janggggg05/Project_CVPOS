import streamlit as st

from products import load_products_from_db

# ---------- ตั้งค่าหน้าเว็บ ----------
st.set_page_config(
    page_title="ระบบจัดการสินค้า",
    page_icon="📦",
    layout="wide",
)

# ---------- แถบด้านข้างใช้ดึงหน้า ----------
if "products" not in st.session_state:
    st.session_state.products = load_products_from_db()
pages = {
    "เมนู": [
        st.Page("home.py", title="สินค้าในคลัง", icon="📋"),
        st.Page("store.py", title="หน้าร้าน", icon="🏪"),
        st.Page("sales.py", title="ยอดขาย", icon="📊"),
    ]
}

pg = st.navigation(pages)

pg.run()
