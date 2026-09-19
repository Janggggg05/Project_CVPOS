import io
import math

import streamlit as st

from products import (
    load_products_from_db,
    load_storefront_product_ids,
    fetch_gallery_images,
    insert_product_db,
    update_product_db,
    delete_product_db,
)

try:
    from PIL import Image, ImageOps
except ImportError:  # Pillow มากับ Streamlit อยู่แล้ว กันไว้เผื่อกรณีพิเศษ
    Image = None
    ImageOps = None


MIN_GALLERY_PHOTOS = 10

# จำนวนสินค้าต่อหน้าในตารางคลังสินค้า
PAGE_SIZE = 20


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


# ---------- ฟังก์ชันช่วย: รูปภาพ ----------

def _compress_image_bytes(data, max_side=1600, quality=85):
    """
    ย่อ/บีบอัดรูปเป็น JPEG ก่อนบันทึกหรือแสดงผล

    - รูปจากมือถือมักใหญ่ 3-10 MB ต่อรูป ย่อแล้วเหลือหลักร้อย KB
    - ถ้า Pillow ใช้ไม่ได้ หรือไฟล์แปลงไม่ได้ จะคืนไฟล์เดิม (ไม่ทำให้พัง)
    """
    if Image is None:
        return data

    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)  # แก้รูปจากมือถือที่กลับด้าน
        img.thumbnail((max_side, max_side))

        # JPEG ไม่รองรับความโปร่งใส -> ใส่พื้นหลังขาว
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        return buf.getvalue()

    except Exception:
        return data


def _is_image_bytes(value):
    """
    คอลัมน์ "รูปภาพ" เป็น bytes ถ้ามีรูปจริง
    แต่ถ้าสินค้าไม่มีรูป products.py จะใส่ URL (str) ของ placeholder มาแทน
    """
    return (
        isinstance(value, (bytes, bytearray, memoryview))
        and len(value) > 0
    )


@st.cache_data(show_spinner=False, max_entries=500)
def _cached_thumb(data, size):
    """ทำรูปย่อสำหรับแสดงผล (แคชไว้ ไม่ต้องย่อซ้ำทุกครั้งที่หน้า rerun)"""
    return _compress_image_bytes(data, max_side=size, quality=75)


def _get_gallery_thumbs(code):
    """
    รูปย่อของแกลเลอรีสินค้า สำหรับ popup แก้ไข

    Popup จะ rerun ทุกครั้งที่ผู้ใช้พิมพ์หรือเลือกไฟล์ จึงดึงจาก DB แค่ครั้งเดียว
    ต่อการเปิด popup แล้วเก็บรูปย่อไว้ใน session_state (เก็บของสินค้าเดียวเท่านั้น)
    """
    cache = st.session_state.get("_gallery_cache")

    if cache is None or cache[0] != code:
        thumbs = [
            _compress_image_bytes(bytes(img), max_side=220, quality=75)
            for img in fetch_gallery_images(code)
            if img
        ]
        cache = (code, thumbs)
        st.session_state["_gallery_cache"] = cache

    return cache[1]


# ---------- ฟังก์ชันช่วย: ข้อมูล ----------

def code_exists(code, exclude_code=None):
    """
    เช็คว่ารหัสสินค้าซ้ำหรือไม่ (ไม่สนตัวพิมพ์เล็ก/ใหญ่ และช่องว่างหัวท้าย)
    exclude_code ใช้ตอนแก้ไข เพื่อไม่ให้นับรหัสของสินค้าตัวเอง
    """
    df = st.session_state.products

    codes = df["รหัสสินค้า"].astype(str).str.strip().str.lower()

    mask = codes == str(code).strip().lower()

    if exclude_code is not None:
        mask &= codes != str(exclude_code).strip().lower()

    return bool(mask.any())


def refresh_products():
    st.session_state.products = load_products_from_db()
    st.session_state.storefront_codes = load_storefront_product_ids()

    # ข้อมูลเปลี่ยนแล้ว ให้ดึงรูปแกลเลอรีใหม่ในครั้งถัดไป
    st.session_state.pop("_gallery_cache", None)


def _flash(message, icon="✅"):
    """
    เก็บข้อความแจ้งเตือนไว้แสดงหลัง st.rerun()
    (st.toast แล้ว rerun ทันที ข้อความมักหายก่อนผู้ใช้จะเห็น)
    ข้อความจะถูกแสดงที่ท้ายไฟล์นี้
    """
    st.session_state["flash_msg"] = (message, icon)


# =========================================================
# ป็อปอัป: เพิ่มสินค้าใหม่
# =========================================================

@st.dialog("➕ เพิ่มสินค้าใหม่")
def add_product_dialog():

    code = st.text_input("รหัสสินค้า *")
    name = st.text_input("ชื่อสินค้า *")

    # ---------- รูปภาพหลัก (โชว์หน้าร้าน) ----------

    st.write("**รูปภาพหลัก** (ใช้โชว์หน้าร้าน)")
    st.caption(
        "ถ้าไม่อัปโหลด ระบบจะใช้รูปแรกของแกลเลอรีเป็นรูปหลักให้อัตโนมัติ"
    )

    main_upload = st.file_uploader(
        "อัปโหลดรูปภาพหลัก",
        type=["png", "jpg", "jpeg", "webp"],
        key="add_main_upload",
    )

    if main_upload is not None:
        st.image(main_upload, width=150)

    st.write("")

    # ---------- รูปภาพสินค้า (แกลเลอรี) ----------

    st.write(
        f"**รูปภาพสินค้า** "
        f"(ต้องมีอย่างน้อย {MIN_GALLERY_PHOTOS} รูป)"
    )

    gallery_upload = st.file_uploader(
        "อัปโหลดรูปภาพสินค้า (เลือกได้หลายรูป)",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="add_gallery_upload",
    )

    gallery_count = len(gallery_upload) if gallery_upload else 0

    if gallery_count > 0:
        st.image(
            [f.getvalue() for f in gallery_upload],
            width=110
        )

    if gallery_count < MIN_GALLERY_PHOTOS:
        st.caption(
            f"📷 ตอนนี้มี {gallery_count} รูป "
            f"(ต้องการอย่างน้อย {MIN_GALLERY_PHOTOS} รูป)"
        )
    else:
        st.caption(
            f"✅ ครบแล้ว {gallery_count} รูป"
        )

    st.write("")

    # ---------- จำนวนสินค้า และ ราคาขาย ----------

    c1, c2 = st.columns(2)

    with c1:
        stock = st.number_input(
            "จำนวนในคลัง",
            min_value=0,
            step=1,
            value=0
        )

    with c2:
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
            width="stretch",
            type="primary"
        ):

            if not code.strip() or not name.strip():

                st.error(
                    "กรุณากรอกรหัสสินค้าและชื่อสินค้า"
                )

            elif code_exists(code.strip()):

                st.error(
                    "รหัสสินค้านี้มีอยู่แล้ว "
                    "กรุณาใช้รหัสอื่น"
                )

            elif gallery_count < MIN_GALLERY_PHOTOS:

                st.error(
                    f"กรุณาอัปโหลดรูปภาพสินค้าอย่างน้อย "
                    f"{MIN_GALLERY_PHOTOS} รูป "
                    f"(ตอนนี้มี {gallery_count} รูป)"
                )

            else:

                with st.spinner("กำลังบันทึก..."):

                    # บีบอัดรูปแกลเลอรีก่อนบันทึก
                    gallery_bytes = [
                        _compress_image_bytes(f.getvalue())
                        for f in gallery_upload
                    ]

                    # รูปหลัก: ถ้าไม่อัปโหลด ใช้รูปแรกของแกลเลอรี
                    if main_upload is not None:
                        main_bytes = _compress_image_bytes(
                            main_upload.getvalue()
                        )
                    else:
                        main_bytes = gallery_bytes[0]

                    success, error = insert_product_db(
                        code=code.strip(),
                        name=name.strip(),
                        price=float(price),
                        stock=int(stock),
                        display_qty=0,
                        main_image=main_bytes,
                        gallery_images=gallery_bytes,
                    )

                if success:

                    refresh_products()

                    _flash(
                        f"เพิ่มสินค้า {code.strip()} "
                        f"เรียบร้อยแล้ว"
                    )

                    st.rerun()

                else:

                    st.error(
                        f"บันทึกไม่สำเร็จ: {error}"
                    )

    with b2:

        if st.button(
            "ยกเลิก",
            width="stretch"
        ):

            st.rerun()


# =========================================================
# ป็อปอัป: แก้ไขสินค้า
# =========================================================

@st.dialog("✏️ แก้ไขสินค้า")
def edit_product_dialog(code):

    df = st.session_state.products

    row = df[df["รหัสสินค้า"] == code]

    if row.empty:

        if st.button("ปิด"):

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

    st.write(
        "**รูปภาพหลัก** (ใช้โชว์หน้าร้าน)"
    )

    if _is_image_bytes(row["รูปภาพ"]):

        st.image(
            _cached_thumb(bytes(row["รูปภาพ"]), 300),
            width=150
        )

    else:

        st.caption(
            "ยังไม่มีรูปภาพหลัก"
        )

    main_upload = st.file_uploader(
        "เปลี่ยนรูปภาพหลัก "
        "(อัปโหลดใหม่ถ้าต้องการเปลี่ยน)",
        type=["png", "jpg", "jpeg", "webp"],
        key="edit_main_upload",
    )

    st.write("")

    # ---------- รูปภาพสินค้าปัจจุบัน (แกลเลอรี) ----------

    existing_gallery = _get_gallery_thumbs(code)

    existing_count = len(existing_gallery)

    st.write(
        f"**รูปภาพสินค้าปัจจุบัน** "
        f"({existing_count} รูป)"
    )

    if existing_count > 0:

        st.image(
            existing_gallery,
            width=110
        )

    else:

        st.caption(
            "ยังไม่มีรูปภาพสินค้า"
        )

    new_gallery_upload = st.file_uploader(
        "เพิ่มรูปภาพสินค้าใหม่ (เลือกได้หลายรูป)",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="edit_gallery_upload",
    )

    new_gallery_count = (
        len(new_gallery_upload)
        if new_gallery_upload
        else 0
    )

    total_after_save = (
        existing_count + new_gallery_count
    )

    if total_after_save < MIN_GALLERY_PHOTOS:

        st.caption(
            f"📷 รวมแล้วจะมี {total_after_save} รูป "
            f"(ต้องการอย่างน้อย "
            f"{MIN_GALLERY_PHOTOS} รูป)"
        )

    else:

        st.caption(
            f"✅ ครบแล้ว {total_after_save} รูป"
        )

    # ---------- จำนวนสินค้า และ ราคาขาย ----------

    c1, c2 = st.columns(2)

    with c1:

        st.number_input(
            "จำนวนในคลังปัจจุบัน",
            min_value=0,
            step=1,
            value=int(row["จำนวนในคลัง"]),
            disabled=True
        )

        stock_add = st.number_input(
            "เพิ่มสินค้าเข้าคลัง",
            min_value=0,
            step=1,
            value=0
        )

    with c2:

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
            width="stretch",
            type="primary"
        ):

            if not new_code.strip() or not name.strip():

                st.error(
                    "กรุณากรอกรหัสสินค้าและชื่อสินค้า"
                )

            elif code_exists(
                new_code.strip(),
                exclude_code=code
            ):

                st.error(
                    "รหัสสินค้านี้ถูกใช้แล้ว "
                    "กรุณาใช้รหัสอื่น"
                )

            elif total_after_save < MIN_GALLERY_PHOTOS:

                st.error(
                    f"กรุณาให้มีรูปภาพสินค้ารวมอย่างน้อย "
                    f"{MIN_GALLERY_PHOTOS} รูป "
                    f"(ตอนนี้รวมแล้วมี "
                    f"{total_after_save} รูป)"
                )

            else:

                with st.spinner("กำลังบันทึก..."):

                    main_bytes = (
                        _compress_image_bytes(main_upload.getvalue())
                        if main_upload is not None
                        else None
                    )

                    new_gallery_bytes = (
                        [
                            _compress_image_bytes(f.getvalue())
                            for f in new_gallery_upload
                        ]
                        if new_gallery_upload
                        else []
                    )

                    # หมายเหตุ: stock_add คือจำนวนที่ "บวกเพิ่ม" เข้าคลัง
                    # (products.py: stock_quantity = stock_quantity + stock_add)
                    success, error = update_product_db(
                        code=code,
                        new_code=new_code.strip(),
                        name=name.strip(),
                        price=float(price),
                        stock_add=int(stock_add),
                        display_qty=int(row["จำนวนวางขายหน้าร้าน"]),
                        main_image=main_bytes,
                        new_gallery_images=new_gallery_bytes,
                    )

                if success:

                    refresh_products()

                    _flash(
                        "บันทึกการแก้ไขเรียบร้อยแล้ว"
                    )

                    st.rerun()

                else:

                    st.error(
                        f"บันทึกไม่สำเร็จ: {error}"
                    )

    with b2:

        if st.button(
            "ยกเลิก",
            width="stretch"
        ):

            st.rerun()


# =========================================================
# ป็อปอัป: ยืนยันการลบ
# =========================================================

@st.dialog("🗑️ ยืนยันการลบสินค้า")
def confirm_delete_dialog(code):

    df = st.session_state.products

    match = df[df["รหัสสินค้า"] == code]

    if match.empty:

        st.warning(
            "ไม่พบสินค้านี้แล้ว (อาจถูกลบไปก่อนหน้านี้)"
        )

        if st.button("ปิด", width="stretch"):

            st.rerun()

        return

    item = match.iloc[0]

    st.write(
        f"ต้องการลบสินค้า **{code}** "
        f"({item['ชื่อสินค้า']}) หรือไม่?"
    )

    in_stock = int(item["จำนวนในคลัง"])
    on_display = int(item["จำนวนวางขายหน้าร้าน"])

    if in_stock > 0 or on_display > 0:

        st.warning(
            f"สินค้านี้ยังมีในคลัง {in_stock} ชิ้น "
            f"และวางขายหน้าร้าน {on_display} ชิ้น"
        )

    st.caption("การลบไม่สามารถย้อนกลับได้")

    b1, b2 = st.columns(2)

    with b1:

        if st.button(
            "ยืนยัน",
            width="stretch",
            type="primary"
        ):

            success, error = delete_product_db(code)

            if success:

                refresh_products()

                _flash(
                    f"ลบสินค้า {code} แล้ว",
                    icon="🗑️"
                )

                st.rerun()

            else:

                st.error(
                    f"ลบไม่สำเร็จ: {error}"
                )

    with b2:

        if st.button(
            "ยกเลิก",
            width="stretch"
        ):

            st.rerun()


# =========================================================
# ข้อมูลหลัก
# =========================================================

def _go_page(page):
    """callback ของปุ่มเปลี่ยนหน้า (ทำงานก่อน rerun จึงเห็นผลทันที)"""
    st.session_state["inv_page"] = page


@st.fragment
def render_inventory_page():


    df = st.session_state.products


    # =========================================================
    # หัวข้อหลัก
    # =========================================================

    st.markdown(
        '<div class="main-title">📦 จัดการคลังสินค้า</div>',
        unsafe_allow_html=True
    )


    # =========================================================
    # ช่องค้นหา
    # =========================================================

    search_term = st.text_input(
        "🔍 ค้นหาสินค้า (รหัส หรือ ชื่อ)",
        ""
    )

    # ค้นหาใหม่ -> กลับไปหน้าแรก
    if st.session_state.get("_inv_last_search") != search_term:
        st.session_state["_inv_last_search"] = search_term
        st.session_state["inv_page"] = 1


    if search_term:

        # regex=False: ให้ค้นหาเป็นข้อความธรรมดา
        # (ไม่งั้นพิมพ์ ( [ + * แล้ว error ทั้งหน้า)
        mask = (
            df["รหัสสินค้า"].str.contains(
                search_term,
                case=False,
                na=False,
                regex=False
            )
            |
            df["ชื่อสินค้า"].str.contains(
                search_term,
                case=False,
                na=False,
                regex=False
            )
        )

        filtered_df = df[mask]

    else:

        filtered_df = df


    st.write("")


    # =========================================================
    # แบ่งหน้า
    # =========================================================

    total_rows = len(filtered_df)

    total_pages = max(1, math.ceil(total_rows / PAGE_SIZE))

    page = min(
        max(int(st.session_state.get("inv_page", 1)), 1),
        total_pages
    )

    st.session_state["inv_page"] = page

    start = (page - 1) * PAGE_SIZE

    page_df = filtered_df.iloc[start:start + PAGE_SIZE]


    # =========================================================
    # ตารางสินค้า
    # =========================================================

    col_widths = [
        1.0,    # รหัสสินค้า
        1.0,    # รูปภาพ
        2.0,    # ชื่อสินค้า
        1.2,    # ในคลัง
        1.3,    # หน้าร้าน
        1.2     # จัดการ
    ]

    headers = [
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

    if page_df.empty:

        if search_term:

            st.info("ไม่พบสินค้าที่ตรงกับคำค้นหา")

        else:

            st.info(
                "ยังไม่มีสินค้าในระบบ "
                "กดปุ่ม ➕ เพิ่มรายการ ด้านล่างเพื่อเริ่มต้น"
            )

    else:

        for _, row in page_df.iterrows():

            cols = st.columns(col_widths)

            # รหัสสินค้า
            cols[0].write(
                row["รหัสสินค้า"]
            )

            # รูปภาพ (ใช้รูปย่อ ไม่ส่งไฟล์ต้นฉบับไปที่เบราว์เซอร์)
            with cols[1]:

                if _is_image_bytes(row["รูปภาพ"]):

                    st.image(
                        _cached_thumb(bytes(row["รูปภาพ"]), 120),
                        width=50
                    )

                else:

                    st.caption("—")

            # ชื่อสินค้า
            cols[2].write(
                row["ชื่อสินค้า"]
            )

            # ในคลัง
            cols[3].write(
                int(row["จำนวนในคลัง"])
            )

            # หน้าร้าน
            cols[4].write(
                int(row["จำนวนวางขายหน้าร้าน"])
            )

            # จัดการ
            with cols[5]:

                edit_col, delete_col = st.columns(2)

                with edit_col:

                    if st.button(
                        "✏️",
                        key=f"edit_{row['รหัสสินค้า']}",
                        help="แก้ไขสินค้า"
                    ):

                        # เปิด popup ใหม่ทุกครั้ง -> ดึงรูปแกลเลอรีสดจาก DB
                        st.session_state.pop("_gallery_cache", None)

                        edit_product_dialog(
                            row["รหัสสินค้า"]
                        )

                with delete_col:

                    if st.button(
                        "🗑️",
                        key=f"del_{row['รหัสสินค้า']}",
                        help="ลบสินค้า"
                    ):

                        confirm_delete_dialog(
                            row["รหัสสินค้า"]
                        )


    # ---------- ปุ่มเปลี่ยนหน้า ----------

    if total_pages > 1:

        st.write("")

        prev_col, info_col, next_col = st.columns([1, 2, 1])

        with prev_col:

            st.button(
                "◀ ก่อนหน้า",
                key="inv_prev",
                disabled=page <= 1,
                on_click=_go_page,
                args=(page - 1,),
                width="stretch"
            )

        with info_col:

            st.markdown(
                f"<div style='text-align:center; padding-top:6px;'>"
                f"หน้า {page} / {total_pages} "
                f"({total_rows} รายการ)"
                f"</div>",
                unsafe_allow_html=True
            )

        with next_col:

            st.button(
                "ถัดไป ▶",
                key="inv_next",
                disabled=page >= total_pages,
                on_click=_go_page,
                args=(page + 1,),
                width="stretch"
            )


    # =========================================================
    # ปุ่มเพิ่มสินค้า
    # =========================================================

    st.write("")

    spacer, btn_col = st.columns(
        [5, 1.3]
    )

    with btn_col:

        if st.button(
            "➕ เพิ่มรายการ",
            width="stretch",
            type="primary"
        ):

            add_product_dialog()


# กันกรณีเปิดหน้านี้ก่อนที่ app.py โหลดข้อมูลเสร็จ
if (
    "products" not in st.session_state
    or "storefront_codes" not in st.session_state
):
    refresh_products()


# แสดงข้อความแจ้งเตือนที่ dialog เก็บไว้ก่อน st.rerun()
if "flash_msg" in st.session_state:
    _flash_msg, _flash_icon = st.session_state.pop("flash_msg")
    st.toast(_flash_msg, icon=_flash_icon)


render_inventory_page()
