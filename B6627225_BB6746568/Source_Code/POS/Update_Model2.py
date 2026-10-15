from __future__ import annotations

import argparse
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from Warehouse.connect_db import get_connection
except ImportError as error:
    raise ImportError(
        f"Import Warehouse.connect_db ไม่สำเร็จ (PROJECT_ROOT={PROJECT_ROOT}) "
        f"สคริปต์นี้สมมติว่าตัวเองอยู่ในโฟลเดอร์ย่อยขั้นเดียวใต้ root โปรเจกต์ "
        f"ที่มีโฟลเดอร์ Warehouse/connect_db.py อยู่ ถ้าย้ายไฟล์นี้ไปที่อื่น "
        f"ให้ปรับ PROJECT_ROOT ให้ชี้ถูกที่: {error}"
    ) from error


BASE_DIR = Path(__file__).resolve().parent

MODEL1_PATH = PROJECT_ROOT / "POS" / "Model1_OBB.pt"

MODEL2_BASE_MODEL = "yolov8s.pt"

DATASET_ROOT = BASE_DIR / "SQL_DATASET"

SQL_FETCH_BATCH_SIZE = 20

PRUNE_DELETED = True

CROP_LOGIC_VERSION = 2

TRANMODEL_ROOT = BASE_DIR / "tranmodel"

CROPS_ROOT = TRANMODEL_ROOT / "crops"
YOLO_ROOT = TRANMODEL_ROOT / "yolo_dataset"
DATA_YAML = YOLO_ROOT / "data.yaml"

CONF_THRESHOLD = 0.50
IMAGE_SIZE = 640

def _default_device():
    try:
        import torch

        return 0 if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


EPOCHS = 100
BATCH = 16
PATIENCE = 20
DEVICE = _default_device()

WORKERS = 0

TRAIN_RATIO = 0.70
VAL_RATIO = 0.20
TEST_RATIO = 0.10

RANDOM_SEED = 42

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".bmp",
}

CROP_SIGNATURE_FILE = CROPS_ROOT / ".crop_signature"


def _apply_output_dir(output_dir: Path) -> None:
    global BASE_DIR, DATASET_ROOT, TRANMODEL_ROOT
    global CROPS_ROOT, YOLO_ROOT, DATA_YAML, CROP_SIGNATURE_FILE

    BASE_DIR = Path(output_dir).expanduser().resolve()
    BASE_DIR.mkdir(parents=True, exist_ok=True)

    DATASET_ROOT = BASE_DIR / "SQL_DATASET"
    TRANMODEL_ROOT = BASE_DIR / "tranmodel"
    CROPS_ROOT = TRANMODEL_ROOT / "crops"
    YOLO_ROOT = TRANMODEL_ROOT / "yolo_dataset"
    DATA_YAML = YOLO_ROOT / "data.yaml"
    CROP_SIGNATURE_FILE = CROPS_ROOT / ".crop_signature"


def _image_bytes_to_jpg(image_data: bytes, output_path: Path) -> bool:
    try:
        buffer = np.frombuffer(image_data, dtype=np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)

        if image is None or image.size == 0:
            return False

        output_path.parent.mkdir(parents=True, exist_ok=True)

        temp_path = output_path.with_name(f"{output_path.stem}.part.jpg")
        ok = cv2.imwrite(
            str(temp_path),
            image,
            [int(cv2.IMWRITE_JPEG_QUALITY), 95],
        )

        if not ok:
            temp_path.unlink(missing_ok=True)
            return False

        temp_path.replace(output_path)
        return True
    except Exception as error:
        log(f"แปลงรูปภาพไม่สำเร็จ: {error}")
        return False


def prune_deleted_images(expected_paths: set[Path]) -> int:
    removed = 0

    for image_path in list_images(DATASET_ROOT):
        if image_path not in expected_paths:
            image_path.unlink(missing_ok=True)
            removed += 1

    for folder in DATASET_ROOT.iterdir():
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    return removed


def sync_dataset_from_sql() -> int:
    log("กำลังตรวจสอบรูปใหม่จาก SQL...")

    conn = get_connection()
    if conn is None:
        raise ConnectionError(
            "เชื่อมต่อฐานข้อมูลไม่สำเร็จ กรุณาตรวจสอบ Streamlit secrets "
            "หรือการตั้งค่าฐานข้อมูลใน Warehouse/connect_db.py"
        )

    DATASET_ROOT.mkdir(parents=True, exist_ok=True)

    for leftover in DATASET_ROOT.rglob("*.part.jpg"):
        leftover.unlink(missing_ok=True)

    saved_count = 0
    skipped_count = 0
    reported_products: set[str] = set()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT
                pi.image_id,
                pi.product_id
            FROM product_images AS pi
            INNER JOIN products AS p
                ON p.product_id = pi.product_id
            WHERE pi.image_data IS NOT NULL
            ORDER BY pi.product_id, pi.sort_order, pi.image_id
            """
        )
        image_refs = cursor.fetchall()

        if not image_refs:
            raise RuntimeError(
                "ไม่พบรูปภาพใน product_images (ไม่แตะ Dataset เดิม)"
            )

        expected_paths: set[Path] = set()
        new_refs: list[tuple] = []

        for image_id, product_id in image_refs:
            image_path = DATASET_ROOT / str(product_id) / f"image_{image_id}.jpg"
            expected_paths.add(image_path)

            if not image_path.exists():
                new_refs.append((image_id, product_id))

        log(
            f"ใน SQL มี {len(image_refs)} รูป, "
            f"มีในเครื่องแล้ว {len(image_refs) - len(new_refs)} รูป, "
            f"รูปใหม่ {len(new_refs)} รูป"
        )

        total_new = len(new_refs)
        processed = 0
        print(f"[PROGRESS] {processed}/{total_new}", flush=True)

        for start in range(0, len(new_refs), SQL_FETCH_BATCH_SIZE):
            batch = new_refs[start:start + SQL_FETCH_BATCH_SIZE]
            product_by_image = {
                image_id: product_id for image_id, product_id in batch
            }

            placeholders = ", ".join(["%s"] * len(product_by_image))
            cursor.execute(
                f"""
                SELECT image_id, image_data
                FROM product_images
                WHERE image_id IN ({placeholders})
                """,
                tuple(product_by_image.keys()),
            )

            for image_id, image_data in cursor.fetchall():
                product_id = product_by_image[image_id]

                if image_data is None:
                    skipped_count += 1
                    processed += 1
                    print(f"[PROGRESS] {processed}/{total_new}", flush=True)
                    continue

                if isinstance(image_data, memoryview):
                    image_data = image_data.tobytes()
                else:
                    image_data = bytes(image_data)

                output_path = (
                    DATASET_ROOT / str(product_id) / f"image_{image_id}.jpg"
                )

                if _image_bytes_to_jpg(image_data, output_path):
                    saved_count += 1

                    product_key = str(product_id)
                    if product_key not in reported_products:
                        reported_products.add(product_key)
                        print(f"[PRODUCT] {product_key}", flush=True)
                else:
                    skipped_count += 1
                    log(
                        f"ข้ามรูปภาพที่อ่านไม่ได้: "
                        f"product_id={product_id}, image_id={image_id}"
                    )

                processed += 1
                print(f"[PROGRESS] {processed}/{total_new}", flush=True)

        cursor.close()

    finally:
        conn.close()

    removed_count = 0
    if PRUNE_DELETED:
        removed_count = prune_deleted_images(expected_paths)

    log(
        f"Sync SQL เสร็จ: รูปใหม่ {saved_count}, "
        f"ข้าม/อ่านไม่ได้ {skipped_count}, "
        f"ลบที่ไม่มีใน SQL แล้ว {removed_count}"
    )

    return saved_count


def log(message: str) -> None:
    print(f"[Update_Model2] {message}")


def clean_directory(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def list_product_classes() -> list[str]:
    if not DATASET_ROOT.exists():
        raise FileNotFoundError(
            f"ไม่พบโฟลเดอร์ Dataset: {DATASET_ROOT}"
        )

    classes = sorted(
        folder.name
        for folder in DATASET_ROOT.iterdir()
        if folder.is_dir()
    )

    if not classes:
        raise RuntimeError(
            f"ไม่พบโฟลเดอร์รหัสสินค้าใน {DATASET_ROOT}"
        )

    return classes


def list_images(folder: Path) -> list[Path]:
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file()
        and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def order_points(points: np.ndarray) -> np.ndarray:
    points = np.asarray(points, dtype=np.float32)

    if points.shape != (4, 2):
        raise ValueError(
            f"ต้องการจุด 4 จุด แต่ได้รับ shape={points.shape}"
        )

    center = points.mean(axis=0)
    angles = np.arctan2(
        points[:, 1] - center[1],
        points[:, 0] - center[0],
    )
    ordered = points[np.argsort(angles)]

    start = int(np.argmin(ordered.sum(axis=1)))
    return np.roll(ordered, -start, axis=0)


def perspective_crop(
    image: np.ndarray,
    corners: np.ndarray,
    padding: int = 8,
) -> np.ndarray | None:
    try:
        rect = order_points(corners)

        top_width = np.linalg.norm(rect[1] - rect[0])
        bottom_width = np.linalg.norm(rect[2] - rect[3])
        left_height = np.linalg.norm(rect[3] - rect[0])
        right_height = np.linalg.norm(rect[2] - rect[1])

        width = max(int(round(max(top_width, bottom_width))), 1)
        height = max(int(round(max(left_height, right_height))), 1)

        if width < 5 or height < 5:
            return None

        output_width = width + (padding * 2)
        output_height = height + (padding * 2)

        destination = np.array(
            [
                [padding, padding],
                [output_width - padding - 1, padding],
                [output_width - padding - 1, output_height - padding - 1],
                [padding, output_height - padding - 1],
            ],
            dtype=np.float32,
        )

        matrix = cv2.getPerspectiveTransform(rect, destination)

        cropped = cv2.warpPerspective(
            image,
            matrix,
            (output_width, output_height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )

        if cropped is None or cropped.size == 0:
            return None

        return cropped

    except Exception as error:
        log(f"Crop ไม่สำเร็จ: {error}")
        return None


def crop_name_for(image_path: Path) -> str:
    return f"{image_path.stem}_object_001.jpg"


def detect_and_crop(
    model: YOLO,
    image_path: Path,
    output_folder: Path,
    conf: float,
) -> list[Path]:
    image = cv2.imread(str(image_path))

    if image is None:
        log(f"อ่านภาพไม่ได้: {image_path}")
        return []

    results = model.predict(
        source=image,
        conf=conf,
        imgsz=IMAGE_SIZE,
        verbose=False,
    )

    if not results:
        return []

    result = results[0]

    if result.obb is None or len(result.obb) == 0:
        log(f"ไม่พบ OBB: {image_path.name}")
        return []

    xyxyxyxy = result.obb.xyxyxyxy.cpu().numpy()
    confidences = result.obb.conf.cpu().numpy()

    best_index = int(np.argmax(confidences))
    best_confidence = float(confidences[best_index])
    best_corners = xyxyxyxy[best_index]

    if best_confidence < conf:
        log(
            f"ข้ามภาพ {image_path.name}: "
            f"confidence สูงสุด {best_confidence:.3f} < {conf:.3f}"
        )
        return []

    cropped = perspective_crop(image, best_corners)

    if cropped is None:
        log(f"Crop ไม่สำเร็จ: {image_path.name}")
        return []

    output_name = crop_name_for(image_path)
    output_path = output_folder / output_name

    success = cv2.imwrite(
        str(output_path),
        cropped,
        [int(cv2.IMWRITE_JPEG_QUALITY), 95],
    )

    if not success:
        log(f"บันทึก crop ไม่สำเร็จ: {output_path}")
        return []

    log(
        f"สร้าง crop: {image_path.name} -> "
        f"{output_name} (conf={best_confidence:.3f})"
    )
    return [output_path]


def current_crop_signature() -> str:
    if not MODEL1_PATH.exists():
        raise FileNotFoundError(f"ไม่พบ Model 1: {MODEL1_PATH}")

    stat = MODEL1_PATH.stat()
    return (
        f"logic={CROP_LOGIC_VERSION};"
        f"model1_size={stat.st_size};"
        f"model1_mtime={int(stat.st_mtime)}"
    )


def _read_saved_crop_signature() -> str | None:
    try:
        return CROP_SIGNATURE_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def prepare_crops(
    classes: list[str],
    rebuild: bool = False,
) -> dict[str, list[Path]]:
    signature = current_crop_signature()

    if not rebuild and _read_saved_crop_signature() != signature:
        if CROPS_ROOT.exists() and any(CROPS_ROOT.iterdir()):
            log(
                "วิธีครอปหรือ Model 1 เปลี่ยนไปจากรอบก่อน "
                "จะสร้าง crop ใหม่ทั้งหมด"
            )
        rebuild = True

    if rebuild:
        clean_directory(CROPS_ROOT)
    else:
        CROPS_ROOT.mkdir(parents=True, exist_ok=True)

    model1: YOLO | None = None

    crops_by_class: dict[str, list[Path]] = defaultdict(list)

    new_crops = 0
    reused_crops = 0
    failed_images = 0

    for product_code in classes:
        source_folder = DATASET_ROOT / product_code
        output_folder = CROPS_ROOT / product_code
        output_folder.mkdir(parents=True, exist_ok=True)

        images = list_images(source_folder)

        if not images:
            log(f"คำเตือน: {product_code} ไม่มีภาพใน {source_folder}")

        expected_names: set[str] = set()

        for image_path in images:
            crop_path = output_folder / crop_name_for(image_path)
            expected_names.add(crop_path.name)

            if crop_path.exists():
                crops_by_class[product_code].append(crop_path)
                reused_crops += 1
                continue

            if model1 is None:
                model1 = YOLO(str(MODEL1_PATH))
                log(f"โหลด Model 1 สำเร็จ: {MODEL1_PATH}")
                log(f"Model 1 classes: {model1.names}")

            generated = detect_and_crop(
                model=model1,
                image_path=image_path,
                output_folder=output_folder,
                conf=CONF_THRESHOLD,
            )

            if generated:
                crops_by_class[product_code].extend(generated)
                new_crops += len(generated)
            else:
                failed_images += 1

        for old_crop in output_folder.glob("*.jpg"):
            if old_crop.name not in expected_names:
                old_crop.unlink(missing_ok=True)

    for folder in CROPS_ROOT.iterdir():
        if folder.is_dir() and folder.name not in classes:
            shutil.rmtree(folder, ignore_errors=True)

    CROP_SIGNATURE_FILE.write_text(signature, encoding="utf-8")

    log(
        f"เตรียม Crop เสร็จ: ใช้ของเดิม {reused_crops}, "
        f"สร้างใหม่ {new_crops}, ครอปไม่สำเร็จ {failed_images}"
    )

    return dict(crops_by_class)


def collect_existing_crops(crops_root: Path) -> tuple[list[str], dict[str, list[Path]]]:
    crops_root = Path(crops_root)

    if not crops_root.exists():
        raise FileNotFoundError(f"ไม่พบโฟลเดอร์ crop: {crops_root}")

    classes = sorted(
        folder.name
        for folder in crops_root.iterdir()
        if folder.is_dir()
    )

    if not classes:
        raise RuntimeError(f"ไม่พบโฟลเดอร์รหัสสินค้าใน {crops_root}")

    crops_by_class: dict[str, list[Path]] = {}
    for product_code in classes:
        crops_by_class[product_code] = list_images(crops_root / product_code)

    return classes, crops_by_class


def split_files(
    files: list[Path],
) -> tuple[list[Path], list[Path], list[Path]]:
    files = list(files)
    random.shuffle(files)

    total = len(files)

    if total == 1:
        return files, [], []

    if total == 2:
        return [files[0]], [files[1]], []

    train_count = max(1, int(total * TRAIN_RATIO))
    val_count = max(1, int(total * VAL_RATIO))

    if train_count + val_count >= total:
        val_count = 1
        train_count = total - 1

    train_files = files[:train_count]
    val_files = files[train_count:train_count + val_count]
    test_files = files[train_count + val_count:]

    return train_files, val_files, test_files


def write_yolo_label(
    label_path: Path,
    class_id: int,
) -> None:
    label_path.write_text(
        f"{class_id} 0.5 0.5 1.0 1.0\n",
        encoding="utf-8",
    )


def copy_to_yolo_split(
    files: list[Path],
    split_name: str,
    class_id: int,
) -> None:
    image_dir = YOLO_ROOT / "images" / split_name
    label_dir = YOLO_ROOT / "labels" / split_name

    image_dir.mkdir(parents=True, exist_ok=True)
    label_dir.mkdir(parents=True, exist_ok=True)

    for source_path in files:
        output_stem = (
            f"class{class_id}_{source_path.stem}"
        )

        image_output = image_dir / f"{output_stem}.jpg"
        label_output = label_dir / f"{output_stem}.txt"

        shutil.copy2(source_path, image_output)
        write_yolo_label(label_output, class_id)


def write_data_yaml(classes: list[str]) -> None:
    root = YOLO_ROOT.resolve().as_posix()

    lines = [
        f"path: {root}",
        "train: images/train",
        "val: images/val",
        "test: images/test",
        "",
        f"nc: {len(classes)}",
        "names:",
    ]

    for class_id, class_name in enumerate(classes):
        safe_name = str(class_name).replace('"', '\\"')
        lines.append(f'  {class_id}: "{safe_name}"')

    DATA_YAML.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )


def build_yolo_dataset(
    classes: list[str],
    crops_by_class: dict[str, list[Path]],
) -> None:
    clean_directory(YOLO_ROOT)

    total_train = 0
    total_val = 0
    total_test = 0

    for class_id, product_code in enumerate(classes):
        files = crops_by_class.get(product_code, [])

        if not files:
            log(
                f"คำเตือน: class {product_code} "
                f"ไม่มี crop ที่ใช้ได้"
            )
            continue

        train_files, val_files, test_files = split_files(files)

        copy_to_yolo_split(
            train_files,
            "train",
            class_id,
        )
        copy_to_yolo_split(
            val_files,
            "val",
            class_id,
        )
        copy_to_yolo_split(
            test_files,
            "test",
            class_id,
        )

        total_train += len(train_files)
        total_val += len(val_files)
        total_test += len(test_files)

        log(
            f"{product_code}: "
            f"train={len(train_files)}, "
            f"val={len(val_files)}, "
            f"test={len(test_files)}"
        )

    write_data_yaml(classes)

    log(
        f"สร้าง YOLO Dataset เสร็จ: "
        f"train={total_train}, "
        f"val={total_val}, "
        f"test={total_test}"
    )
    log(f"data.yaml: {DATA_YAML}")


def train_model2(on_epoch_end=None, run_name: str | None = None) -> None:
    if not DATA_YAML.exists():
        raise FileNotFoundError(
            f"ไม่พบ data.yaml: {DATA_YAML}"
        )

    model2 = YOLO(MODEL2_BASE_MODEL)

    if DEVICE == "cpu":
        log("คำเตือน: ไม่พบ GPU (CUDA) จะ Train ด้วย CPU ซึ่งช้ามาก")

    if on_epoch_end is not None:
        def _report_epoch(trainer) -> None:
            on_epoch_end(int(trainer.epoch) + 1, int(trainer.epochs))

        model2.add_callback("on_fit_epoch_end", _report_epoch)

    log(
        f"เริ่ม Train Model 2 ด้วย {MODEL2_BASE_MODEL}"
    )

    model2.train(
        data=str(DATA_YAML),
        task="detect",
        imgsz=IMAGE_SIZE,
        epochs=EPOCHS,
        batch=BATCH,
        patience=PATIENCE,
        device=DEVICE,
        workers=WORKERS,
        project=str(TRANMODEL_ROOT / "runs"),
        name=run_name or "model2",
        exist_ok=run_name is None,
        pretrained=True,
        plots=True,
    )

    log("Train Model 2 เสร็จแล้ว")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Prepare dataset and train Model 2"
    )

    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="สร้าง crop และ YOLO dataset แต่ไม่ train",
    )

    parser.add_argument(
        "--train-only",
        action="store_true",
        help="Train จาก dataset ที่สร้างไว้แล้ว",
    )

    parser.add_argument(
        "--rebuild-crops",
        action="store_true",
        help="ลบ crop เดิมทั้งหมดแล้วสร้างใหม่ "
        "(ใช้หลังแก้โค้ด crop หรือเปลี่ยน Model 1)",
    )

    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="โฟลเดอร์ปลายทางสำหรับ SQL_DATASET/tranmodel "
        "(ใช้แทน BASE_DIR เดิม เรียกจาก POS_CreateUI.py)",
    )

    parser.add_argument(
        "--sync-only",
        action="store_true",
        help="ดึงรูปใหม่จาก SQL อย่างเดียว ไม่ครอป/สร้าง dataset/train "
        "(ใช้ตอนถูกเรียกเป็นขั้นตอน sync แยกจาก POS_CreateUI.py)",
    )

    return parser.parse_args()


def main() -> None:
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    args = parse_args()

    if args.output_dir:
        _apply_output_dir(Path(args.output_dir))

    if args.sync_only:
        sync_dataset_from_sql()
        return

    if not MODEL1_PATH.exists() and not args.train_only:
        raise FileNotFoundError(
            f"ไม่พบ Model 1: {MODEL1_PATH}"
        )

    if args.train_only:
        train_model2()
        return

    sync_dataset_from_sql()

    classes = list_product_classes()

    log(f"พบทั้งหมด {len(classes)} class")
    log(f"Classes: {classes}")

    crops_by_class = prepare_crops(classes, rebuild=args.rebuild_crops)
    build_yolo_dataset(classes, crops_by_class)

    if args.prepare_only:
        log(
            "จบโหมด prepare-only "
            "ยังไม่ได้ Train Model 2"
        )
        return

    train_model2()


if __name__ == "__main__":
    main()
