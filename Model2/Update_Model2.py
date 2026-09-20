"""
Update_Model2.py
================
Pipeline เวอร์ชันแรก:

1) อ่านภาพจากโฟลเดอร์ Model2_DATASET/<รหัสสินค้า>/
2) ใช้ Model 1 OBB ตรวจจับวัตถุ
3) Crop + หมุนวัตถุให้ตรงด้วย Perspective Transform
4) สร้าง Dataset สำหรับ Model 2 แบบ YOLO Detection
   - ภาพที่ Crop แล้วจะมีสินค้า 1 ชิ้นเต็มภาพ
   - Label จึงเป็นกรอบเต็มภาพ: 0.5 0.5 1.0 1.0
5) แบ่ง train / val / test
6) สร้าง data.yaml
7) Train Model 2

โครงสร้างที่คาดหวัง:

Model2_DATASET/
├── 885xxxx/
│   ├── image_01.jpg
│   ├── image_02.jpg
│   └── ...
├── 885yyyy/
│   └── ...
└── ...

หมายเหตุ:
- ชื่อโฟลเดอร์สินค้า = class name / รหัสสินค้า
- Model 1 ต้องเป็นโมเดล OBB ที่ Ultralytics โหลดได้
- ก่อนนำไปใช้จริง ควรตรวจสอบภาพใน TRANMODEL_ROOT/crops
"""

from __future__ import annotations

import argparse
import random
import shutil
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO


# =========================================================
# CONFIG
# =========================================================

# โฟลเดอร์รากของโปรเจกต์ Project_CVPOS
PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL2_ROOT = Path(__file__).resolve().parent

# Model 1 อยู่ในโฟลเดอร์ POS ของโปรเจกต์เดียวกัน
MODEL1_PATH = PROJECT_ROOT / "POS" / "Model1_OBB.pt"

# โมเดลตั้งต้นสำหรับฝึก Model 2
# Ultralytics จะดาวน์โหลดไฟล์นี้อัตโนมัติหากยังไม่มีในเครื่อง
MODEL2_BASE_MODEL = "yolo12s.pt"

# Dataset และผลลัพธ์อยู่ในโฟลเดอร์ Model2 (ไม่ต้องใช้ Windows absolute path)
DATASET_ROOT = MODEL2_ROOT / "Model2_DATASET"
TRANMODEL_ROOT = MODEL2_ROOT / "tranmodel"

CROPS_ROOT = TRANMODEL_ROOT / "crops"
YOLO_ROOT = TRANMODEL_ROOT / "yolo_dataset"
DATA_YAML = YOLO_ROOT / "data.yaml"

CONF_THRESHOLD = 0.10
IMAGE_SIZE = 640

EPOCHS = 100
BATCH = 16
PATIENCE = 20
DEVICE = 0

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


# =========================================================
# GENERAL HELPERS
# =========================================================

def log(message: str) -> None:
    print(f"[Update_Model2] {message}")


def clean_directory(path: Path) -> None:
    """ลบโฟลเดอร์เก่าแล้วสร้างใหม่ ป้องกันข้อมูลรอบก่อนปนกัน"""
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def list_product_classes() -> list[str]:
    """อ่านชื่อ class จากชื่อโฟลเดอร์สินค้า"""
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


# =========================================================
# OBB CROP / ROTATE
# =========================================================

def order_points(points: np.ndarray) -> np.ndarray:
    """
    จัดลำดับจุดเป็น:
    top-left, top-right, bottom-right, bottom-left
    """
    points = np.asarray(points, dtype=np.float32)

    if points.shape != (4, 2):
        raise ValueError(
            f"ต้องการจุด 4 จุด แต่ได้รับ shape={points.shape}"
        )

    ordered = np.zeros((4, 2), dtype=np.float32)

    point_sum = points.sum(axis=1)
    point_diff = np.diff(points, axis=1).reshape(-1)

    ordered[0] = points[np.argmin(point_sum)]   # top-left
    ordered[2] = points[np.argmax(point_sum)]   # bottom-right
    ordered[1] = points[np.argmin(point_diff)]  # top-right
    ordered[3] = points[np.argmax(point_diff)]  # bottom-left

    return ordered


def perspective_crop(
    image: np.ndarray,
    corners: np.ndarray,
    padding: int = 8,
) -> np.ndarray | None:
    """
    Crop วัตถุจาก OBB แล้วหมุนให้เป็นแนวตรงด้วย Perspective Transform
    """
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

        # ป้องกันภาพบางกรณีที่หมุนแล้วกลับด้านผิดทิศ
        if height > width:
            rect = np.roll(rect, 1, axis=0)
            width, height = height, width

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


def detect_and_crop(
    model: YOLO,
    image_path: Path,
    output_folder: Path,
    conf: float,
) -> list[Path]:
    """
    ใช้ Model 1 OBB ตรวจจับภาพหนึ่งภาพ แล้วบันทึก crop ทุกวัตถุ
    คืนค่า list ของ path ไฟล์ crop ที่บันทึกสำเร็จ (ตรงตัว ไม่ต้องพึ่ง
    การ diff ชื่อไฟล์ในโฟลเดอร์ภายหลัง ซึ่งเคยผิดพลาดเมื่อชื่อไฟล์
    ระหว่างภาพต่างๆ เรียงลำดับตัวอักษรไม่ตรงกับลำดับที่ประมวลผลจริง
    เช่น "img10_..." เรียงมาก่อน "img1_..." ทำให้ diff ตามช่วงดัชนี
    เจอไฟล์ผิดตัว)
    """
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

    saved_paths: list[Path] = []

    for index, (corners, confidence) in enumerate(
        zip(xyxyxyxy, confidences),
        start=1,
    ):
        if float(confidence) < conf:
            continue

        cropped = perspective_crop(image, corners)

        if cropped is None:
            continue

        output_name = (
            f"{image_path.stem}_object_{index:03d}.jpg"
        )
        output_path = output_folder / output_name

        success = cv2.imwrite(
            str(output_path),
            cropped,
            [int(cv2.IMWRITE_JPEG_QUALITY), 95],
        )

        if success:
            saved_paths.append(output_path)

    return saved_paths


# =========================================================
# PREPARE CROPS
# =========================================================

def prepare_crops(classes: list[str]) -> dict[str, list[Path]]:
    """
    สร้าง crop แยกตามรหัสสินค้า

    คืนค่า:
        {
            "รหัสสินค้า": [crop_path_1, crop_path_2, ...]
        }
    """
    clean_directory(CROPS_ROOT)

    model1 = YOLO(str(MODEL1_PATH))
    log(f"โหลด Model 1 สำเร็จ: {MODEL1_PATH}")
    log(f"Model 1 classes: {model1.names}")

    crops_by_class: dict[str, list[Path]] = defaultdict(list)

    total_source_images = 0
    total_crops = 0

    for product_code in classes:
        source_folder = DATASET_ROOT / product_code
        output_folder = CROPS_ROOT / product_code
        output_folder.mkdir(parents=True, exist_ok=True)

        images = list_images(source_folder)

        if not images:
            log(
                f"คำเตือน: {product_code} ไม่มีภาพใน "
                f"{source_folder}"
            )
            continue

        log(
            f"กำลังประมวลผล {product_code}: "
            f"{len(images)} ภาพ"
        )

        for image_path in images:
            total_source_images += 1

            generated = detect_and_crop(
                model=model1,
                image_path=image_path,
                output_folder=output_folder,
                conf=CONF_THRESHOLD,
            )

            if generated:
                crops_by_class[product_code].extend(generated)

            total_crops += len(generated)

    log(
        f"เตรียม Crop เสร็จ: "
        f"{total_source_images} ภาพต้นฉบับ, "
        f"{total_crops} crop"
    )

    return dict(crops_by_class)


# =========================================================
# YOLO DATASET
# =========================================================

def split_files(
    files: list[Path],
) -> tuple[list[Path], list[Path], list[Path]]:
    """
    แบ่งไฟล์เป็น train / val / test
    """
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
    """
    เนื่องจากแต่ละ crop มีวัตถุ 1 ชิ้นเต็มภาพ
    จึงใช้ bounding box เต็มภาพ
    """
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
        # ใส่ class id และชื่อไฟล์เพื่อป้องกันชื่อซ้ำ
        output_stem = (
            f"class{class_id}_{source_path.stem}"
        )

        image_output = image_dir / f"{output_stem}.jpg"
        label_output = label_dir / f"{output_stem}.txt"

        shutil.copy2(source_path, image_output)
        write_yolo_label(label_output, class_id)


def write_data_yaml(classes: list[str]) -> None:
    """
    เขียน data.yaml โดยใช้ path แบบ forward slash
    """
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


# =========================================================
# TRAIN MODEL 2
# =========================================================

def train_model2() -> None:
    if not DATA_YAML.exists():
        raise FileNotFoundError(
            f"ไม่พบ data.yaml: {DATA_YAML}"
        )

    model2 = YOLO(MODEL2_BASE_MODEL)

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
        project=str(TRANMODEL_ROOT / "runs"),
        name="model2",
        exist_ok=True,
        pretrained=True,
        plots=True,
    )

    log("Train Model 2 เสร็จแล้ว")


# =========================================================
# MAIN
# =========================================================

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

    return parser.parse_args()


def main() -> None:
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    args = parse_args()

    if not MODEL1_PATH.exists() and not args.train_only:
        raise FileNotFoundError(
            f"ไม่พบ Model 1: {MODEL1_PATH}"
        )

    if args.train_only:
        train_model2()
        return

    classes = list_product_classes()

    log(f"พบทั้งหมด {len(classes)} class")
    log(f"Classes: {classes}")

    crops_by_class = prepare_crops(classes)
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