import streamlit as st
import pandas as pd

# ---------- ตั้งค่าหน้าเว็บ ----------
st.set_page_config(
    page_title="ระบบจัดการสต็อกสินค้า",
    page_icon="📦",
    layout="wide",
)

# ---------- ธีมสีแดง-ขาว (CSS) ----------
st.markdown(
    """
    <style>
    /* พื้นหลังหลัก */
    .stApp {
        background-color: #ffffff;
    }

    /* หัวข้อใหญ่ */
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

    /* การ์ดตัวเลขสรุป */
    .metric-card {
        background-color: #ffffff;
        border: 2px solid #d10000;
        border-radius: 12px;
        padding: 18px;
        text-align: center;
        box-shadow: 0 2px 6px rgba(209, 0, 0, 0.15);
    }
    .metric-card h3 {
        color: #d10000;
        margin: 0 0 8px 0;
        font-size: 16px;
        font-weight: 600;
    }
    .metric-card p {
        color: #000000;
        margin: 0;
        font-size: 28px;
        font-weight: 800;
    }

    /* ช่องค้นหา */
    div[data-baseweb="input"] {
        border-radius: 8px !important;
    }

    /* หัวตาราง */
    thead tr th {
        background-color: #d10000 !important;
        color: #ffffff !important;
    }

    /* ปุ่ม */
    .stButton>button {
        background-color: #d10000;
        color: #ffffff;
        border-radius: 8px;
        border: none;
        font-weight: 600;
    }
    .stButton>button:hover {
        background-color: #a30000;
        color: #ffffff;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------- ข้อมูลตัวอย่างสินค้า (แก้ไข/เชื่อมต่อฐานข้อมูลจริงภายหลังได้) ----------
if "products" not in st.session_state:
    st.session_state.products = pd.DataFrame(
        [
            {
                "รหัสสินค้า": "P001",
                "รูปภาพ": "https://via.placeholder.com/60x60.png?text=P001",
                "ชื่อสินค้า": "เสื้อยืดสีขาว",
                "รายละเอียด": "เสื้อยืดคอกลม ผ้าคอตตอน 100%",
                "จำนวนในคลัง": 120,
                "จำนวนวางขายหน้าร้าน": 30,
                "ขายออกไปแล้ว": 45,
            },
            {
                "รหัสสินค้า": "P002",
                "รูปภาพ": "https://via.placeholder.com/60x60.png?text=P002",
                "ชื่อสินค้า": "กางเกงยีนส์",
                "รายละเอียด": "กางเกงยีนส์ทรงขาตรง สีน้ำเงินเข้ม",
                "จำนวนในคลัง": 80,
                "จำนวนวางขายหน้าร้าน": 20,
                "ขายออกไปแล้ว": 33,
            },
            {
                "รหัสสินค้า": "P003",
                "รูปภาพ": "https://via.placeholder.com/60x60.png?text=P003",
                "ชื่อสินค้า": "หมวกแก๊ป",
                "รายละเอียด": "หมวกแก๊ปปรับขนาดได้ สีแดง",
                "จำนวนในคลัง": 60,
                "จำนวนวางขายหน้าร้าน": 15,
                "ขายออกไปแล้ว": 12,
            },
        ]
    )

df = st.session_state.products

# ---------- หัวข้อหลัก ----------
st.markdown('<div class="main-title">📦 ระบบจัดการสต็อกสินค้า</div>', unsafe_allow_html=True)

# ---------- การ์ดสรุปตัวเลข ----------
total_in_stock = int(df["จำนวนในคลัง"].sum())
total_on_display = int(df["จำนวนวางขายหน้าร้าน"].sum())
total_sold = int(df["ขายออกไปแล้ว"].sum())

col1, col2, col3 = st.columns(3)
with col1:
    st.markdown(
        f'<div class="metric-card"><h3>จำนวนสินค้าในคลัง</h3><p>{total_in_stock:,}</p></div>',
        unsafe_allow_html=True,
    )
with col2:
    st.markdown(
        f'<div class="metric-card"><h3>วางขายหน้าร้าน</h3><p>{total_on_display:,}</p></div>',
        unsafe_allow_html=True,
    )
with col3:
    st.markdown(
        f'<div class="metric-card"><h3>ขายออกไปแล้ว</h3><p>{total_sold:,}</p></div>',
        unsafe_allow_html=True,
    )

st.write("")

# ---------- ช่องค้นหาสินค้า ----------
search_term = st.text_input("🔍 ค้นหาสินค้า (รหัส, ชื่อ หรือ รายละเอียด)", "")

if search_term:
    mask = (
        df["รหัสสินค้า"].str.contains(search_term, case=False, na=False)
        | df["ชื่อสินค้า"].str.contains(search_term, case=False, na=False)
        | df["รายละเอียด"].str.contains(search_term, case=False, na=False)
    )
    filtered_df = df[mask]
else:
    filtered_df = df

st.write("")

# ---------- ตารางสต็อกสินค้า ----------
display_df = filtered_df.reset_index(drop=True)
display_df.insert(0, "ลำดับ", display_df.index + 1)

st.data_editor(
    display_df,
    column_config={
        "รูปภาพ": st.column_config.ImageColumn("รูปภาพ", width="small"),
        "ลำดับ": st.column_config.NumberColumn("ลำดับ", width="small"),
        "รหัสสินค้า": st.column_config.TextColumn("รหัสสินค้า", width="small"),
        "ชื่อสินค้า": st.column_config.TextColumn("ชื่อสินค้า", width="medium"),
        "รายละเอียด": st.column_config.TextColumn("รายละเอียด", width="large"),
        "จำนวนในคลัง": st.column_config.NumberColumn("จำนวนในคลัง", width="small"),
        "จำนวนวางขายหน้าร้าน": st.column_config.NumberColumn("วางขายหน้าร้าน", width="small"),
        "ขายออกไปแล้ว": st.column_config.NumberColumn("ขายออกไปแล้ว", width="small"),
    },
    hide_index=True,
    use_container_width=True,
    disabled=True,
)

if filtered_df.empty:
    st.info("ไม่พบสินค้าที่ตรงกับคำค้นหา")
