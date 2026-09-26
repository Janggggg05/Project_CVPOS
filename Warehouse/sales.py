import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from io import BytesIO
from datetime import date, datetime, timedelta
import os

from connect_db import get_connection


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
    fm.fontManager.addfont(FONT_PATH)
    thai_font_name = fm.FontProperties(fname=FONT_PATH).get_name()

    plt.rcParams["font.family"] = thai_font_name
    plt.rcParams["axes.unicode_minus"] = False

    thai_font = fm.FontProperties(fname=FONT_PATH)
else:
    st.warning(
        f"ไม่พบไฟล์ฟอนต์ที่ {FONT_PATH} — กราฟภาษาไทยอาจแสดงเป็นสี่เหลี่ยม "
        "กรุณาตรวจสอบว่าวางไฟล์ฟอนต์ไว้ในโฟลเดอร์ font/ ถูกต้อง"
    )


# =========================================================
# ธีม
# =========================================================
st.markdown(
    """
    <style>
    .stApp {
        background-color: #ffffff;
    }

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
# SQL
# =========================================================
# หมายเหตุสำคัญ: ฟังก์ชัน _fetch_* ทั้ง 3 ตัวถูกครอบด้วย
# @st.cache_data(ttl=60) เพื่อไม่ให้ query DB ใหม่ทุกครั้งที่
# fragment rerun (เช่น ตอนผู้ใช้พิมพ์ในช่องค้นหาสินค้า ซึ่งแค่
# filter ข้อมูลที่ดึงมาแล้วในหน่วยความจำ ไม่ได้ต้องการข้อมูลใหม่
# จาก DB เลย) — cache key คือ (start_dt, end_dt[, period_key])
# ถ้าเรียกซ้ำด้วยช่วงเวลาเดิมจะได้ผลจาก cache ทันที ไม่ยิง SQL ซ้ำ
#
# ttl=60 วินาที กันข้อมูลค้างนานเกินไปหลังมีออเดอร์ใหม่เข้ามา
# ถ้าต้องการข้อมูลสดทันทีเสมอ ปรับ ttl ให้สั้นลงได้ แต่จะแลกกับ
# จำนวน query ที่ยิงไป DB มากขึ้นตามไปด้วย
# =========================================================

@st.cache_data(ttl=60, show_spinner=False)
def _fetch_sales_summary(start_dt: datetime, end_dt: datetime):
    """ดึงยอดขายรวมและจำนวนบิลในช่วงเวลาที่เลือก"""
    conn = get_connection()

    if conn is None:
        return None

    try:
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                COALESCE(SUM(total_amount), 0) AS total_sales,
                COUNT(*) AS total_bills
            FROM sales
            WHERE sale_date >= %s
              AND sale_date < %s
            """,
            (start_dt, end_dt),
        )

        row = cursor.fetchone() or {
            "total_sales": 0,
            "total_bills": 0,
        }

        return row

    finally:
        try:
            cursor.close()
        except Exception:
            pass
        conn.close()


@st.cache_data(ttl=60, show_spinner=False)
def _fetch_product_sales(start_dt: datetime, end_dt: datetime):
    """
    ดึงยอดขายแยกตามสินค้าทุกตัว
    สินค้าที่ไม่ได้ขายในช่วงเวลานั้นยังแสดงอยู่และมียอดเป็น 0
    """
    conn = get_connection()

    if conn is None:
        return None

    try:
        cursor = conn.cursor(dictionary=True)

        # แก้บั๊ก: เดิม LEFT JOIN sale_items แล้ว LEFT JOIN sales โดยใส่
        # เงื่อนไขวันไว้ใน ON — แถว sale_items ที่อยู่นอกช่วงวันไม่ถูกตัดทิ้ง
        # (แค่ฝั่ง sales เป็น NULL) ทำให้ SUM นับยอดขายทั้งหมดตลอดกาล
        # ตอนนี้รวมยอดใน subquery ที่ INNER JOIN + กรองวันก่อน
        # แล้วค่อย LEFT JOIN กลับเข้า products
        cursor.execute(
            """
            SELECT
                p.product_id,
                p.product_name,
                p.price,
                COALESCE(x.total_quantity, 0) AS total_quantity,
                COALESCE(x.total_sales, 0)    AS total_sales
            FROM products p
            LEFT JOIN (
                SELECT
                    si.product_id,
                    SUM(si.quantity) AS total_quantity,
                    SUM(si.subtotal) AS total_sales
                FROM sale_items si
                INNER JOIN sales s
                    ON si.sale_id = s.sale_id
                WHERE s.sale_date >= %s
                  AND s.sale_date < %s
                GROUP BY si.product_id
            ) x
                ON p.product_id = x.product_id
            ORDER BY
                total_sales DESC,
                p.product_name ASC
            """,
            (start_dt, end_dt),
        )

        rows = cursor.fetchall()

        # หมายเหตุ: ถ้าตาราง products ว่างเปล่าจริงๆ (edge case)
        # rows จะเป็น [] แล้ว pd.DataFrame([]) จะไม่มี column เลย
        # ทำให้โค้ดด้านล่างที่ rename/select column พังทันที
        # กำหนด column ล่วงหน้าไว้กันเคสนี้
        if not rows:
            return pd.DataFrame(
                columns=[
                    "product_id",
                    "product_name",
                    "price",
                    "total_quantity",
                    "total_sales",
                ]
            )

        return pd.DataFrame(rows)

    finally:
        try:
            cursor.close()
        except Exception:
            pass
        conn.close()


@st.cache_data(ttl=60, show_spinner=False)
def _fetch_sales_trend(
    start_dt: datetime,
    end_dt: datetime,
    period_key: str,
):
    """ดึงข้อมูลสำหรับกราฟแนวโน้มยอดขาย"""
    conn = get_connection()

    if conn is None:
        return None

    try:
        cursor = conn.cursor(dictionary=True)

        if period_key == "วันนี้":
            query = """
                SELECT
                    HOUR(sale_date) AS period,
                    COALESCE(SUM(total_amount), 0) AS total_sales
                FROM sales
                WHERE sale_date >= %s
                  AND sale_date < %s
                GROUP BY HOUR(sale_date)
                ORDER BY HOUR(sale_date)
            """
            cursor.execute(query, (start_dt, end_dt))
            rows = cursor.fetchall()

        elif period_key == "ปีนี้":
            # ไม่ใช้ DATE_FORMAT('%Y-%m-01') เพราะ %Y/%m อาจชนกับ
            # parameter processing ของ mysql.connector
            query = """
                SELECT
                    YEAR(sale_date) AS year_value,
                    MONTH(sale_date) AS month_value,
                    COALESCE(SUM(total_amount), 0) AS total_sales
                FROM sales
                WHERE sale_date >= %s
                  AND sale_date < %s
                GROUP BY YEAR(sale_date), MONTH(sale_date)
                ORDER BY YEAR(sale_date), MONTH(sale_date)
            """
            cursor.execute(query, (start_dt, end_dt))
            rows = cursor.fetchall()

            # แปลงปี+เดือนเป็น datetime เพื่อให้กราฟใช้แกนเวลาได้
            for row in rows:
                row["period"] = datetime(
                    int(row["year_value"]),
                    int(row["month_value"]),
                    1,
                )

        else:
            query = """
                SELECT
                    DATE(sale_date) AS period,
                    COALESCE(SUM(total_amount), 0) AS total_sales
                FROM sales
                WHERE sale_date >= %s
                  AND sale_date < %s
                GROUP BY DATE(sale_date)
                ORDER BY DATE(sale_date)
            """
            cursor.execute(query, (start_dt, end_dt))
            rows = cursor.fetchall()

        if not rows:
            return pd.DataFrame(columns=["period", "total_sales"])

        return pd.DataFrame(rows)

    finally:
        try:
            cursor.close()
        except Exception:
            pass
        conn.close()


# =========================================================
# ช่วงเวลา
# =========================================================
def _get_period():
    period_key = st.selectbox(
        "ช่วงเวลา",
        [
            "วันนี้",
            "7 วันล่าสุด",
            "เดือนนี้",
            "ปีนี้",
            "กำหนดเอง",
        ],
        index=0,
    )

    today = date.today()

    if period_key == "วันนี้":
        start_date = today
        end_date = today

    elif period_key == "7 วันล่าสุด":
        start_date = today - timedelta(days=6)
        end_date = today

    elif period_key == "เดือนนี้":
        start_date = today.replace(day=1)

        if today.month == 12:
            next_month = date(today.year + 1, 1, 1)
        else:
            next_month = date(today.year, today.month + 1, 1)

        end_date = next_month - timedelta(days=1)

    elif period_key == "ปีนี้":
        start_date = date(today.year, 1, 1)
        end_date = date(today.year, 12, 31)

    else:
        col1, col2 = st.columns(2)

        with col1:
            start_date = st.date_input(
                "วันที่เริ่มต้น",
                value=today,
                key="sales_start_date",
            )

        with col2:
            end_date = st.date_input(
                "วันที่สิ้นสุด",
                value=today,
                key="sales_end_date",
            )

        if start_date > end_date:
            st.error("วันที่เริ่มต้นต้องไม่มากกว่าวันที่สิ้นสุด")
            return None

    start_dt = datetime.combine(start_date, datetime.min.time())
    end_dt = datetime.combine(
        end_date + timedelta(days=1),
        datetime.min.time(),
    )

    return period_key, start_date, end_date, start_dt, end_dt


# =========================================================
# ตัวสร้างไฟล์ดาวน์โหลด (แคชไว้ ไม่ต้องสร้างใหม่ทุก rerun)
# =========================================================

@st.cache_data(show_spinner=False)
def _export_to_csv_bytes(export_df: pd.DataFrame) -> bytes:
    return export_df.to_csv(index=False).encode("utf-8-sig")


@st.cache_data(show_spinner=False)
def _export_to_excel_bytes(export_df: pd.DataFrame) -> bytes:
    excel_buffer = BytesIO()

    with pd.ExcelWriter(
        excel_buffer,
        engine="openpyxl",
    ) as writer:
        export_df.to_excel(
            writer,
            index=False,
            sheet_name="รายงานยอดขาย",
        )

    return excel_buffer.getvalue()


# =========================================================
# หน้ารายงานยอดขาย
# =========================================================
@st.fragment
def render_sales_page():

    st.markdown(
        '<div class="main-title">📊 รายงานยอดขาย</div>',
        unsafe_allow_html=True,
    )

    period = _get_period()

    if period is None:
        return

    period_key, start_date, end_date, start_dt, end_dt = period

    # -----------------------------------------------------
    # ดึงข้อมูล (แคชไว้ตามช่วงเวลา — ดู @st.cache_data ด้านบน)
    # -----------------------------------------------------
    summary = _fetch_sales_summary(start_dt, end_dt)
    product_df = _fetch_product_sales(start_dt, end_dt)
    trend_df = _fetch_sales_trend(
        start_dt,
        end_dt,
        period_key,
    )

    if summary is None or product_df is None or trend_df is None:
        st.error(
            "ไม่สามารถเชื่อมต่อฐานข้อมูลได้ กรุณาตรวจสอบการเชื่อมต่อ MySQL"
        )
        return

    # -----------------------------------------------------
    # เตรียมข้อมูล
    # -----------------------------------------------------
    total_sales = float(summary.get("total_sales", 0) or 0)
    total_bills = int(summary.get("total_bills", 0) or 0)

    if not product_df.empty:
        product_df["total_quantity"] = (
            pd.to_numeric(
                product_df["total_quantity"],
                errors="coerce",
            )
            .fillna(0)
            .astype(int)
        )

        product_df["total_sales"] = pd.to_numeric(
            product_df["total_sales"],
            errors="coerce",
        ).fillna(0)

        sold_product_count = int(
            (product_df["total_quantity"] > 0).sum()
        )
    else:
        sold_product_count = 0

    # -----------------------------------------------------
    # ช่วงเวลาที่กำลังดู
    # -----------------------------------------------------
    if start_date == end_date:
        period_text = start_date.strftime("%d/%m/%Y")
    else:
        period_text = (
            f"{start_date.strftime('%d/%m/%Y')} - "
            f"{end_date.strftime('%d/%m/%Y')}"
        )

    st.caption(f"แสดงข้อมูล: {period_text}")

    # -----------------------------------------------------
    # การ์ดสรุป
    # -----------------------------------------------------
    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(
            f"""
            <div class="metric-card">
                <h3>ยอดขายรวม</h3>
                <p>฿{total_sales:,.2f}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col2:
        st.markdown(
            f"""
            <div class="metric-card">
                <h3>จำนวนบิล</h3>
                <p>{total_bills:,}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col3:
        st.markdown(
            f"""
            <div class="metric-card">
                <h3>สินค้าที่มีการขาย</h3>
                <p>{sold_product_count:,}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")

    # -----------------------------------------------------
    # กราฟแนวโน้ม
    # -----------------------------------------------------
    st.subheader("📈 แนวโน้มยอดขาย")

    if trend_df.empty:
        st.info("ยังไม่มีรายการขายในช่วงเวลานี้")
    else:
        trend_df["total_sales"] = pd.to_numeric(
            trend_df["total_sales"],
            errors="coerce",
        ).fillna(0)

        fig, ax = plt.subplots(figsize=(10, 4.5))

        ax.plot(
            trend_df["period"],
            trend_df["total_sales"],
            marker="o",
            linewidth=2,
        )

        ax.set_title(
            f"ยอดขาย {period_key}",
            fontproperties=thai_font,
        )
        ax.set_ylabel(
            "ยอดขาย (บาท)",
            fontproperties=thai_font,
        )
        ax.set_xlabel(
            "",
            fontproperties=thai_font,
        )

        for label in ax.get_xticklabels():
            label.set_fontproperties(thai_font)
            label.set_rotation(30)
            label.set_ha("right")

        for label in ax.get_yticklabels():
            label.set_fontproperties(thai_font)

        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    # -----------------------------------------------------
    # ตารางยอดขายแยกตามสินค้า
    # -----------------------------------------------------
    st.subheader("💰 ยอดขายแยกตามสินค้า")

    search_text = st.text_input(
        "ค้นหาสินค้า",
        placeholder="พิมพ์ชื่อสินค้า หรือรหัสสินค้า...",
    )

    display_df = product_df.copy()

    if search_text.strip():
        keyword = search_text.strip().lower()

        display_df = display_df[
            display_df["product_id"]
            .astype(str)
            .str.lower()
            .str.contains(keyword, na=False)
            |
            display_df["product_name"]
            .astype(str)
            .str.lower()
            .str.contains(keyword, na=False)
        ].copy()

    display_df = display_df.rename(
        columns={
            "product_id": "รหัสสินค้า",
            "product_name": "ชื่อสินค้า",
            "price": "ราคาปัจจุบัน",
            "total_quantity": "จำนวนขาย",
            "total_sales": "ยอดขาย",
        }
    )

    display_df = display_df[
        [
            "รหัสสินค้า",
            "ชื่อสินค้า",
            "ราคาปัจจุบัน",
            "จำนวนขาย",
            "ยอดขาย",
        ]
    ]

    if display_df.empty:
        st.info("ไม่พบสินค้าที่ค้นหา")
    else:
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "รหัสสินค้า": st.column_config.TextColumn(
                    "รหัสสินค้า"
                ),
                "ชื่อสินค้า": st.column_config.TextColumn(
                    "สินค้า"
                ),
                "ราคาปัจจุบัน": st.column_config.NumberColumn(
                    "ราคาปัจจุบัน",
                    format="฿%.2f",
                ),
                "จำนวนขาย": st.column_config.NumberColumn(
                    "จำนวนขาย",
                    format="%d ชิ้น",
                ),
                "ยอดขาย": st.column_config.NumberColumn(
                    "ยอดขาย",
                    format="฿%.2f",
                ),
            },
        )

    # -----------------------------------------------------
    # ดาวน์โหลดรายงาน
    # -----------------------------------------------------
    st.markdown("---")
    st.subheader("📄 ดาวน์โหลดรายงาน")

    export_df = display_df.copy()

    # หมายเหตุ: แคชด้วย st.cache_data — ถ้า export_df เหมือนเดิม
    # (เช่นผู้ใช้พิมพ์ค้นหาแล้วลบออกกลับมาค่าเดิม) จะไม่ต้อง
    # เขียน CSV/Excel ใหม่
    csv_data = _export_to_csv_bytes(export_df)
    excel_data = _export_to_excel_bytes(export_df)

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