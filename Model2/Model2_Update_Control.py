"""หน้า Local สำหรับกดอัปเดต Model 2 และดู Progress

รันจากโฟลเดอร์ Model2:
    streamlit run Model2_Update_Control.py

หมายเหตุ: ไฟล์นี้ต้องรันบนเครื่องเดียวกับ Model 1, Dataset และ Python environment
ไม่สามารถให้ Streamlit Cloud ไปสั่งเทรนโมเดลในคอมส่วนตัวได้โดยตรง
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
TRAIN_SCRIPT = BASE_DIR / "Train_Model2.py"
STATUS_FILE = BASE_DIR / "model2_status.json"
MODEL_FILE = BASE_DIR / "models" / "Model2_latest.pt"

st.set_page_config(page_title="V-POS | Update Model 2", page_icon="🤖", layout="centered")
st.title("🤖 อัปเดต Model 2")
st.caption("Local control panel: ใช้บนเครื่องที่มี Model 1 และ Python environment ของ V-POS")


def read_status():
    if not STATUS_FILE.exists():
        return {"progress": 0, "stage": "idle", "message": "ยังไม่มีการอัปเดต", "success": False, "error": ""}
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"progress": 0, "stage": "unknown", "message": "อ่านสถานะไม่ได้", "success": False, "error": ""}


status = read_status()
st.metric("สถานะล่าสุด", status.get("message", "-"))
st.progress(int(status.get("progress", 0)) / 100)
st.write(f"ความคืบหน้า: **{status.get('progress', 0)}%**")

if MODEL_FILE.exists():
    st.success(f"Model ล่าสุด: `{MODEL_FILE}`")
else:
    st.info("ยังไม่พบ Model2_latest.pt")

if status.get("stage") == "failed":
    st.error(status.get("error") or "ไม่ทราบสาเหตุของข้อผิดพลาด")
elif status.get("success"):
    st.success("✅ Model 2 อัปเดตเสร็จแล้ว")

if "process" not in st.session_state:
    st.session_state.process = None

running = st.session_state.process is not None and st.session_state.process.poll() is None

if running:
    st.warning("กำลังอัปเดตอยู่ ห้ามปิดหน้าต่าง Terminal ที่กำลังทำงาน")
    time.sleep(1)
    st.rerun()

if st.button("🚀 เริ่มอัปเดต Model 2", type="primary", use_container_width=True, disabled=running):
    if not TRAIN_SCRIPT.exists():
        st.error(f"ไม่พบไฟล์: {TRAIN_SCRIPT}")
    else:
        st.session_state.process = subprocess.Popen(
            [sys.executable, str(TRAIN_SCRIPT)],
            cwd=str(BASE_DIR),
        )
        st.rerun()

if st.button("🔄 รีเฟรชสถานะ", use_container_width=True):
    st.rerun()
