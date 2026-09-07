import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from io import BytesIO
import os

from products import load_products_from_db

# =========================================================
# ตั้งค่าฟอนต์ไทยสำหรับ matplotlib
# =========================================================
FONT_PATH = os.path.join(
    os.path.dirname(__file__),
    "font",
    "2.3.2 THSarabunNew.ttf"
)

thai_font = None

if os.path.exists(FONT_PATH):
    # ลงทะเบียนฟอนต์กับ matplotlib ก่อน ไม่งั้นจะยังหาไม่เจอ
    fm.fontManager.addfont(FONT_PATH)
    thai_font_name = fm.FontProperties(fname=FONT_PATH).get_name()

    # ตั้งเป็นฟอนต์ default ของกราฟทั้งหมด
    plt.rcParams["font.family"] = thai_font_name
    plt.rcParams["axes.unicode_minus"] = False

    # เก็บ FontProperties ไว้ใช้ระบุแบบเจาะจงจุดด้วย (กันบางเวอร์ชันของ
    # matplotlib ไม่หยิบ rcParams ไปใช้กับ title/label อัตโนมัติ)
    thai_font = fm.FontProperties(fname=FONT_PATH)
else:
    st.warning(
        f"ไม่พบไฟล์ฟอนต์ที่ {FONT_PATH} — กราฟภาษาไทยอาจแสดงเป็นสี่เหลี่ยม "
        "กรุณาตรวจสอบว่าวางไฟล์ฟอนต์ไว้ในโฟลเดอร์ font/ ถูกต้อง"
    )

# =========================================================
# ธีมสีเหลือง-ขาว
# =========================================================
# หมายเหตุ: ไม่เรียก st.set_page_config() ที่นี่ เพราะเรียกไว้ครั้งเดียวใน app.py แล้ว

st.markdown(
    """
    <style>

    .stApp {
        background-color: #ffffff;
    }

    /* หัวข้อหลัก */
    .main-title {
        background-color: #f2c300;
        color: #000000;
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
        border: 2px solid #f2c300;
        border-radius: 12px;
        padding: 18px;
        text-align: center;
        box-shadow: 0 2px 6px rgba(242, 195, 0, 0.15);
    }

    .metric-card h3 {
        color: #b38b00;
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
        background-color: #f2c300;
        color: #000000;
        padding: 8px 4px;
        border-radius: 6px;
        font-weight: 600;
        text-align: center;
    }

    /* โพเดียม */
    .podium-card {
        background-color: #ffffff;
        border: 2px solid #f2c300;
        border-radius: 14px;
        padding: 20px;
        text-align: center;
        min-height: 180px;
    }

    .podium-rank {
        font-size: 42px;
        font-weight: 800;
    }

    .podium-name {
        font-size: 20px;
        font-weight: 700;
        margin-top: 8px;
    }

    .podium-value {
        font-size: 16px;
        margin-top: 8px;
    }

    /* ปุ่ม */
    .stButton > button {
        background-color: #f2c300;
        color: #000000;
        border-radius: 8px;
        border: none;
        font-weight: 700;
    }

    .stButton > button:hover {
        background-color: #d9ad00;
        color: #000000;
    }

    </style>
    """,
    unsafe_allow_html=True,
)

# =========================================================
# ตัวสร้างไฟล์ดาวน์โหลด (แคชไว้ ไม่ต้องสร้างใหม่ทุก rerun)
# =========================================================

@st.cache_data(show_spinner=False)
def _ranking_to_csv_bytes(ranking_df: pd.DataFrame) -> bytes:
    return ranking_df.to_csv(index=False).encode("utf-8-sig")


@st.cache_data(show_spinner=False)
def _report_to_excel_bytes(
    ranking_df: pd.DataFrame,
    top3: pd.DataFrame,
) -> bytes:
    excel_buffer = BytesIO()

    with pd.ExcelWriter(
        excel_buffer,
        engine="openpyxl"
    ) as writer:

        ranking_df.to_excel(
            writer,
            index=False,
            sheet_name="รายงานยอดขาย"
        )

        top3.to_excel(
            writer,
            index=False,
            sheet_name="Top 3"
        )

    return excel_buffer.getvalue()


# =========================================================
# ข้อมูลยอดขาย
# =========================================================
@st.fragment
def render_sales_page():

    # หมายเหตุ: ดึงมาจาก st.session_state.products (ข้อมูลชุดเดียวกับหน้าคลัง/หน้าร้าน)
    # แทนข้อมูลตัวอย่างแยกต่างหากแบบเดิม เพื่อให้ตัวเลข "ขายออกไปแล้ว" ตรงกันทุกหน้า
    #
    # หมายเหตุสำคัญ: ต้อง guard ไว้เผื่อผู้ใช้เข้าหน้านี้เป็นหน้าแรก
    # (ไม่เคยผ่านหน้าคลัง/หน้าร้านที่โหลด session_state.products ไว้ก่อน)
    # ไม่งั้นจะพังทันทีด้วย AttributeError/KeyError
    #
    # 1 แถว = สินค้าหนึ่งรายการที่ขาย
    # =========================================================

    if "products" not in st.session_state:
        st.session_state.products = load_products_from_db()

    products_df = st.session_state.products

    sales_data = products_df[
        ["รหัสสินค้า", "ชื่อสินค้า", "ราคาขาย", "ขายออกไปแล้ว"]
    ].rename(columns={"ขายออกไปแล้ว": "จำนวนขาย"}).copy()

    # =========================================================
    # คำนวณยอดขาย
    # =========================================================

    sales_data["ยอดขาย"] = (
        sales_data["ราคาขาย"]
        * sales_data["จำนวนขาย"]
    )

    # เรียงจากยอดขายสูงสุด
    ranking_df = sales_data.sort_values(
        "ยอดขาย",
        ascending=False
    ).reset_index(drop=True)

    # =========================================================
    # หัวข้อ
    # =========================================================

    st.markdown(
        '<div class="main-title">📊 รายงานยอดขาย</div>',
        unsafe_allow_html=True,
    )

    # =========================================================
    # การ์ดสรุป
    # =========================================================

    total_sales = int(
        sales_data["ยอดขาย"].sum()
    ) if not sales_data.empty else 0

    total_items = int(
        sales_data["จำนวนขาย"].sum()
    ) if not sales_data.empty else 0

    total_products = len(
        sales_data
    )

    average_sales = (
        total_sales / total_products
        if total_products > 0
        else 0
    )

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.markdown(
            f"""<div class="metric-card">
<h3>ยอดขายรวม</h3>
<p>฿{total_sales:,.2f}</p>
</div>""",
            unsafe_allow_html=True,
        )

    with col2:
        st.markdown(
            f"""<div class="metric-card">
<h3>จำนวนสินค้าที่ขาย</h3>
<p>{total_items:,}</p>
</div>""",
            unsafe_allow_html=True,
        )

    with col3:
        st.markdown(
            f"""<div class="metric-card">
<h3>จำนวนสินค้าที่ขายได้</h3>
<p>{total_products:,}</p>
</div>""",
            unsafe_allow_html=True,
        )

    with col4:
        st.markdown(
            f"""<div class="metric-card">
<h3>ยอดขายเฉลี่ย / สินค้า</h3>
<p>฿{average_sales:,.2f}</p>
</div>""",
            unsafe_allow_html=True,
        )

    st.write("")

    if sales_data.empty:
        st.info("ยังไม่มีข้อมูลสินค้าให้แสดงยอดขาย")
        st.stop()

    # =========================================================
    # TOP 3
    # =========================================================

    st.subheader("🏆 สินค้าขายดีอันดับ 1–3")

    top3 = ranking_df.head(3)

    # จัดลำดับการแสดงผลให้เป็น
    # อันดับ 2 | อันดับ 1 | อันดับ 3
    podium_order = [1, 0, 2]

    podium_cols = st.columns(3)

    medals = ["🥇", "🥈", "🥉"]

    for col, index in zip(
        podium_cols,
        podium_order
    ):

        if index >= len(top3):
            continue

        row = top3.iloc[index]

        rank = index + 1

        with col:

            # หมายเหตุ: ห้ามเยื้อง (indent) บรรทัดใดๆ ในสตริง HTML นี้
            # เพราะ Markdown จะตีความบรรทัดที่ขึ้นต้นด้วยช่องว่าง >=4 ตัว
            # ว่าเป็น code block แล้วแสดงแท็ก HTML ดิบๆ แทนที่จะ render
            st.markdown(
                f"""<div class="podium-card">
<div class="podium-rank">{medals[rank - 1]}</div>
<div class="podium-name">{row["ชื่อสินค้า"]}</div>
<div>รหัส {row["รหัสสินค้า"]}</div>
<div class="podium-value">ขายได้ {int(row["จำนวนขาย"]):,} ชิ้น</div>
<div class="podium-value">ยอดขาย ฿{row["ยอดขาย"]:,.2f}</div>
</div>""",
                unsafe_allow_html=True,
            )

    st.write("")

    # =========================================================
    # ตัวกรอง
    # =========================================================

    st.subheader("🔎 เปรียบเทียบสินค้า")

    filter_col1, filter_col2 = st.columns(2)

    with filter_col1:

        selected_products = st.multiselect(
            "เลือกสินค้าเพื่อเปรียบเทียบ",
            options=sales_data["ชื่อสินค้า"].tolist(),
            default=sales_data["ชื่อสินค้า"].tolist(),
        )

    with filter_col2:

        compare_by = st.selectbox(
            "เปรียบเทียบตาม",
            [
                "ยอดขาย",
                "จำนวนขาย",
                "ราคาขาย",
            ],
        )

    compare_df = sales_data[
        sales_data["ชื่อสินค้า"].isin(selected_products)
    ].copy()

    # =========================================================
    # กราฟเปรียบเทียบ
    # =========================================================

    if not compare_df.empty:

        st.subheader("📈 กราฟเปรียบเทียบ")

        fig, ax = plt.subplots(
            figsize=(10, 5)
        )

        ax.bar(
            compare_df["ชื่อสินค้า"],
            compare_df[compare_by],
        )

        # ระบุ fontproperties ตรงๆ ในจุดที่มีข้อความไทย
        # (กันไว้เผื่อ rcParams ไม่ถูกหยิบไปใช้ในบาง backend/เวอร์ชัน)
        ax.set_title(
            f"เปรียบเทียบสินค้า : {compare_by}",
            fontproperties=thai_font,
        )

        ax.set_ylabel(
            compare_by,
            fontproperties=thai_font,
        )

        ax.set_xticklabels(
            compare_df["ชื่อสินค้า"],
            rotation=30,
            ha="right",
            fontproperties=thai_font,
        )

        plt.tight_layout()

        st.pyplot(fig)

    else:

        st.info(
            "กรุณาเลือกสินค้าอย่างน้อย 1 รายการ"
        )

    # =========================================================
    # ตารางรายละเอียด
    # =========================================================

    st.subheader("📋 รายละเอียดการขาย")

    display_df = compare_df[
        [
            "รหัสสินค้า",
            "ชื่อสินค้า",
            "ราคาขาย",
            "จำนวนขาย",
            "ยอดขาย",
        ]
    ].copy()

    display_df["ราคาขาย"] = display_df[
        "ราคาขาย"
    ].apply(
        lambda x: f"฿{x:,.2f}"
    )

    display_df["ยอดขาย"] = display_df[
        "ยอดขาย"
    ].apply(
        lambda x: f"฿{x:,.2f}"
    )

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
    )

    # =========================================================
    # อันดับสินค้าทั้งหมด
    # =========================================================

    st.subheader("🏅 อันดับสินค้าตามยอดขาย")

    ranking_display = ranking_df[
        [
            "รหัสสินค้า",
            "ชื่อสินค้า",
            "ราคาขาย",
            "จำนวนขาย",
            "ยอดขาย",
        ]
    ].copy()

    ranking_display.insert(
        0,
        "อันดับ",
        range(
            1,
            len(ranking_display) + 1
        )
    )

    ranking_display["ราคาขาย"] = ranking_display[
        "ราคาขาย"
    ].apply(
        lambda x: f"฿{x:,.2f}"
    )

    ranking_display["ยอดขาย"] = ranking_display[
        "ยอดขาย"
    ].apply(
        lambda x: f"฿{x:,.2f}"
    )

    st.dataframe(
        ranking_display,
        use_container_width=True,
        hide_index=True,
    )

    # =========================================================
    # ดาวน์โหลดรายงาน
    # =========================================================

    st.markdown("---")

    st.subheader("📄 ดาวน์โหลดรายงาน")

    st.write(
        "สามารถดาวน์โหลดข้อมูลยอดขายเพื่อนำไปอ่าน วิเคราะห์ "
        "หรือจัดทำเอกสารต่อได้"
    )

    # หมายเหตุ: ใช้ st.cache_data เพื่อไม่ให้สร้างไฟล์ CSV/Excel ใหม่
    # ทุกครั้งที่ fragment rerun (เช่น ผู้ใช้แค่เปลี่ยนตัวกรองด้านบน)
    # ทั้งที่ CSV/Excel นี้สร้างจาก ranking_df/top3 ซึ่งไม่ได้แปรผัน
    # ตามตัวกรองเลย — cache ตาม content ของ dataframe แทน
    csv_data = _ranking_to_csv_bytes(ranking_df)
    excel_data = _report_to_excel_bytes(ranking_df, top3)

    download_col1, download_col2 = st.columns(2)

    with download_col1:

        st.download_button(
            label="📥 ดาวน์โหลด CSV",
            data=csv_data,
            file_name="sales_report.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with download_col2:

        st.download_button(
            label="📊 ดาวน์โหลด Excel",
            data=excel_data,
            file_name="sales_report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )


render_sales_page()
