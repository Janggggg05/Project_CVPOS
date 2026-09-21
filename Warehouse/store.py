import streamlit as st
import pandas as pd

from products import (
    load_products_from_db,
    load_storefront_product_ids,
    add_storefront_products_db,
    get_storefront_product_db,
    update_storefront_product_db,
    remove_storefront_product_db,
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
# ใช้ข้อมูลจาก session_state ที่ app.py โหลดไว้แล้ว
# เพื่อไม่ให้ทุก interaction ต้องยิง MySQL ใหม่
# =========================================================

if "products" not in st.session_state:
    st.session_state.products = load_products_from_db()

if "storefront_codes" not in st.session_state:
    st.session_state.storefront_codes = load_storefront_product_ids()

df = st.session_state.products


def refresh_store_data():
    """โหลดข้อมูลใหม่จาก DB เฉพาะหลังมีการเปลี่ยนข้อมูลจริง"""
    st.session_state.products = load_products_from_db()
    st.session_state.storefront_codes = load_storefront_product_ids()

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

                    refresh_store_data()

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
# Popup: แก้ไขสินค้าในหน้าร้าน
# =========================================================

@st.dialog("✏️ แก้ไขสินค้าหน้าร้าน")
def edit_storefront_item_dialog(product_id):

    data, error = get_storefront_product_db(
        product_id
    )

    if error:
        st.error(error)
        return

    if data is None:
        st.error("ไม่พบข้อมูลสินค้า")
        return

    product_name = data["product_name"]
    price = float(data["price"] or 0)

    current_stock = int(
        data["stock_quantity"] or 0
    )

    current_display = int(
        data["display_quantity"] or 0
    )

    current_promotion_type = (
        data["promotion_type"]
        or "none"
    )

    current_promotion_value = float(
        data["promotion_value"] or 0
    )

    current_promotion_active = bool(
        data["promotion_active"]
    )
# =========================================================
# Popup: ลบออกจากหน้าร้าน
# =========================================================
    # -----------------------------------------------------
    # ข้อมูลสินค้า
    # -----------------------------------------------------

    st.subheader(product_name)

    st.caption(
        f"รหัสสินค้า: {product_id}"
    )

    st.markdown(
        f"**ราคาปกติ:** ฿{price:,.2f}"
    )

    st.divider()

    # -----------------------------------------------------
    # จำนวนสินค้า
    # -----------------------------------------------------

    st.markdown("### 📦 จำนวนสินค้า")

    # จำนวนรวมที่มีจริง
    total_quantity = (
        current_stock
        + current_display
    )

    new_display = st.number_input(
        "จำนวนที่วางขายหน้าร้าน",
        min_value=0,
        max_value=total_quantity,
        value=current_display,
        step=1,
        key=f"edit_display_{product_id}",
    )

    # คำนวณคลังแบบทันที
    new_stock = (
        total_quantity
        - int(new_display)
    )

    c1, c2 = st.columns(2)

    with c1:

        st.metric(
            "🛒 หน้าร้าน",
            f"{int(new_display):,} ชิ้น",
        )

    with c2:

        st.metric(
            "🏬 เหลือในคลัง",
            f"{new_stock:,} ชิ้น",
        )
    st.divider()

    # -----------------------------------------------------
    # โปรโมชั่น
    # -----------------------------------------------------

    st.markdown("### 🏷️ โปรโมชั่น / ส่วนลด")

    promotion_active = st.checkbox(
        "เปิดใช้โปรโมชั่น",
        value=current_promotion_active,
        key=f"promotion_active_{product_id}",
    )

    promotion_type = st.selectbox(
        "ประเภทส่วนลด",
        options=[
            "none",
            "percent",
            "amount",
        ],
        format_func=lambda x: {
            "none": "ไม่มีส่วนลด",
            "percent": "ลดเป็นเปอร์เซ็นต์ (%)",
            "amount": "ลดเป็นจำนวนเงิน (บาท)",
        }[x],
        index=[
            "none",
            "percent",
            "amount",
        ].index(
            current_promotion_type
            if current_promotion_type
            in ["none", "percent", "amount"]
            else "none"
        ),
        disabled=not promotion_active,
        key=f"promotion_type_{product_id}",
    )

    if promotion_type == "percent":

        promotion_value = st.number_input(
            "ส่วนลด (%)",
            min_value=0.0,
            max_value=100.0,
            value=min(
                current_promotion_value,
                100.0,
            ),
            step=1.0,
            key=f"promotion_value_percent_{product_id}",
            disabled=not promotion_active,
        )

        sale_price = (
            price
            * (1 - promotion_value / 100)
        )

        st.info(
            f"ราคาหลังลด: **฿{sale_price:,.2f}**"
        )

    elif promotion_type == "amount":

        promotion_value = st.number_input(
            "ส่วนลด (บาท)",
            min_value=0.0,
            max_value=price,
            value=min(
                current_promotion_value,
                price,
            ),
            step=1.0,
            key=f"promotion_value_amount_{product_id}",
            disabled=not promotion_active,
        )

        sale_price = (
            price
            - promotion_value
        )

        st.info(
            f"ราคาหลังลด: **฿{sale_price:,.2f}**"
        )

    else:

        promotion_value = 0.0
        sale_price = price

        st.info(
            f"ราคาขาย: **฿{price:,.2f}**"
        )

    st.divider()

    # -----------------------------------------------------
    # ปุ่ม
    # -----------------------------------------------------

    c1, c2 = st.columns(2)

    with c1:

        save_clicked = st.button(
            "💾 บันทึก",
            use_container_width=True,
            type="primary",
        )

    with c2:

        cancel_clicked = st.button(
            "ยกเลิก",
            use_container_width=True,
        )

    if save_clicked:

        success, error = (
            update_storefront_product_db(
                product_id=product_id,
                new_quantity=int(new_display),
                promotion_type=promotion_type,
                promotion_value=float(
                    promotion_value
                ),
                promotion_active=promotion_active,
            )
        )

        if success:

            refresh_store_data()

            st.toast(
                "บันทึกการแก้ไขแล้ว",
                icon="✅",
            )

            st.rerun()

        else:

            st.error(
                f"บันทึกไม่สำเร็จ: {error}"
            )

    if cancel_clicked:

        st.rerun()
@st.dialog("🗑️ นำสินค้าออกจากหน้าร้าน")
def remove_storefront_item_dialog(product_id):

    data, error = get_storefront_product_db(
        product_id
    )

    if error:
        st.error(error)
        return

    if data is None:
        st.error("ไม่พบข้อมูลสินค้า")
        return

    product_name = data["product_name"]

    display_quantity = int(
        data["display_quantity"] or 0
    )

    stock_quantity = int(
        data["stock_quantity"] or 0
    )

    st.markdown(
        f"### {product_name}"
    )

    st.write(
        f"รหัสสินค้า: **{product_id}**"
    )

    st.warning(
        f"สินค้าบนหน้าร้านจำนวน "
        f"**{display_quantity:,} ชิ้น** "
        f"จะถูกนำกลับเข้าคลัง"
    )

    st.write(
        f"คลังปัจจุบัน: {stock_quantity:,} ชิ้น"
    )

    st.write(
        f"หลังนำออกจากหน้าร้าน: "
        f"**{stock_quantity + display_quantity:,} ชิ้น**"
    )

    st.divider()

    c1, c2 = st.columns(2)

    with c1:

        confirm = st.button(
            "🗑️ นำออกจากหน้าร้าน",
            use_container_width=True,
            type="primary",
        )

    with c2:

        cancel = st.button(
            "ยกเลิก",
            use_container_width=True,
        )

    if confirm:

        success, error = (
            remove_storefront_product_db(
                product_id
            )
        )

        if success:

            refresh_store_data()

            st.toast(
                "นำสินค้าออกจากหน้าร้านแล้ว",
                icon="✅",
            )

            st.rerun()

        else:

            st.error(
                f"ดำเนินการไม่สำเร็จ: {error}"
            )

    if cancel:

        st.rerun()
# =========================================================
# หัวข้อ
# =========================================================
@st.fragment
def render_storefront_page():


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

    # หมายเหตุ: ใช้ "ยอดขายจริง" (SUM(sale_items.subtotal) จาก
    # products.load_products_from_db) แทนการคูณ ราคาขาย ปัจจุบัน
    # กับ ขายออกไปแล้ว เพราะถ้าเคยเปลี่ยนราคาสินค้าไปแล้ว การคูณ
    # ด้วยราคาปัจจุบันจะให้ยอดที่ไม่ตรงกับยอดขายจริงในหน้า "ยอดขาย"
    # ซึ่งอ่านจาก sale_items.subtotal (ราคา ณ เวลาขายจริง) โดยตรง
    total_sales = (
        storefront_df["ยอดขายจริง"].sum()
    ) if not storefront_df.empty else 0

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
        1,      # รหัส
        1,      # รูป
        2.5,    # สินค้า
        1,      # ราคา
        1.2,    # หน้าร้าน
        1.2,    # ขายแล้ว
        1.2,    # ยอดขาย
        1.4,    # จัดการ
    ]

    headers = [
        "รหัส",
        "รูป",
        "สินค้า",
        "ราคาขาย",
        "หน้าร้าน",
        "ขายแล้ว",
        "ยอดขาย",
        "จัดการ",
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

            product_id = str(
                row["รหัสสินค้า"]
            )

            cols = st.columns(
                col_widths
            )

            # -------------------------------------------------
            # รหัส
            # -------------------------------------------------

            cols[0].write(
                product_id
            )

            # -------------------------------------------------
            # รูปภาพ
            # -------------------------------------------------

            with cols[1]:

                if row["รูปภาพ"] is not None:

                    st.image(
                        row["รูปภาพ"],
                        width=60,
                    )

            # -------------------------------------------------
            # ชื่อสินค้า
            # -------------------------------------------------

            cols[2].write(
                row["ชื่อสินค้า"]
            )

            # -------------------------------------------------
            # ราคาขาย
            # -------------------------------------------------

            cols[3].write(
                f"฿{row['ราคาขาย']:,.2f}"
            )

            # -------------------------------------------------
            # จำนวนหน้าร้าน
            # -------------------------------------------------

            cols[4].write(
                int(
                    row["จำนวนวางขายหน้าร้าน"]
                )
            )

            # -------------------------------------------------
            # ขายแล้ว
            # -------------------------------------------------

            cols[5].write(
                int(
                    row["ขายออกไปแล้ว"]
                )
            )

            # -------------------------------------------------
            # ยอดขาย (ยอดขายจริงจาก sale_items.subtotal
            # ไม่ใช่ ราคาปัจจุบัน x จำนวนที่ขาย)
            # -------------------------------------------------

            sales_amount = row["ยอดขายจริง"]

            cols[6].write(
                f"฿{sales_amount:,.2f}"
            )

            # -------------------------------------------------
            # จัดการ
            # -------------------------------------------------

            with cols[7]:

                b1, b2 = st.columns(2)

                with b1:

                    if st.button(
                        "✏️",
                        key=f"edit_{product_id}",
                        help="แก้ไขสินค้า",
                    ):

                        edit_storefront_item_dialog(
                            product_id
                        )

                with b2:

                    if st.button(
                        "🗑️",
                        key=f"remove_{product_id}",
                        help="นำออกจากหน้าร้าน",
                    ):

                        remove_storefront_item_dialog(
                            product_id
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


render_storefront_page()