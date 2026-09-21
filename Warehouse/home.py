import streamlit as st
import subprocess
import sys
import re
import shutil
from datetime import datetime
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
            use_container_width=True,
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

                main_bytes = (
                    main_upload.getvalue()
                    if main_upload is not None
                    else None
                )

                gallery_bytes = [
                    f.getvalue()
                    for f in gallery_upload
                ]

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

                    st.toast(
                        f"เพิ่มสินค้า {code.strip()} "
                        f"เรียบร้อยแล้ว",
                        icon="✅"
                    )

                    st.rerun()

                else:

                    st.error(
                        f"บันทึกไม่สำเร็จ: {error}"
                    )

    with b2:

        if st.button(
            "ยกเลิก",
            use_container_width=True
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

    if row["รูปภาพ"] is not None:

        st.image(
            row["รูปภาพ"],
            width=150
        )

    main_upload = st.file_uploader(
        "เปลี่ยนรูปภาพหลัก "
        "(อัปโหลดใหม่ถ้าต้องการเปลี่ยน)",
        type=["png", "jpg", "jpeg", "webp"],
        key="edit_main_upload",
    )

    st.write("")

    # ---------- รูปภาพสินค้าปัจจุบัน (แกลเลอรี) ----------

    existing_gallery = fetch_gallery_images(code)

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
            use_container_width=True,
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

                main_bytes = (
                    main_upload.getvalue()
                    if main_upload is not None
                    else None
                )

                new_gallery_bytes = (
                    [
                        f.getvalue()
                        for f in new_gallery_upload
                    ]
                    if new_gallery_upload
                    else []
                )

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

                    st.toast(
                        "บันทึกการแก้ไขเรียบร้อยแล้ว",
                        icon="✅"
                    )

                    st.rerun()

                else:

                    st.error(
                        f"บันทึกไม่สำเร็จ: {error}"
                    )

    with b2:

        if st.button(
            "ยกเลิก",
            use_container_width=True
        ):

            st.rerun()


# =========================================================
# ป็อปอัป: ยืนยันการลบ
# =========================================================

@st.dialog("🗑️ ยืนยันการลบสินค้า")
def confirm_delete_dialog(code):

    st.write(
        "ต้องการลบสินค้าหรือไม่?"
    )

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

                st.toast(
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
            use_container_width=True
        ):

            st.rerun()


def run_model2_update_with_progress(update_model_path: Path):
    """รัน Update_Model2.py พร้อมแสดงความคืบหน้าและเก็บ Model 2 รุ่นล่าสุด"""
    progress = st.progress(0, text="กำลังเตรียมอัปเดต Model 2...")
    status_box = st.empty()

    command = [sys.executable, str(update_model_path)]

    try:
        process = subprocess.Popen(
            command,
            cwd=str(update_model_path.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )

        current_progress = 5
        progress.progress(current_progress, text="กำลังเริ่มต้นโปรแกรม...")

        for raw_line in process.stdout:
            line = raw_line.strip()
            if not line:
                continue

            status_box.caption(line[-240:])

            if "กำลังดึง Dataset" in line:
                current_progress = max(current_progress, 10)
            elif "พบสินค้าที่มีรูปภาพ" in line:
                current_progress = max(current_progress, 20)
            elif "กำลังประมวลผล" in line:
                current_progress = max(current_progress, 35)
            elif "เตรียม Crop เสร็จ" in line:
                current_progress = max(current_progress, 55)
            elif "สร้าง YOLO Dataset เสร็จ" in line:
                current_progress = max(current_progress, 65)
            elif "เริ่ม Train Model 2" in line:
                current_progress = max(current_progress, 70)
            elif "Train Model 2 เสร็จแล้ว" in line:
                current_progress = 98

            # รองรับข้อความ epoch ของ Ultralytics เช่น 12/100 หรือ 12/150
            match = re.search(r"(\d+)\s*/\s*(\d+)", line)
            if match and current_progress >= 70:
                epoch = int(match.group(1))
                total = max(1, int(match.group(2)))
                train_progress = 70 + int((epoch / total) * 28)
                current_progress = max(current_progress, min(98, train_progress))

            progress.progress(
                min(99, current_progress),
                text=f"กำลังอัปเดต Model 2... {min(99, current_progress)}%",
            )

        return_code = process.wait()

        if return_code != 0:
            progress.progress(100, text="อัปเดตไม่สำเร็จ")
            st.error(
                "การอัปเดต Model 2 ไม่สำเร็จ "
                f"(รหัสข้อผิดพลาด: {return_code}) ดูข้อความด้านบนเพื่อหาสาเหตุ"
            )
            return False

        # หา best.pt จากผลการ Train แล้วเก็บเป็นรุ่นล่าสุดและสำรองแบบมีเวลา
        run_weights = (
            update_model_path.parent
            / "tranmodel"
            / "runs"
            / "model2"
            / "weights"
            / "best.pt"
        )

        if not run_weights.exists():
            progress.progress(100, text="Train เสร็จ แต่ไม่พบไฟล์ best.pt")
            st.warning(
                "Train เสร็จแล้ว แต่ไม่พบไฟล์ best.pt ที่คาดไว้: "
                f"{run_weights}"
            )
            return False

        models_dir = update_model_path.parent / "models"
        models_dir.mkdir(parents=True, exist_ok=True)

        latest_path = models_dir / "Model2_latest.pt"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = models_dir / f"Model2_{timestamp}.pt"

        shutil.copy2(run_weights, latest_path)
        shutil.copy2(run_weights, backup_path)

        progress.progress(100, text="อัปเดต Model 2 เสร็จสมบูรณ์ 100%")
        st.success(
            "✅ อัปเดต Model 2 เสร็จแล้ว! "
            f"\n\nไฟล์ล่าสุด: `{latest_path.name}`"
        )
        st.toast("อัปเดต Model 2 เสร็จแล้ว", icon="✅")
        return True

    except Exception as exc:
        progress.progress(100, text="เกิดข้อผิดพลาดระหว่างอัปเดต")
        st.error(f"ไม่สามารถอัปเดต Model 2 ได้: {exc}")
        return False


# =========================================================
# ข้อมูลหลัก
# =========================================================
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

    if not filtered_df.empty:

        for _, row in filtered_df.iterrows():

            cols = st.columns(col_widths)

            # รหัสสินค้า
            cols[0].write(
                row["รหัสสินค้า"]
            )

            # รูปภาพ
            with cols[1]:

                if row["รูปภาพ"] is not None:

                    st.image(
                        row["รูปภาพ"],
                        width=50
                    )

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


    # =========================================================
    # ปุ่มเพิ่มสินค้า
    # =========================================================

    st.write("")

    spacer, add_col, update_model_col = st.columns(
        [3.8, 1.3, 1.8]
    )

    with add_col:

        if st.button(
            "➕ เพิ่มรายการ",
            use_container_width=True,
            type="primary"
        ):
            add_product_dialog()

    with update_model_col:

        if st.button(
            "🔄 อัพเดทโมเดล",
            use_container_width=True,
            type="primary"
        ):
            project_root = Path(__file__).resolve().parents[1]
            update_model_path = project_root / "Model2" / "Update_Model2.py"

            if not update_model_path.exists():
                st.error(
                    f"ไม่พบไฟล์ {update_model_path.name} "
                    "ในโฟลเดอร์เดียวกับ home.py"
                )
            else:
                run_model2_update_with_progress(update_model_path)



render_inventory_page()
