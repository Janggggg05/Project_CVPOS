import bcrypt
import streamlit as st


def login():
    st.markdown(
        "<h1 style='text-align: center;'>Welcome to V-POS!</h1>",
        unsafe_allow_html=True
    )

    col1, col2, col3 = st.columns([10, 5, 10])

    with col2:
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        login_bt = st.button("Login", width="stretch")

    if login_bt:
        user_id = verify_login(username, password)

        if user_id:
            st.session_state["authenticated"] = True
            st.session_state["user_id"] = user_id
            st.rerun()
        else:
            st.error("Login failed")


def _debug_check_secret_hash(secret_key: str):
    """
    DEBUG ชั่วคราว — เรียกครั้งเดียวเพื่อดูว่า hash ใน secrets.toml
    หน้าตาถูกต้องไหม ไม่โชว์ hash เต็ม (เพื่อความปลอดภัย)
    ลบฟังก์ชันนี้กับจุดที่เรียกออกหลังแก้ปัญหาเสร็จแล้ว
    """
    h = st.secrets[secret_key]["password_hash"]

    st.write(f"DEBUG [{secret_key}] type:", type(h).__name__)
    st.write(f"DEBUG [{secret_key}] length:", len(h))
    st.write(f"DEBUG [{secret_key}] prefix:", repr(h[:7]))
    st.write(
        f"DEBUG [{secret_key}] has b-prefix bug:",
        h.startswith("b'") or h.startswith('b"'),
    )
    st.write(
        f"DEBUG [{secret_key}] has stray whitespace:",
        h != h.strip(),
    )
    st.write("---")


def verify_login(username, password):
    admins = {
        st.secrets["admin1"]["username"]: (
            1,
            st.secrets["admin1"]["password_hash"]
        ),
        st.secrets["admin2"]["username"]: (
            2,
            st.secrets["admin2"]["password_hash"]
        ),
    }

    if username not in admins:
        return None

    user_id, hashed = admins[username]

    # หมายเหตุ: .strip() กันเคส copy-paste เผลอติดขึ้นบรรทัดใหม่
    # หรือช่องว่างท้ายค่ามาด้วยตอนวางลง secrets.toml
    hashed = (hashed or "").strip()

    try:
        if bcrypt.checkpw(password.encode(), hashed.encode()):
            return user_id

    except ValueError as e:
        # hash ใน secrets.toml ผิด format (ไม่ใช่ bcrypt hash ที่ถูกต้อง)
        # เดิมโค้ดปล่อยให้ ValueError หลุดขึ้นไปจนแอปทั้งหน้าพัง
        # ตอนนี้ log ไว้ฝั่งเซิร์ฟเวอร์แทน แล้วให้ผู้ใช้เห็นแค่
        # "Login failed" ตามปกติ
        print(f"[verify_login] invalid hash format for user '{username}': {e}")
        return None

    return None

def _debug_check_secret_hash(secret_key: str):
    h = st.secrets[secret_key]["password_hash"]

    st.write(f"DEBUG [{secret_key}] type:", type(h).__name__)
    st.write(f"DEBUG [{secret_key}] length:", len(h))
    st.write(f"DEBUG [{secret_key}] prefix:", repr(h[:7]))
    st.write(
        f"DEBUG [{secret_key}] has b-prefix bug:",
        h.startswith("b'") or h.startswith('b"'),
    )
    st.write(
        f"DEBUG [{secret_key}] has stray whitespace:",
        h != h.strip(),
    )
    st.write("---")


_debug_check_secret_hash("admin1")
_debug_check_secret_hash("admin2")


def logout():
    st.session_state["authenticated"] = False
    st.session_state.pop("user_id", None)
    st.session_state.pop("products", None)
    st.rerun()
