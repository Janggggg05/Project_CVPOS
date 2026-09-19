import streamlit as st
import subprocess
import sys
from pathlib import Path

from products import (
    load_products_from_db,
    load_storefront_product_ids,
    fetch_gallery_images,
    insert_product_db,
    update_product_db,
    delete_product_db,
)


MIN_GALLERY_PHOTOS = 10


# ---------- ธีมสีแดง-ขาว ----------
# หมายเหตุ: ไม่เรียก st.set_page_config() ที่นี่
# เพราะเรียกไว้ครั้งเดียวใน app.py แล้ว
st.markdown(
    """
    <style>
    .stApp {
        background-color: #ffffff;
    }

    .main-title {
        background-color: #d10000;
        color: #ffffff;
        padding: 18px 24px;
        border-radius: 10px;
        text-align: center;
        font-size: 30px;
        font-weight: 700;
        margin-bottom: 20px;
    }

    div[data-baseweb="input"] {
        border-radius: 8px !important;
    }

    .row-header {
        background-color: #d10000;
        color: #ffffff;
        padding: 8px 4px;
        border-radius: 6px;
        font-weight: 600;
        text-align: center;
    }

    .stButton > button {
        background-color: #d10000;
        color: #ffffff;
        border-radius: 8px;
        border: none;
        font-weight: 600;
    }

    .stButton > button:hover {
        background-color: #a30000;
        color: #ffffff;
    }

    button[kind="secondary"] {
        background-color: #ffffff !important;
        color: #d10000 !important;
        border: 1px solid #d10000 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------- ฟังก์ชันช่วย ----------

def code_exists(code, exclude_code=None):
    df = st.session_state.products

    mask = df["รหัสสินค้า"] == code

    if exclude_code is not None:
        mask &= df["รหัสสินค้า"] != exclude_code

    return mask.any()


def refresh_products():
    st.session_state.products = load_products_from_db()
    st.session_state.storefront_codes = load_storefront_product_ids()


# =========================================================
# ป็อปอัป: เพิ่มสินค้าใหม่
