from pathlib import Path
import requests


# =========================================================
# CONFIG
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

MODEL_DIR = BASE_DIR / "models"
MODEL_PATH = MODEL_DIR / "Model2.pt"


# เปลี่ยนเป็น GitHub Raw URL ของ Model 2
MODEL_URL = (
    "https://raw.githubusercontent.com/"
    "YOUR_USERNAME/YOUR_REPOSITORY/main/models/Model2.pt"
)

# ไฟล์โมเดลที่เล็กกว่านี้ถือว่าผิดปกติ (เช่น ได้หน้า HTML/JSON error
# แทนที่จะเป็นไฟล์ .pt จริง) ปรับได้ตามขนาดโมเดลที่ใช้จริง
MIN_MODEL_SIZE_BYTES = 1 * 1024 * 1024  # 1 MB

# raw.githubusercontent.com ไม่รองรับไฟล์ที่ไม่ผ่าน Git LFS เกินขนาดนี้
# (ประมาณ 100MB) ถ้าโมเดลใหญ่กว่านี้ต้องใช้ Git LFS หรือ GitHub Release
# แทน ค่านี้ใช้แค่เพื่อ "เตือน" ไม่ได้บล็อกการดาวน์โหลด
GITHUB_RAW_SIZE_LIMIT_BYTES = 100 * 1024 * 1024  # 100 MB


# =========================================================
# LOG
# =========================================================

def log(message: str) -> None:
    print(f"[ModelManager] {message}")


# =========================================================
# VALIDATION
# =========================================================

def _looks_like_html_or_text(head: bytes) -> bool:
    """
    เดาว่าไฟล์เป็นหน้า HTML/ข้อความ error แทนที่จะเป็นไฟล์โมเดลไบนารี
    (เช่น กรณี MODEL_URL ชี้ไปที่หน้า github.com ปกติแทน raw URL)
    """
    stripped = head.lstrip().lower()
    return stripped.startswith(b"<!doctype") or stripped.startswith(b"<html")


def validate_model_file(path: Path) -> bool:
    """
    ตรวจสอบคร่าวๆ ว่าไฟล์ที่ path นี้น่าจะเป็นไฟล์โมเดลจริง ไม่ใช่ไฟล์
    ที่ดาวน์โหลดผิดพลาด (หน้า HTML, ไฟล์ว่าง, ไฟล์ถูกตัดตอน)

    คืนค่า True ถ้าไฟล์ผ่านการตรวจสอบเบื้องต้น, False ถ้าไม่ผ่าน
    หมายเหตุ: นี่เป็นแค่ sanity check ไม่ได้รับประกันว่าไฟล์โหลดเข้า
    YOLO ได้จริง 100%
    """
    if not path.exists():
        log(f"ไฟล์ไม่พบ: {path}")
        return False

    size = path.stat().st_size

    if size < MIN_MODEL_SIZE_BYTES:
        log(
            f"ไฟล์เล็กผิดปกติ ({size} bytes) "
            f"น่าจะไม่ใช่ไฟล์โมเดลจริง: {path}"
        )
        return False

    try:
        with open(path, "rb") as file:
            head = file.read(512)
    except OSError as error:
        log(f"เปิดไฟล์เพื่อตรวจสอบไม่ได้: {error}")
        return False

    if _looks_like_html_or_text(head):
        log(f"เนื้อหาไฟล์ดูเหมือนหน้า HTML ไม่ใช่ไฟล์โมเดล: {path}")
        return False

    return True


# =========================================================
# DOWNLOAD MODEL
# =========================================================

def download_model(
    model_url: str = MODEL_URL,
    save_path: Path = MODEL_PATH,
) -> Path:

    save_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    log("กำลังดาวน์โหลด Model 2...")

    response = requests.get(
        model_url,
        stream=True,
        timeout=300,
    )

    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    if "text/html" in content_type.lower():
        raise ValueError(
            f"MODEL_URL ตอบกลับเป็น HTML (Content-Type: {content_type}) "
            f"ไม่ใช่ไฟล์โมเดล ตรวจสอบว่า MODEL_URL เป็น raw URL ที่ถูกต้อง "
            f"ไม่ใช่ลิงก์หน้า github.com ปกติ: {model_url}"
        )

    content_length = response.headers.get("Content-Length")
    if content_length is not None:
        size_hint = int(content_length)
        if size_hint > GITHUB_RAW_SIZE_LIMIT_BYTES:
            log(
                f"คำเตือน: ไฟล์มีขนาดประมาณ {size_hint / (1024 * 1024):.1f} MB "
                f"ซึ่งเกินขีดจำกัดที่ raw.githubusercontent.com รองรับตามปกติ "
                f"(~100MB สำหรับไฟล์ที่ไม่ผ่าน Git LFS) "
                f"อาจดาวน์โหลดไม่สำเร็จหรือได้ไฟล์ไม่สมบูรณ์ "
                f"พิจารณาใช้ Git LFS หรือ GitHub Release แทน"
            )

    temp_path = save_path.with_suffix(".tmp")

    try:
        with open(temp_path, "wb") as file:
            for chunk in response.iter_content(
                chunk_size=1024 * 1024
            ):
                if chunk:
                    file.write(chunk)

        if not validate_model_file(temp_path):
            raise ValueError(
                f"ไฟล์ที่ดาวน์โหลดมาไม่ผ่านการตรวจสอบ "
                f"(อาจเป็น HTML/ไฟล์ว่าง/ไฟล์เสียหาย) URL: {model_url}"
            )

        temp_path.replace(save_path)

    except BaseException:
        # ล้างไฟล์ .tmp ที่ค้างอยู่ ไม่ว่าจะล้มเหลวด้วยสาเหตุใด
        # (network error, validate ไม่ผ่าน, Ctrl+C ระหว่างดาวน์โหลด ฯลฯ)
        if temp_path.exists():
            temp_path.unlink()
        raise

    log(f"ดาวน์โหลดสำเร็จ: {save_path}")

    return save_path


# =========================================================
# GET MODEL PATH
# =========================================================

def get_model_path() -> Path:

    if MODEL_PATH.exists():
        if validate_model_file(MODEL_PATH):
            log(f"พบ Model 2 ในเครื่อง: {MODEL_PATH}")
            return MODEL_PATH

        log(
            f"ไฟล์ Model 2 ในเครื่องดูเสียหาย/ไม่สมบูรณ์ "
            f"ลบทิ้งแล้วดาวน์โหลดใหม่: {MODEL_PATH}"
        )
        MODEL_PATH.unlink()

    log("ไม่พบ Model 2 ในเครื่อง")
    return download_model()


# =========================================================
# MAIN TEST
# =========================================================

if __name__ == "__main__":

    path = get_model_path()

    print(f"Model 2 Path: {path}")
    print(f"File exists: {path.exists()}")