import streamlit as st
import pandas as pd

# =========================================================
# ตั้งค่าหน้าเว็บ
# =========================================================

st.set_page_config(
    page_title="หน้าร้าน",
    page_icon="🏪",
    layout="wide",
)

# =========================================================
# ธีมสีเขียว-ขาว
# =========================================================

st.markdown(
    """
    <style>

    .stApp {
        background-color: #ffffff;
    }

    /* หัวข้อหลัก */
    .main-title {
        background-color: #008f5a;
        color: #ffffff;
        padding: 18px 24px;
        border-radius: 10px;
        text-align: center;
        font-size: 30px;
        font-weight: 700;
        margin-bottom: 20px;
    }

    /* การ์ดสรุป */
    .metric-card {
        background-color: #ffffff;
        border: 2px solid #008f5a;
        border-radius: 12px;
        padding: 18px;
        text-align: center;
        box-shadow: 0 2px 6px rgba(0, 143, 90, 0.15);
    }

    .metric-card h3 {
        color: #008f5a;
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

    /* หัวตาราง */
    .row-header {
        background-color: #008f5a;
        color: #ffffff;
        padding: 8px 4px;
        border-radius: 6px;
        font-weight: 600;
        text-align: center;
    }

    /* ปุ่ม */
    .stButton > button {
        background-color: #008f5a;
        color: #ffffff;
        border-radius: 8px;
        border: none;
        font-weight: 600;
    }

    .stButton > button:hover {
        background-color: #006b43;
        color: #ffffff;
    }

    </style>
    """,
    unsafe_allow_html=True,
)

# =========================================================
# ข้อมูลตัวอย่าง
# =========================================================
# ภายหลังส่วนนี้จะเปลี่ยนไปดึงจาก MySQL

if "products" not in st.session_state:

    st.session_state.products = pd.DataFrame(
        [
            {
                "รหัสสินค้า": "P001",
                "รูปภาพ": "https://via.placeholder.com/80x80.png?text=P001",
                "ชื่อสินค้า": "เสื้อยืดสีขาว",
                "รายละเอียด": "เสื้อยืดคอกลม ผ้าคอตตอน 100%",
                "จำนวนในคลัง": 120,
                "จำนวนวางขายหน้าร้าน": 30,
                "ขายออกไปแล้ว": 45,
                "ราคาขาย": 199,
            },
            {
                "รหัสสินค้า": "P002",
                "รูปภาพ": "https://via.placeholder.com/80x80.png?text=P002",
                "ชื่อสินค้า": "กางเกงยีนส์",
                "รายละเอียด": "กางเกงยีนส์ทรงขาตรง สีน้ำเงินเข้ม",
                "จำนวนในคลัง": 80,
                "จำนวนวางขายหน้าร้าน": 20,
                "ขายออกไปแล้ว": 33,
                "ราคาขาย": 399,
            },
            {
                "รหัสสินค้า": "P003",
                "รูปภาพ": "https://via.placeholder.com/80x80.png?text=P003",
                "ชื่อสินค้า": "หมวกแก๊ป",
                "รายละเอียด": "หมวกแก๊ปปรับขนาดได้ สีแดง",
                "จำนวนในคลัง": 60,
                "จำนวนวางขายหน้าร้าน": 15,
                "ขายออกไปแล้ว": 12,
                "ราคาขาย": 159,
            },
            {
                "รหัสสินค้า": "P004",
                "รูปภาพ": "https://via.placeholder.com/80x80.png?text=P004",
                "ชื่อสินค้า": "กระเป๋าผ้า",
                "รายละเอียด": "กระเป๋าผ้าแคนวาส",
                "จำนวนในคลัง": 45,
                "จำนวนวางขายหน้าร้าน": 10,
                "ขายออกไปแล้ว": 20,
                "ราคาขาย": 249,
            },
        ]
    )

df = st.session_state.products.copy()

# =========================================================
# หัวข้อ
# =========================================================

st.markdown(
    '<div class="main-title">🏪 ระบบหน้าร้าน</div>',
    unsafe_allow_html=True,
)

# =========================================================
# การ์ดสรุป
# =========================================================

total_products = len(df)

total_display = int(
    df["จำนวนวางขายหน้าร้าน"].sum()
) if not df.empty else 0

total_sales = int(
    (df["ราคาขาย"] * df["ขายออกไปแล้ว"]).sum()
) if not df.empty else 0

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown(
        f"""
        <div class="metric-card">
            <h3>สินค้าในหน้าร้าน</h3>
            <p>{total_products:,}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col2:
    st.markdown(
        f"""
        <div class="metric-card">
            <h3>จำนวนสินค้าพร้อมขาย</h3>
            <p>{total_display:,}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col3:
    st.markdown(
        f"""
        <div class="metric-card">
            <h3>ยอดขายรวม</h3>
            <p>฿{total_sales:,.2f}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.write("")

# =========================================================
# ค้นหา
# =========================================================

search_term = st.text_input(
    "🔍 ค้นหาสินค้า",
    placeholder="ค้นหาด้วยรหัสสินค้า หรือชื่อสินค้า..."
)

if search_term:

    mask = (
        df["รหัสสินค้า"].str.contains(
            search_term,
            case=False,
            na=False
        )
        |
        df["ชื่อสินค้า"].str.contains(
            search_term,
            case=False,
            na=False
        )
    )

    filtered_df = df[mask]

else:

    filtered_df = df

st.write("")

# =========================================================
# ตารางสินค้า
# =========================================================

col_widths = [
    0.5,   # ลำดับ
    1,     # รูป
    1,     # รหัส
    2.5,   # สินค้า
    1,     # ราคา
    1.2,   # จำนวน
    1.2,   # ขายแล้ว
    1.2,   # ยอดขาย
]

headers = [
    "ลำดับ",
    "รูป",
    "รหัส",
    "สินค้า",
    "ราคาขาย",
    "หน้าร้าน",
    "ขายแล้ว",
    "ยอดขาย",
]

header_cols = st.columns(col_widths)

for c, h in zip(header_cols, headers):

    c.markdown(
        f'<div class="row-header">{h}</div>',
        unsafe_allow_html=True,
    )

# =========================================================
# แสดงข้อมูล
# =========================================================

if filtered_df.empty:

    st.info("ไม่พบสินค้าที่ตรงกับคำค้นหา")

else:

    for display_idx, (_, row) in enumerate(
        filtered_df.reset_index(drop=True).iterrows(),
        start=1
    ):

        cols = st.columns(col_widths)

        # ลำดับ
        cols[0].write(display_idx)

        # รูปภาพ
        with cols[1]:

            if row["รูปภาพ"] is not None:
                st.image(
                    row["รูปภาพ"],
                    width=60
                )

        # รหัส
        cols[2].write(
            row["รหัสสินค้า"]
        )

        # ชื่อสินค้า
        cols[3].write(
            row["ชื่อสินค้า"]
        )

        # ราคาขาย
        cols[4].write(
            f"฿{row['ราคาขาย']:,.2f}"
        )

        # จำนวนหน้าร้าน
        cols[5].write(
            int(row["จำนวนวางขายหน้าร้าน"])
        )

        # ขายแล้ว
        cols[6].write(
            int(row["ขายออกไปแล้ว"])
        )

        # ยอดขาย
        sales_amount = (
            row["ราคาขาย"]
            * row["ขายออกไปแล้ว"]
        )

        cols[7].write(
            f"฿{sales_amount:,.2f}"
        )
