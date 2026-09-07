import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from io import BytesIO
import os

# =========================================================
# ตั้งค่าฟอนต์ไทยสำหรับ matplotlib
# =========================================================
FONT_PATH = os.path.join(
    os.path.dirname(__file__),
    "font",
    "2.3.2 THSarabunNew.ttf"
)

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
        box-sizing: border-box;
    }

    /* อันดับ 1 สูงสุดและอยู่ตรงกลาง */
    .podium-card.rank-1 {
        min-height: 280px;
        margin-top: 0;
        padding-top: 28px;
    }

    /* อันดับ 2 อยู่ซ้าย */
    .podium-card.rank-2 {
        min-height: 240px;
        margin-top: 40px;
    }

    /* อันดับ 3 อยู่ขวา */
    .podium-card.rank-3 {
        min-height: 210px;
        margin-top: 70px;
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

    .podium-code {
        margin-top: 4px;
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
# ข้อมูลยอดขาย
# =========================================================
@st.fragment
def render_sales_page():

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

    # เรียงสินค้าขายดีจากจำนวนชิ้นที่ขายก่อน
    # ถ้าจำนวนชิ้นเท่ากัน ใช้ยอดขายเป็นตัวตัดสิน
    ranking_df = sales_data.sort_values(
        ["จำนวนขาย", "ยอดขาย"],
        ascending=[False, False],
        kind="stable",
    ).reset_index(drop=True)

    # อันดับจริง ใช้ competition ranking
    # เช่น 10, 10, 5 จะเป็น 1, 1, 3
    ranking_df["อันดับจริง"] = (
        ranking_df["จำนวนขาย"]
        .rank(method="min", ascending=False)
        .astype(int)
    )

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

    # จำนวนชนิดสินค้าที่ "ขายออกจริง"
    # ไม่ใช่จำนวนสินค้าทั้งหมดในคลัง
    sold_products = sales_data[sales_data["จำนวนขาย"] > 0]

    total_products = len(sold_products)

    average_sales = (
        sold_products["ยอดขาย"].sum() / total_products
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

    # จัดอันดับเฉพาะสินค้าที่ขายออกจริง
    # ถ้ายังไม่มีการขาย จะไม่เอาสินค้า 0 ชิ้นมาจัดอันดับมั่ว ๆ
    sold_ranking = ranking_df[ranking_df["จำนวนขาย"] > 0].copy()
    top3 = sold_ranking.head(3)

    if top3.empty:
        st.info("ยังไม่มีข้อมูลการขาย จึงยังจัดอันดับ Top 3 ไม่ได้")
    else:
        # โพเดียม: อันดับ 2 | อันดับ 1 | อันดับ 3
        podium_order = [1, 0, 2]
        medals = ["🥇", "🥈", "🥉"]

        podium_cols = st.columns(3)

        for col, index in zip(podium_cols, podium_order):
            if index >= len(top3):
                continue

            row = top3.iloc[index]

            with col:
                st.markdown(
                    f"""<div class="podium-card rank-{index + 1}">
<div class="podium-rank">{medals[index]}</div>
<div class="podium-name">{row["ชื่อสินค้า"]}</div>
<div class="podium-code">รหัส {row["รหัสสินค้า"]}</div>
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
        ranking_df["อันดับจริง"].tolist()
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

    # ---------- CSV ----------

    export_ranking_df = ranking_df.drop(
        columns=["อันดับจริง"],
        errors="ignore"
    )

    csv_data = export_ranking_df.to_csv(
        index=False
    ).encode("utf-8-sig")

    # ---------- Excel ----------

    excel_buffer = BytesIO()

    with pd.ExcelWriter(
        excel_buffer,
        engine="openpyxl"
    ) as writer:

        export_ranking_df.to_excel(
            writer,
            index=False,
            sheet_name="รายงานยอดขาย"
        )

        top3.drop(
            columns=["อันดับจริง"],
            errors="ignore"
        ).to_excel(
            writer,
            index=False,
            sheet_name="Top 3"
        )

    excel_data = excel_buffer.getvalue()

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
