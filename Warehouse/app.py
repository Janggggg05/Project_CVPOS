import streamlit as st

st.set_page_config(
    page_title="ระบบจัดการสินค้า",
    page_icon="📦",
    layout="wide",
)

pages = {
    "เมนู": [
        st.Page("home.py", title="สินค้าในคลัง", icon="📋"),
        st.Page("store.py", title="หน้าร้าน", icon="🏪"),
        st.Page("sales.py", title="ยอดขาย", icon="📊"),
    ]
}

pg = st.navigation(pages)

pg.run()
