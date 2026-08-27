import streamlit as st
import pandas as pd

# ---------- ตั้งค่าหน้าเว็บ ----------
st.set_page_config(
    page_title="ระบบจัดการสต็อกสินค้า",
    page_icon="📦",
    layout="wide",
)

MIN_TRAIN_IMAGES = 10

# ---------- ธีมสีแดง-ขาว (CSS) ----------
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

    .danger-zone {
        border: 1px solid #d10000;
        border-radius: 8px;
        padding: 12px;
        margin-top: 10px;
        background-color: #fff5f5;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# =========================================================
# State เริ่มต้น
# =========================================================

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

                # เก็บไว้สำหรับระบบขาย/POS ในอนาคต
                "ขายออกไปแล้ว": 45,

                "รูปเทรนโมเดล": [],
            },
            {
                "รหัสสินค้า": "P002",
                "รูปภาพ": "https://via.placeholder.com/60x60.png?text=P002",
                "ชื่อสินค้า": "กางเกงยีนส์",
                "รายละเอียด": "กางเกงยีนส์ทรงขาตรง สีน้ำเงินเข้ม",
                "จำนวนในคลัง": 80,
                "จำนวนวางขายหน้าร้าน": 20,
                "ขายออกไปแล้ว": 33,
                "รูปเทรนโมเดล": [],
            },
            {
                "รหัสสินค้า": "P003",
                "รูปภาพ": "https://via.placeholder.com/60x60.png?text=P003",
                "ชื่อสินค้า": "หมวกแก๊ป",
                "รายละเอียด": "หมวกแก๊ปปรับขนาดได้ สีแดง",
                "จำนวนในคลัง": 60,
                "จำนวนวางขายหน้าร้าน": 15,
                "ขายออกไปแล้ว": 12,
                "รูปเทรนโมเดล": [],
            },
        ]
    )

if "edit_code" not in st.session_state:
    st.session_state.edit_code = None


# =========================================================
# ฟังก์ชันช่วย
# =========================================================

def get_single_image_value(uploaded_file, url_text, fallback=None):
    """
    คืนค่ารูปภาพ
    - ถ้ามีไฟล์อัปโหลด ใช้ไฟล์
    - ถ้ามี URL ใช้ URL
    - ถ้าไม่มี ใช้ fallback
    """
    if uploaded_file is not None:
        return uploaded_file.getvalue()

    if url_text:
        return url_text

    return fallback


def code_exists(code, exclude_code=None):
    df = st.session_state.products

    mask = df["รหัสสินค้า"] == code

    if exclude_code is not None:
        mask &= df["รหัสสินค้า"] != exclude_code

    return mask.any()


# =========================================================
# ป็อปอัป: เพิ่มสินค้าใหม่
# =========================================================

@st.dialog("➕ เพิ่มสินค้าใหม่")
def add_product_dialog():

    code = st.text_input("รหัสสินค้า *")

    name = st.text_input("ชื่อสินค้า *")

    detail = st.text_area("รายละเอียด")

    # ---------- รูปภาพสินค้า ----------

    st.write("รูปภาพสินค้า")

    upload = st.file_uploader(
        "อัปโหลดรูปภาพ",
        type=["png", "jpg", "jpeg", "webp"],
        key="add_upload",
    )

    url = st.text_input(
        "หรือวางลิงก์รูปภาพ (URL)",
        key="add_url",
    )

    preview = get_single_image_value(
        upload,
        url
    )

    if preview is not None:
        st.image(
            preview,
            width=80
        )

    # ---------- จำนวนสินค้า ----------

    c1, c2 = st.columns(2)

    with c1:

        stock = st.number_input(
            "จำนวนในคลัง",
            min_value=0,
            step=1,
            value=0,
        )

    with c2:

        display_qty = st.number_input(
            "จำนวนวางขายหน้าร้าน",
            min_value=0,
            step=1,
            value=0,
        )

    st.caption(
        "ยอดขายจะถูกบันทึกจากระบบขายสินค้า"
    )

    st.write("")

    # ---------- ปุ่ม ----------

    b1, b2 = st.columns(2)

    with b1:

        if st.button(
            "💾 บันทึก",
            use_container_width=True,
            type="primary",
        ):

            if not code.strip() or not name.strip():

                st.error(
                    "กรุณากรอกรหัสสินค้าและชื่อสินค้า"
                )

            elif code_exists(code.strip()):

                st.error(
                    "รหัสสินค้านี้มีอยู่แล้ว กรุณาใช้รหัสอื่น"
                )

            else:

                new_row = {
                    "รหัสสินค้า": code.strip(),

                    "รูปภาพ": get_single_image_value(
                        upload,
                        url,
                        fallback="https://via.placeholder.com/60x60.png?text=No+Image",
                    ),

                    "ชื่อสินค้า": name.strip(),

                    "รายละเอียด": detail.strip(),

                    "จำนวนในคลัง": int(stock),

                    "จำนวนวางขายหน้าร้าน": int(display_qty),

                    # สินค้าใหม่ยังไม่มียอดขาย
                    "ขายออกไปแล้ว": 0,

                    "รูปเทรนโมเดล": [],
                }

                st.session_state.products = pd.concat(
                    [
                        st.session_state.products,
                        pd.DataFrame([new_row]),
                    ],
                    ignore_index=True,
                )

                st.toast(
                    f"เพิ่มสินค้า {code.strip()} เรียบร้อยแล้ว",
                    icon="✅",
                )

                st.rerun()

    with b2:

        if st.button(
            "ยกเลิก",
            use_container_width=True,
        ):

            st.rerun()


# =========================================================
# ป็อปอัป: แก้ไขสินค้า
# =========================================================

@st.dialog("✏️ แก้ไขสินค้า")
def edit_product_dialog(code):

    df = st.session_state.products

    match = df[
        df["รหัสสินค้า"] == code
    ]

    if match.empty:

        st.error(
            "ไม่พบสินค้านี้ในระบบแล้ว"
        )

        if st.button("ปิด"):

            st.session_state.edit_code = None

            st.rerun()

        return

    row = match.iloc[0]

    # ---------- ข้อมูลสินค้า ----------

    new_code = st.text_input(
        "รหัสสินค้า *",
        value=row["รหัสสินค้า"],
    )

    name = st.text_input(
        "ชื่อสินค้า *",
        value=row["ชื่อสินค้า"],
    )

    detail = st.text_area(
        "รายละเอียด",
        value=row["รายละเอียด"],
    )

    # ---------- จำนวนสินค้า ----------

    c1, c2 = st.columns(2)

    with c1:

        stock = st.number_input(
            "จำนวนในคลัง",
            min_value=0,
            step=1,
            value=int(row["จำนวนในคลัง"]),
        )

    with c2:

        display_qty = st.number_input(
            "จำนวนวางขายหน้าร้าน",
            min_value=0,
            step=1,
            value=int(
                row["จำนวนวางขายหน้าร้าน"]
            ),
        )

    st.info(
        "ยอดขายจะถูกบันทึกจากระบบขายสินค้า "
        "และไม่สามารถแก้ไขจากหน้าคลังได้"
    )

    # =====================================================
    # รูปเทรนโมเดล AI
    # =====================================================

    st.markdown("---")

    st.write(
        "**รูปภาพสำหรับเทรนโมเดล AI**"
    )

    st.caption(
        "ให้พนักงานร้านถ่ายรูปสินค้าจากมือถือ/กล้อง "
        "แล้วอัปโหลดเข้ามาที่นี่ "
        f"ต้องมีอย่างน้อย {MIN_TRAIN_IMAGES} รูปต่อสินค้า "
        "เพื่อนำไปอัปเดตโมเดลจดจำสินค้า"
    )

    existing_train_images = row["รูปเทรนโมเดล"]

    if not isinstance(
        existing_train_images,
        list,
    ):
        existing_train_images = []

    # ---------- รูปที่มีอยู่แล้ว ----------

    if existing_train_images:

        st.caption(
            f"ตอนนี้มีรูปเทรนอยู่แล้ว "
            f"{len(existing_train_images)} รูป"
        )

        preview_cols = st.columns(6)

        for i, img in enumerate(
            existing_train_images[:6]
        ):

            with preview_cols[i % 6]:

                st.image(
                    img,
                    width=55,
                )

    else:

        st.caption(
            "ยังไม่มีรูปเทรนโมเดลสำหรับสินค้านี้"
        )

    # ---------- อัปโหลดรูปชุดใหม่ ----------

    train_uploads = st.file_uploader(
        f"อัปโหลดรูปภาพชุดใหม่ "
        f"(อย่างน้อย {MIN_TRAIN_IMAGES} รูป — "
        "อัปโหลดแล้วจะแทนที่ชุดเดิม)",
        type=[
            "png",
            "jpg",
            "jpeg",
            "webp",
        ],
        accept_multiple_files=True,
        key="edit_train_images",
    )

    if train_uploads:

        st.caption(
            f"เลือกไว้ {len(train_uploads)} รูป"
        )

        if len(train_uploads) < MIN_TRAIN_IMAGES:

            st.warning(
                f"ต้องอัปโหลดอย่างน้อย "
                f"{MIN_TRAIN_IMAGES} รูป "
                f"(ตอนนี้มี {len(train_uploads)} รูป) "
                "ระบบจะยังไม่บันทึกรูปชุดนี้ "
                "จนกว่าจะครบจำนวน"
            )

        else:

            preview_cols2 = st.columns(6)

            for i, img in enumerate(
                train_uploads[:6]
            ):

                with preview_cols2[i % 6]:

                    st.image(
                        img,
                        width=55,
                    )

    st.write("")

    # =====================================================
    # ปุ่มบันทึก / ยกเลิก
    # =====================================================

    b1, b2 = st.columns(2)

    with b1:

        if st.button(
            "💾 บันทึกการแก้ไข",
            use_container_width=True,
            type="primary",
        ):

            if not new_code.strip() or not name.strip():

                st.error(
                    "กรุณากรอกรหัสสินค้าและชื่อสินค้า"
                )

            elif code_exists(
                new_code.strip(),
                exclude_code=code,
            ):

                st.error(
                    "รหัสสินค้านี้ถูกใช้แล้ว "
                    "กรุณาใช้รหัสอื่น"
                )

            elif (
                train_uploads
                and len(train_uploads) < MIN_TRAIN_IMAGES
            ):

                st.error(
                    f"กรุณาอัปโหลดรูปเทรนโมเดลอย่างน้อย "
                    f"{MIN_TRAIN_IMAGES} รูป "
                    "หรือเว้นว่างไว้เพื่อไม่เปลี่ยนแปลง"
                )

            else:

                idx = df.index[
                    df["รหัสสินค้า"] == code
                ][0]

                # ---------- อัปเดตข้อมูล ----------

                st.session_state.products.loc[
                    idx,
                    "รหัสสินค้า",
                ] = new_code.strip()

                st.session_state.products.loc[
                    idx,
                    "ชื่อสินค้า",
                ] = name.strip()

                st.session_state.products.loc[
                    idx,
                    "รายละเอียด",
                ] = detail.strip()

                st.session_state.products.loc[
                    idx,
                    "จำนวนในคลัง",
                ] = int(stock)

                st.session_state.products.loc[
                    idx,
                    "จำนวนวางขายหน้าร้าน",
                ] = int(display_qty)

                # ------------------------------------------------
                # ไม่แก้ "ขายออกไปแล้ว"
                # เพราะข้อมูลนี้ควรมาจากระบบขาย
                # ------------------------------------------------

                # ---------- อัปเดตรูปเทรน ----------

                if (
                    train_uploads
                    and len(train_uploads) >= MIN_TRAIN_IMAGES
                ):

                    image_bytes_list = [
                        f.getvalue()
                        for f in train_uploads
                    ]

                    st.session_state.products.at[
                        idx,
                        "รูปเทรนโมเดล",
                    ] = image_bytes_list

                    # ใช้รูปแรกเป็นรูปหลักของสินค้า
                    st.session_state.products.at[
                        idx,
                        "รูปภาพ",
                    ] = image_bytes_list[0]

                st.session_state.edit_code = None

                st.toast(
                    "บันทึกการแก้ไขเรียบร้อยแล้ว",
                    icon="✅",
                )

                st.rerun()

    with b2:

        if st.button(
            "ยกเลิก",
            use_container_width=True,
        ):

            st.session_state.edit_code = None

            st.rerun()

    # =====================================================
    # โซนลบสินค้า
    # =====================================================

    st.markdown(
        '<div class="danger-zone">',
        unsafe_allow_html=True,
    )

    st.write(
        "⚠️ **โซนอันตราย**"
    )

    confirm_del = st.checkbox(
        "ฉันต้องการลบสินค้านี้ออกจากระบบถาวร",
        key=f"confirm_del_{code}",
    )

    if st.button(
        "🗑️ ลบสินค้านี้",
        use_container_width=True,
        disabled=not confirm_del,
    ):

        st.session_state.products = (
            st.session_state.products[
                st.session_state.products[
                    "รหัสสินค้า"
                ] != code
            ]
            .reset_index(drop=True)
        )

        st.session_state.edit_code = None

        st.toast(
            f"ลบสินค้า {code} แล้ว",
            icon="🗑️",
        )

        st.rerun()

    st.markdown(
        "</div>",
        unsafe_allow_html=True,
    )


# =========================================================
# ข้อมูลหลัก
# =========================================================

df = st.session_state.products


# =========================================================
# หัวข้อหลัก
# =========================================================

st.markdown(
    '<div class="main-title">'
    '📦 ระบบจัดการคลังสินค้า'
    '</div>',
    unsafe_allow_html=True,
)


# =========================================================
# การ์ดสรุปตัวเลข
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
            <h3>จำนวนสินค้าในคลัง</h3>
            <p>{total_in_stock:,}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


with col2:

    st.markdown(
        f"""
        <div class="metric-card">
            <h3>วางขายหน้าร้าน</h3>
            <p>{total_on_display:,}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


with col3:

    st.markdown(
        f"""
        <div class="metric-card">
            <h3>รายการสินค้า</h3>
            <p>{total_products:,}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


st.write("")


# =========================================================
# ค้นหาสินค้า
# =========================================================

search_term = st.text_input(
    "🔍 ค้นหาสินค้า (รหัส หรือ ชื่อสินค้า)",
    "",
)


if search_term:

    mask = (
        df["รหัสสินค้า"].str.contains(
            search_term,
            case=False,
            na=False,
        )
        |
        df["ชื่อสินค้า"].str.contains(
            search_term,
            case=False,
            na=False,
        )
    )

    filtered_df = df[mask]

else:

    filtered_df = df


st.write("")


# =========================================================
# ตารางสินค้า
# =========================================================

# ลำดับ
# รหัส
# รูป
# ชื่อสินค้า
# ในคลัง
# หน้าร้าน
# จัดการ

col_widths = [
    0.5,
    1,
    1,
    2.4,
    1.2,
    1.3,
    1.0,
]

headers = [
    "ลำดับ",
    "รหัส",
    "รูป",
    "ชื่อสินค้า",
    "ในคลัง",
    "หน้าร้าน",
    "จัดการ",
]


# ---------- หัวตาราง ----------

header_cols = st.columns(
    col_widths
)

for c, h in zip(
    header_cols,
    headers,
):

    c.markdown(
        f'<div class="row-header">{h}</div>',
        unsafe_allow_html=True,
    )


# ---------- ข้อมูลในตาราง ----------

if filtered_df.empty:

    st.info(
        "ไม่พบสินค้าที่ตรงกับคำค้นหา"
    )

else:

    for display_idx, (_, row) in enumerate(
        filtered_df
        .reset_index(drop=True)
        .iterrows(),
        start=1,
    ):

        cols = st.columns(
            col_widths
        )

        # ---------- ลำดับ ----------

        cols[0].write(
            display_idx
        )

        # ---------- รหัส ----------

        cols[1].write(
            row["รหัสสินค้า"]
        )

        # ---------- รูป ----------

        with cols[2]:

            if row["รูปภาพ"] is not None:

                st.image(
                    row["รูปภาพ"],
                    width=50,
                )

        # ---------- ชื่อ ----------

        cols[3].write(
            row["ชื่อสินค้า"]
        )

        # ---------- ในคลัง ----------

        cols[4].write(
            int(
                row["จำนวนในคลัง"]
            )
        )

        # ---------- หน้าร้าน ----------

        cols[5].write(
            int(
                row["จำนวนวางขายหน้าร้าน"]
            )
        )

        # ---------- จัดการ ----------

        with cols[6]:

            if st.button(
                "✏️",
                key=f"edit_{row['รหัสสินค้า']}",
                help="แก้ไขสินค้า",
            ):

                st.session_state.edit_code = (
                    row["รหัสสินค้า"]
                )

                st.rerun()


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

        st.session_state.edit_code = None

        add_product_dialog()


# =========================================================
# เปิดป็อปอัปแก้ไข
# =========================================================

if st.session_state.edit_code is not None:

    edit_product_dialog(
        st.session_state.edit_code
    )
