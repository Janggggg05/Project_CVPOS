"""
check_crop_quality.py

ตรวจสอบคุณภาพ Crop ของ Model 2 โดยไม่ลบหรือแก้ไขไฟล์ต้นฉบับ
- ตรวจภาพเบลอ
- ตรวจความสว่างผิดปกติ
- ตรวจภาพเล็กเกินไป
- ตรวจไฟล์เสีย
- ตรวจ Exact duplicate และ Perceptual duplicate แบบเบื้องต้น
- ตรวจความเสี่ยง Data Leakage จากภาพต้นฉบับเดียวกันข้าม train/val/test
- คัดลอกภาพที่น่าสงสัยไปไว้ในโฟลเดอร์ review

ตัวอย่าง:
    python check_crop_quality.py

กำหนดโฟลเดอร์เอง:
    python check_crop_quality.py --dataset tranmodel/yolo_dataset
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SPLITS = {"train", "val", "valid", "validation", "test"}

# เกณฑ์เป็น "ตัวชี้ให้ตรวจสอบ" ไม่ใช่การตัดสินว่าภาพเสียแน่นอน
MIN_WIDTH = 64
MIN_HEIGHT = 64
BLUR_THRESHOLD = 50.0
DARK_THRESHOLD = 35.0
BRIGHT_THRESHOLD = 225.0
PERCEPTUAL_DUPLICATE_DISTANCE = 4


def parse_args():
    parser = argparse.ArgumentParser(description="ตรวจคุณภาพ Crop ของ Model 2")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("tranmodel") / "crops",
        help="โฟลเดอร์ที่เก็บภาพ Crop (default: tranmodel/crops)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("tranmodel") / "quality_report",
        help="โฟลเดอร์ผลลัพธ์รายงาน (default: tranmodel/quality_report)",
    )
    return parser.parse_args()


def image_files(root: Path):
    if not root.exists():
        raise FileNotFoundError(f"ไม่พบโฟลเดอร์ Dataset: {root}")

    return sorted(
        p for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )


def md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def average_hash(image: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA)
    return small >= small.mean()


def hamming_distance(hash_a: np.ndarray, hash_b: np.ndarray) -> int:
    return int(np.count_nonzero(hash_a != hash_b))


def infer_split(path: Path) -> str:
    parts = {part.lower() for part in path.parts}
    for split in SPLITS:
        if split in parts:
            return "val" if split in {"valid", "validation"} else split
    return "unknown"


def infer_source_id(path: Path) -> str:
    """
    รองรับชื่อแบบ:
        image_180001_object_001.jpg
        image_180001_object_002.jpg

    ถ้าไม่มี _object_### จะใช้ stem ทั้งหมด
    """
    stem = path.stem
    return re.sub(r"_object_\d+$", "", stem, flags=re.IGNORECASE)


def safe_review_name(path: Path, root: Path) -> str:
    relative = path.relative_to(root)
    return "__".join(relative.parts)


def copy_to_review(path: Path, dataset_root: Path, review_root: Path):
    review_root.mkdir(parents=True, exist_ok=True)
    destination = review_root / safe_review_name(path, dataset_root)
    shutil.copy2(path, destination)


def main():
    args = parse_args()
    dataset_root = args.dataset.resolve()
    output_root = args.output.resolve()
    review_root = output_root / "review"

    output_root.mkdir(parents=True, exist_ok=True)
    files = image_files(dataset_root)

    if not files:
        print(f"[QualityCheck] ไม่พบไฟล์ภาพใน: {dataset_root}")
        return

    print(f"[QualityCheck] พบภาพทั้งหมด: {len(files)}")
    print(f"[QualityCheck] Dataset: {dataset_root}")

    rows = []
    exact_hash_groups = defaultdict(list)
    perceptual_hashes = []
    split_source_groups = defaultdict(lambda: defaultdict(list))

    for index, path in enumerate(files, start=1):
        relative = path.relative_to(dataset_root)
        split = infer_split(relative)
        source_id = infer_source_id(path)

        flags = []
        width = height = channels = 0
        blur_score = brightness = 0.0
        md5 = ""
        phash = None
        status = "OK"

        image = cv2.imread(str(path), cv2.IMREAD_COLOR)

        if image is None:
            flags.append("อ่านภาพไม่ได้")
        else:
            height, width = image.shape[:2]
            channels = 3

            if width < MIN_WIDTH or height < MIN_HEIGHT:
                flags.append("ขนาดเล็กเกินไป")

            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            brightness = float(gray.mean())

            if blur_score < BLUR_THRESHOLD:
                flags.append("อาจเบลอ")

            if brightness < DARK_THRESHOLD:
                flags.append("มืดเกินไป")

            if brightness > BRIGHT_THRESHOLD:
                flags.append("สว่างเกินไป")

            try:
                md5 = md5_file(path)
                exact_hash_groups[md5].append(path)
            except OSError:
                flags.append("อ่านไฟล์เพื่อคำนวณ Hash ไม่ได้")

            phash = average_hash(image)
            perceptual_hashes.append((path, phash))

        if split != "unknown":
            split_source_groups[source_id][split].append(path)

        if flags:
            status = "REVIEW"
            copy_to_review(path, dataset_root, review_root)

        rows.append({
            "file": str(relative),
            "split": split,
            "source_id": source_id,
            "width": width,
            "height": height,
            "channels": channels,
            "blur_score": round(blur_score, 2),
            "brightness": round(brightness, 2),
            "md5": md5,
            "flags": "; ".join(flags),
            "status": status,
        })

        if index % 50 == 0 or index == len(files):
            print(f"[QualityCheck] ตรวจแล้ว {index}/{len(files)}")

    # Exact duplicate
    exact_duplicate_files = set()
    for digest, paths in exact_hash_groups.items():
        if len(paths) > 1:
            for path in paths:
                exact_duplicate_files.add(str(path.relative_to(dataset_root)))

    for row in rows:
        if row["file"] in exact_duplicate_files:
            row["flags"] = (row["flags"] + "; " if row["flags"] else "") + "Exact duplicate"
            row["status"] = "REVIEW"
            source_path = dataset_root / row["file"]
            copy_to_review(source_path, dataset_root, review_root)

    # Perceptual duplicate แบบ conservative
    perceptual_duplicate_pairs = []
    for i in range(len(perceptual_hashes)):
        path_a, hash_a = perceptual_hashes[i]
        for j in range(i + 1, len(perceptual_hashes)):
            path_b, hash_b = perceptual_hashes[j]
            distance = hamming_distance(hash_a, hash_b)
            if distance <= PERCEPTUAL_DUPLICATE_DISTANCE:
                perceptual_duplicate_pairs.append({
                    "file_a": str(path_a.relative_to(dataset_root)),
                    "file_b": str(path_b.relative_to(dataset_root)),
                    "distance": distance,
                })

    # Data leakage: source เดียวกันปรากฏหลาย split
    leakage_groups = []
    for source_id, split_map in split_source_groups.items():
        used_splits = sorted(split_map.keys())
        if len(used_splits) > 1:
            leakage_groups.append({
                "source_id": source_id,
                "splits": ", ".join(used_splits),
                "files": " | ".join(
                    str(p.relative_to(dataset_root))
                    for paths in split_map.values()
                    for p in paths
                ),
            })

    # เขียน CSV รายละเอียด
    details_csv = output_root / "quality_details.csv"
    with details_csv.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    duplicates_csv = output_root / "perceptual_duplicate_pairs.csv"
    with duplicates_csv.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["file_a", "file_b", "distance"],
        )
        writer.writeheader()
        writer.writerows(perceptual_duplicate_pairs)

    leakage_csv = output_root / "possible_data_leakage.csv"
    with leakage_csv.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["source_id", "splits", "files"],
        )
        writer.writeheader()
        writer.writerows(leakage_groups)

    review_count = sum(row["status"] == "REVIEW" for row in rows)
    invalid_count = sum("อ่านภาพไม่ได้" in row["flags"] for row in rows)
    exact_duplicate_count = len(exact_duplicate_files)

    summary_path = output_root / "SUMMARY.txt"
    with summary_path.open("w", encoding="utf-8") as file:
        file.write("Model 2 Crop Quality Report\n")
        file.write("===========================\n")
        file.write(f"Dataset: {dataset_root}\n")
        file.write(f"Total images: {len(files)}\n")
        file.write(f"Images marked for review: {review_count}\n")
        file.write(f"Unreadable images: {invalid_count}\n")
        file.write(f"Exact duplicate files: {exact_duplicate_count}\n")
        file.write(f"Perceptual duplicate pairs: {len(perceptual_duplicate_pairs)}\n")
        file.write(f"Possible data leakage groups: {len(leakage_groups)}\n")
        file.write("\nหมายเหตุ: ผลลัพธ์เป็นตัวชี้ให้ตรวจสอบ ไม่ใช่การยืนยันว่าภาพเสียหรือซ้ำแน่นอน\n")

    print("\n[QualityCheck] ตรวจสอบเสร็จแล้ว")
    print(f"[QualityCheck] ภาพที่ควรตรวจ: {review_count}")
    print(f"[QualityCheck] Exact duplicate: {exact_duplicate_count}")
    print(f"[QualityCheck] Perceptual duplicate pairs: {len(perceptual_duplicate_pairs)}")
    print(f"[QualityCheck] Possible data leakage groups: {len(leakage_groups)}")
    print(f"[QualityCheck] รายงาน: {output_root}")
    print(f"[QualityCheck] เปิดดูภาพที่น่าสงสัย: {review_root}")


if __name__ == "__main__":
    main()
