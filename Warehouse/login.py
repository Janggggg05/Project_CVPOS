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

    if username in admins:
        user_id, hashed = admins[username]

        if bcrypt.checkpw(
            password.encode(),
            hashed.encode()
        ):
            return user_id

    return None

    h = st.secrets["admin1"]["password_hash"]
    st.write("DEBUG type:", type(h))
    st.write("DEBUG length:", len(h))
    st.write("DEBUG prefix:", h[:7])       # ควรเป็น $2b$12$ หรือ $2a$/$2y$ ตามด้วยรอบ
    st.write("DEBUG has b-prefix bug:", h.startswith("b'") or h.startswith('b"'))
    st.write("DEBUG has whitespace:", h != h.strip())
    
def logout():
    st.session_state["authenticated"] = False
    st.session_state.pop("user_id", None)
    st.session_state.pop("products", None)
    st.rerun()
