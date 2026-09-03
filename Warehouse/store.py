import streamlit as st
import pandas as pd

from products import (
    load_products_from_db,
    load_storefront_product_ids,
    add_storefront_products_db,
    update_storefront_quantity_db,
)

# =========================================================
# ธีมสีเขียว-ขาว
# =========================================================
# หมายเหตุ: ไม่เรียก st.set_page_config() ที่นี่
# เพราะเรียกไว้ครั้งเดียวใน app.py แล้ว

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
# ข้อมูลสินค้า
# =========================================================

df = load_products_from_db()
st.session_state.products = df.copy()

# =========================================================
# state ของหน้าร้าน
# =========================================================
# สำคัญ:
# รายการหน้าร้านอ่านจาก MySQL ไม่ได้เก็บเป็นแค่ session_state
# เพื่อให้รีเฟรชหน้าแล้วข้อมูลยังอยู่

st.session_state.storefront_codes = (
    load_storefront_product_ids()
)

# =========================================================
# ป็อปอัป: เพิ่มรายการจากคลัง
# =========================================================

@st.dialog("➕ เพิ่มรายการหน้าร้าน")
def add_storefront_items_dialog():

    # โหลดข้อมูลล่าสุดจาก DB ทุกครั้งที่เปิด Popup
    current_df = load_products_from_db()
    current_storefront_codes = load_storefront_product_ids()

    st.write("**เลือกสินค้าจากคลัง**")
    st.caption(
        "สามารถเลือกได้หลายรายการ แล้วกดเพิ่มพร้อมกันได้"
    )

    search_term = st.text_input(
        "🔍 ค้นหาสินค้า",
        placeholder="ค้นหาด้วยรหัสสินค้า หรือชื่อสินค้า...",
        key="storefront_add_search",
    )

    # สินค้าที่อยู่หน้าร้านแล้วไม่ต้องแสดงซ้ำ
    # และต้องมีของในคลังมากกว่า 0
    available_df = current_df[
        ~current_df["รหัสสินค้า"].isin(
            current_storefront_codes
        )
        & (
            current_df["จำนวนในคลัง"]
            .fillna(0)
            .astype(int)
            > 0
        )
    ].copy()

    # ค้นหาภายใน Popup
    if search_term:

        mask = (
            available_df["รหัสสินค้า"].str.contains(
                search_term,
                case=False,
                na=False,
            )
            |
            available_df["ชื่อสินค้า"].str.contains(
                search_term,
                case=False,
                na=False,
            )
        )

        available_df = available_df[mask]

    st.write("")

    # ใช้ form เพื่อให้เลือกหลายรายการ
    # แล้วกดเพิ่มครั้งเดียว
    with st.form("add_storefront_form"):

        selected_codes = []

        if available_df.empty:

            st.info(
                "ไม่พบสินค้าที่สามารถเพิ่มเข้าหน้าร้านได้"
            )

        else:

            header_cols = st.columns(
                [0.6, 1.0, 1.1, 2.5, 1.2]
            )

            header_cols[0].write("")
            header_cols[1].markdown("**รูป**")
            header_cols[2].markdown("**รหัส**")
            header_cols[3].markdown("**สินค้า**")
            header_cols[4].markdown("**ในคลัง**")

            for _, row in available_df.iterrows():

                cols = st.columns(
                    [0.6, 1.0, 1.1, 2.5, 1.2]
                )

                with cols[0]:
                    selected = st.checkbox(
                        "",
                        key=(
                            f"select_storefront_"
                            f"{row['รหัสสินค้า']}"
                        ),
                    )

                with cols[1]:
                    if row["รูปภาพ"] is not None:
                        st.image(
                            row["รูปภาพ"],
                            width=55,
                        )

                cols[2].write(
                    row["รหัสสินค้า"]
                )

                cols[3].write(
                    row["ชื่อสินค้า"]
                )

                cols[4].write(
                    int(row["จำนวนในคลัง"])
                )

                if selected:
                    selected_codes.append(
                        row["รหัสสินค้า"]
                    )

        st.write("")

        b1, b2 = st.columns(2)

        with b1:
            add_clicked = st.form_submit_button(
                "➕ เพิ่มรายการที่เลือก",
                use_container_width=True,
                type="primary",
            )

        with b2:
            cancel_clicked = st.form_submit_button(
                "ยกเลิก",
                use_container_width=True,
            )

        if add_clicked:

            if not selected_codes:

                st.warning(
                    "กรุณาเลือกสินค้าอย่างน้อย 1 รายการ"
                )

            else:

                success, error = (
                    add_storefront_products_db(
                        selected_codes
                    )
                )

                if success:

                    st.session_state.storefront_codes = (
                        load_storefront_product_ids()
                    )

                    st.toast(
                        f"เพิ่มสินค้า {len(selected_codes)} "
                        "รายการเข้าหน้าร้านแล้ว",
                        icon="✅",
                    )

                    st.rerun()

                else:

                    st.error(
                        f"เพิ่มรายการไม่สำเร็จ: {error}"
                    )

        if cancel_clicked:
            st.rerun()


# =========================================================
# หัวข้อ
# =========================================================

st.markdown(
    '<div class="main-title">🏪 ระบบหน้าร้าน</div>',
    unsafe_allow_html=True,
)

# =========================================================
# สินค้าที่อยู่ในหน้าร้าน
# =========================================================

storefront_df = df[
    df["รหัสสินค้า"].isin(
        st.session_state.storefront_codes
    )
].copy()

# =========================================================
# การ์ดสรุป
# =========================================================

total_products = len(storefront_df)

total_display = int(
    storefront_df["จำนวนวางขายหน้าร้าน"].sum()
) if not storefront_df.empty else 0

total_sales = (
    storefront_df["ราคาขาย"]
    * storefront_df["ขายออกไปแล้ว"]
).sum() if not storefront_df.empty else 0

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
    placeholder="ค้นหาด้วยรหัสสินค้า หรือชื่อสินค้า...",
)

if search_term:

    mask = (
        storefront_df["รหัสสินค้า"].str.contains(
            search_term,
            case=False,
            na=False,
        )
        |
        storefront_df["ชื่อสินค้า"].str.contains(
            search_term,
            case=False,
            na=False,
        )
    )

    filtered_df = storefront_df[mask]

else:

    filtered_df = storefront_df

st.write("")

# =========================================================
# ตารางสินค้า
# =========================================================

col_widths = [
    1,     # รหัส
    1,     # รูป
    2.5,   # สินค้า
    1,     # ราคา
    1.8,   # จำนวนหน้าร้าน
    1.2,   # ขายแล้ว
    1.2,   # ยอดขาย
]

headers = [
    "รหัส",
    "รูป",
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

if not filtered_df.empty:

    for _, row in filtered_df.iterrows():

        cols = st.columns(col_widths)

        # รหัส
        cols[0].write(
            row["รหัสสินค้า"]
        )

        # รูปภาพ
        with cols[1]:
            if row["รูปภาพ"] is not None:
                st.image(
                    row["รูปภาพ"],
                    width=60,
                )

        # ชื่อสินค้า
        cols[2].write(
            row["ชื่อสินค้า"]
        )

        # ราคาขาย
        cols[3].write(
            f"฿{row['ราคาขาย']:,.2f}"
        )

        # จำนวนหน้าร้าน
        with cols[4]:

            current_qty = int(
                row["จำนวนวางขายหน้าร้าน"]
            )

            new_qty = st.number_input(
                "",
                min_value=0,
                value=current_qty,
                step=1,
                key=f"storefront_qty_{row['รหัสสินค้า']}",
                label_visibility="collapsed",
            )

            if new_qty != current_qty:

                success, error = (
                    update_storefront_quantity_db(
                        row["รหัสสินค้า"],
                        new_qty,
                    )
                )

                if success:
                    st.rerun()
                else:
                    st.error(
                        f"บันทึกจำนวนไม่สำเร็จ: {error}"
                    )

        # ขายแล้ว
        cols[5].write(
            int(row["ขายออกไปแล้ว"])
        )

        # ยอดขาย
        sales_amount = (
            row["ราคาขาย"]
            * row["ขายออกไปแล้ว"]
        )

        cols[6].write(
            f"฿{sales_amount:,.2f}"
        )

# =========================================================
# ปุ่มเพิ่มรายการ
# =========================================================

st.write("")

spacer, btn_col = st.columns(
    [5, 1.3]
)

with btn_col:

    if st.button(
        "➕ เพิ่มรายการ",
        use_container_width=True,
        type="primary",
    ):
        add_storefront_items_dialog()
