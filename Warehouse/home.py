import streamlit as st

from products import (
    load_products_from_db,
    fetch_gallery_images,
    insert_product_db,
    update_product_db,
    delete_product_db,
)

MIN_GALLERY_PHOTOS = 10

# ---------- สีแดง-ขาว ----------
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


# ---------- state เริ่มต้น ----------

if "edit_code" not in st.session_state:
    st.session_state.edit_code = None

if "confirm_delete_code" not in st.session_state:
    st.session_state.confirm_delete_code = None


# ---------- ฟังก์ชันช่วย ----------
def code_exists(code, exclude_code=None):
    df = st.session_state.products

    mask = df["รหัสสินค้า"] == code

    if exclude_code is not None:
        mask &= df["รหัสสินค้า"] != exclude_code

    return mask.any()


def refresh_products():
    st.session_state.products = load_products_from_db()


# =========================================================
#                ป็อปอัป: สำหรับเพิ่มสินค้าใหม่
# =========================================================

@st.dialog("➕ เพิ่มสินค้าใหม่")
def add_product_dialog():

    code = st.text_input("รหัสสินค้า *")
    name = st.text_input("ชื่อสินค้า *")

    # ---------- รูปภาพหลัก (โชว์หน้าร้าน) ----------
    st.write("**รูปภาพหลัก** (ใช้โชว์หน้าร้าน)")

    main_upload = st.file_uploader(
        "อัปโหลดรูปภาพหลัก",
        type=["png", "jpg", "jpeg", "webp"],
        key="add_main_upload",
    )

    if main_upload is not None:
        st.image(main_upload, width=150)

    st.write("")

    # ---------- รูปภาพสินค้า (แกลเลอรี) ----------
    st.write(f"**รูปภาพสินค้า** (ต้องมีอย่างน้อย {MIN_GALLERY_PHOTOS} รูป)")

    gallery_upload = st.file_uploader(
        "อัปโหลดรูปภาพสินค้า (เลือกได้หลายรูป)",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="add_gallery_upload",
    )

    gallery_count = len(gallery_upload) if gallery_upload else 0

    if gallery_count > 0:
        st.image([f.getvalue() for f in gallery_upload], width=110)

    if gallery_count < MIN_GALLERY_PHOTOS:
        st.caption(f"📷 ตอนนี้มี {gallery_count} รูป (ต้องการอย่างน้อย {MIN_GALLERY_PHOTOS} รูป)")
    else:
        st.caption(f"✅ ครบแล้ว {gallery_count} รูป")

    st.write("")

    # ---------- จำนวนสินค้า และ ราคาขาย ----------
    c1, c2, c3 = st.columns(3)

    with c1:
        stock = st.number_input(
            "จำนวนในคลัง",
            min_value=0,
            step=1,
            value=0
        )

    with c2:
        display_qty = st.number_input(
            "จำนวนวางขายหน้าร้าน",
            min_value=0,
            step=1,
            value=0
        )

    with c3:
        price = st.number_input(
            "ราคาขาย (บาท)",
            min_value=0.0,
            step=1.0,
            value=0.0
        )

    st.write("")

    b1, b2 = st.columns(2)

    with b1:

        if st.button(
            "💾 บันทึก",
            use_container_width=True,
            type="primary"
        ):

            if not code.strip() or not name.strip():
                st.error("กรุณากรอกรหัสสินค้าและชื่อสินค้า")

            elif code_exists(code.strip()):
                st.error("รหัสสินค้านี้มีอยู่แล้ว กรุณาใช้รหัสอื่น")

            elif gallery_count < MIN_GALLERY_PHOTOS:
                st.error(
                    f"กรุณาอัปโหลดรูปภาพสินค้าอย่างน้อย {MIN_GALLERY_PHOTOS} รูป "
                    f"(ตอนนี้มี {gallery_count} รูป)"
                )

            else:
                main_bytes = main_upload.getvalue() if main_upload is not None else None
                gallery_bytes = [f.getvalue() for f in gallery_upload]

                success, error = insert_product_db(
                    code=code.strip(),
                    name=name.strip(),
                    price=float(price),
                    stock=int(stock),
                    display_qty=int(display_qty),
                    main_image=main_bytes,
                    gallery_images=gallery_bytes,
                )

                if success:
                    refresh_products()
                    st.toast(f"เพิ่มสินค้า {code.strip()} เรียบร้อยแล้ว", icon="✅")
                    st.rerun()
                else:
                    st.error(f"บันทึกไม่สำเร็จ: {error}")

    with b2:

        if st.button(
            "ยกเลิก",
            use_container_width=True
        ):
            st.rerun()


# =========================================================
#                    ป็อปอัป: แก้ไขสินค้า
# =========================================================

@st.dialog("✏️ แก้ไขสินค้า")
def edit_product_dialog(code):

    df = st.session_state.products

    row = df[df["รหัสสินค้า"] == code]

    if row.empty:

        st.error(
            "ไม่พบสินค้านี้ในระบบแล้ว"
        )

        if st.button("ปิด"):

            st.session_state.edit_code = None
            st.rerun()

        return

    row = row.iloc[0]

    # ---------- ข้อมูลสินค้า ----------

    new_code = st.text_input(
        "รหัสสินค้า *",
        value=row["รหัสสินค้า"]
    )

    name = st.text_input(
        "ชื่อสินค้า *",
        value=row["ชื่อสินค้า"]
    )

    # ---------- รูปภาพหลัก (โชว์หน้าร้าน) ----------
    st.write("**รูปภาพหลัก** (ใช้โชว์หน้าร้าน)")

    if row["รูปภาพ"] is not None:
        st.image(row["รูปภาพ"], width=150)

    main_upload = st.file_uploader(
        "เปลี่ยนรูปภาพหลัก (อัปโหลดใหม่ถ้าต้องการเปลี่ยน)",
        type=["png", "jpg", "jpeg", "webp"],
        key="edit_main_upload",
    )

    st.write("")

    # ---------- รูปภาพสินค้าปัจจุบัน (แกลเลอรี) ----------
    existing_gallery = fetch_gallery_images(code)
    existing_count = len(existing_gallery)

    st.write(f"**รูปภาพสินค้าปัจจุบัน** ({existing_count} รูป)")

    if existing_count > 0:
        st.image(existing_gallery, width=110)
    else:
        st.caption("ยังไม่มีรูปภาพสินค้า")

    new_gallery_upload = st.file_uploader(
        "เพิ่มรูปภาพสินค้าใหม่ (เลือกได้หลายรูป)",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="edit_gallery_upload",
    )

    new_gallery_count = len(new_gallery_upload) if new_gallery_upload else 0
    total_after_save = existing_count + new_gallery_count

    if total_after_save < MIN_GALLERY_PHOTOS:
        st.caption(
            f"📷 รวมแล้วจะมี {total_after_save} รูป "
            f"(ต้องการอย่างน้อย {MIN_GALLERY_PHOTOS} รูป)"
        )
    else:
        st.caption(f"✅ ครบแล้ว {total_after_save} รูป")

    # ---------- จำนวนสินค้า และ ราคาขาย ----------

    c1, c2, c3 = st.columns(3)

    with c1:

        stock = st.number_input(
            "จำนวนในคลัง",
            min_value=0,
            step=1,
            value=int(row["จำนวนในคลัง"])
        )

    with c2:

        display_qty = st.number_input(
            "จำนวนวางขายหน้าร้าน",
            min_value=0,
            step=1,
            value=int(row["จำนวนวางขายหน้าร้าน"])
        )

    with c3:

        price = st.number_input(
            "ราคาขาย (บาท)",
            min_value=0.0,
            step=1.0,
            value=float(row["ราคาขาย"])
        )

    st.write("")

    b1, b2 = st.columns(2)

    with b1:

        if st.button(
            "💾 บันทึกการแก้ไข",
            use_container_width=True,
            type="primary"
        ):

            if not new_code.strip() or not name.strip():
                st.error("กรุณากรอกรหัสสินค้าและชื่อสินค้า")

            elif code_exists(new_code.strip(), exclude_code=code):
                st.error("รหัสสินค้านี้ถูกใช้แล้ว กรุณาใช้รหัสอื่น")

            elif total_after_save < MIN_GALLERY_PHOTOS:
                st.error(
                    f"กรุณาให้มีรูปภาพสินค้ารวมอย่างน้อย {MIN_GALLERY_PHOTOS} รูป "
                    f"(ตอนนี้รวมแล้วมี {total_after_save} รูป)"
                )

            else:
                main_bytes = main_upload.getvalue() if main_upload is not None else None
                new_gallery_bytes = (
                    [f.getvalue() for f in new_gallery_upload] if new_gallery_upload else []
                )

                success, error = update_product_db(
                    code=code,
                    new_code=new_code.strip(),
                    name=name.strip(),
                    price=float(price),
                    stock=int(stock),
                    display_qty=int(display_qty),
                    main_image=main_bytes,
                    new_gallery_images=new_gallery_bytes,
                )

                if success:
                    refresh_products()
                    st.session_state.edit_code = None
                    st.toast("บันทึกการแก้ไขเรียบร้อยแล้ว", icon="✅")
                    st.rerun()
                else:
                    st.error(f"บันทึกไม่สำเร็จ: {error}")

    with b2:

        if st.button(
            "ยกเลิก",
            use_container_width=True
        ):

            st.session_state.edit_code = None
            st.rerun()


# =========================================================
#                  ป็อปอัป: ยืนยันการลบ
# =========================================================

@st.dialog("🗑️ ยืนยันการลบสินค้า")
def confirm_delete_dialog(code):

    st.write("ต้องการลบสินค้าหรือไม่?")

    b1, b2 = st.columns(2)

    with b1:

        if st.button(
            "ยืนยัน",
            use_container_width=True,
            type="primary"
        ):

            success, error = delete_product_db(code)

            if success:
                refresh_products()
                st.session_state.confirm_delete_code = None
                st.toast(f"ลบสินค้า {code} แล้ว", icon="🗑️")
                st.rerun()
            else:
                st.error(f"ลบไม่สำเร็จ: {error}")

    with b2:

        if st.button(
            "ยกเลิก",
            use_container_width=True
        ):

            st.session_state.confirm_delete_code = None
            st.rerun()


# =========================================================
#                        ข้อมูลหลัก
# =========================================================

df = st.session_state.products


# =========================================================
#                        หัวข้อหลัก
# =========================================================

st.markdown(
    '<div class="main-title">📦 จัดการคลังสินค้า</div>',
    unsafe_allow_html=True
)


# =========================================================
#                        การ์ดสรุป
# =========================================================

total_in_stock = (
    int(df["จำนวนในคลัง"].sum())
    if not df.empty
    else 0
)

total_on_display = (
    int(df["จำนวนวางขายหน้าร้าน"].sum())
    if not df.empty
    else 0
)

total_products = len(df)


col1, col2, col3 = st.columns(3)


with col1:

    st.markdown(
        f"""
        <div class="metric-card">
            <h3>สินค้าในคลัง</h3>
            <p>{total_in_stock:,}</p>
        </div>
        """,
        unsafe_allow_html=True
    )


with col2:

    st.markdown(
        f"""
        <div class="metric-card">
            <h3>วางขายหน้าร้าน</h3>
            <p>{total_on_display:,}</p>
        </div>
        """,
        unsafe_allow_html=True
    )


with col3:

    st.markdown(
        f"""
        <div class="metric-card">
            <h3>รายการสินค้า</h3>
            <p>{total_products:,}</p>
        </div>
        """,
        unsafe_allow_html=True
    )


st.write("")


# =========================================================
#                         ช่องค้นหา
# =========================================================

search_term = st.text_input(
    "🔍 ค้นหาสินค้า (รหัส หรือ ชื่อ)",
    ""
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
#                        ตารางสินค้า
# =========================================================

col_widths = [
    0.5,
    1,
    1,
    2.0,
    1.2,
    1.3,
    1.2
]

headers = [
    "ลำดับ",
    "รหัสสินค้า",
    "รูปภาพ",
    "ชื่อสินค้า",
    "ในคลัง",
    "หน้าร้าน",
    "จัดการ"
]


# ---------- หัวตาราง ----------

header_cols = st.columns(col_widths)

for c, h in zip(
    header_cols,
    headers
):

    c.markdown(
        f'<div class="row-header">{h}</div>',
        unsafe_allow_html=True
    )


# ---------- ข้อมูล ----------

if filtered_df.empty:

    st.info(
        "ไม่พบสินค้าที่ตรงกับคำค้นหา"
    )

else:

    for display_idx, (_, row) in enumerate(
        filtered_df.reset_index(drop=True).iterrows(),
        start=1
    ):

        cols = st.columns(col_widths)

        # ลำดับ
        cols[0].write(display_idx)

        # รหัส
        cols[1].write(
            row["รหัสสินค้า"]
        )

        # รูปภาพ
        with cols[2]:

            if row["รูปภาพ"] is not None:

                st.image(
                    row["รูปภาพ"],
                    width=50
                )

        # ชื่อสินค้า
        cols[3].write(
            row["ชื่อสินค้า"]
        )

        # ในคลัง
        cols[4].write(
            int(row["จำนวนในคลัง"])
        )

        # หน้าร้าน
        cols[5].write(
            int(row["จำนวนวางขายหน้าร้าน"])
        )

        # จัดการ
        with cols[6]:

            edit_col, delete_col = st.columns(2)

            with edit_col:

                if st.button(
                    "✏️",
                    key=f"edit_{row['รหัสสินค้า']}",
                    help="แก้ไขสินค้า"
                ):

                    st.session_state.edit_code = (
                        row["รหัสสินค้า"]
                    )

                    st.rerun()

            with delete_col:

                if st.button(
                    "🗑️",
                    key=f"del_{row['รหัสสินค้า']}",
                    help="ลบสินค้า"
                ):

                    st.session_state.confirm_delete_code = (
                        row["รหัสสินค้า"]
                    )

                    st.rerun()


# =========================================================
#                       ปุ่มเพิ่มสินค้า
# =========================================================

st.write("")

spacer, btn_col = st.columns(
    [5, 1.3]
)

with btn_col:

    if st.button(
        "➕ เพิ่มรายการ",
        use_container_width=True,
        type="primary"
    ):

        st.session_state.edit_code = None
        st.session_state.confirm_delete_code = None

        add_product_dialog()


# =========================================================
#                      เปิด Dialog
# =========================================================

if st.session_state.edit_code is not None:

    edit_product_dialog(
        st.session_state.edit_code
    )


if st.session_state.confirm_delete_code is not None:

    confirm_delete_dialog(
        st.session_state.confirm_delete_code
    )
