# -*- coding: utf-8 -*-
"""ใช้ Model 1 OBB ครอปภาพใน SQL_DATASET แล้วเก็บไว้ใน tranmodel/crops

เรียกจาก POS_CreateUI.py (หน้าตั้งค่าเทรน Model 2) เป็นขั้นตอนที่ 2 ของ
4 ขั้นตอน (sync -> crop -> train -> save/select-version) หลังจาก
Update_Model2.py --output-dir <path> --sync-only ดึงรูปใหม่จาก SQL มาไว้ที่
<path>/SQL_DATASET แล้ว สคริปต์นี้จะครอปสินค้าทุกชิ้นที่ตรวจพบในแต่ละภาพ
แล้วเก็บไว้ที่ <path>/tranmodel/crops/<รหัสสินค้า>/ ให้ Train_Model2.py
--model-dir <path> นำไปสร้าง YOLO dataset ต่อ

เลือกเฉพาะกรอบที่ confidence ถึงเกณฑ์ และตัดกรอบที่ซ้อนกันออก (ใช้เกณฑ์
เดียวกับหน้า POS ใน crop_utils.py) เดิมใช้ conf=0.1 และเก็บทุกกรอบ ทำให้
ของชิ้นเดียวในภาพเดียวถูกครอปซ้ำ 3-4 ภาพแทบเหมือนกัน ภาพพวกนี้หลุดไปอยู่
ทั้งชุด train และ test จนค่าความแม่นยำบน test สูงเกินจริง

ต้องวางไฟล์นี้ไว้ในโฟลเดอร์ POS/ ข้าง POS_Model1.py เสมอ เพราะ import
`from POS_Model1 import model` อาศัย sys.path[0] ที่ Python เติมให้อัตโนมัติ
เป็นโฟลเดอร์ของสคริปต์ที่กำลังรัน
"""
from __future__ import annotations
import argparse
from pathlib import Path
import shutil
import cv2
from crop_utils import MODEL1_MIN_CONF, crop_one, filter_overlapping

EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp'}

def log(msg):
    print(f'[Crop_Model2] {msg}', flush=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model-dir', type=Path, required=True)
    args = parser.parse_args()
    root = args.model_dir.expanduser().resolve()
    source_root = root / 'SQL_DATASET'
    output_root = root / 'tranmodel' / 'crops'
    if not source_root.exists():
        raise FileNotFoundError(f'ไม่พบ SQL_DATASET: {source_root}')
    # ล้าง crop เก่าทิ้งก่อน กัน crop จากวิธีเดิมค้างปนอยู่ใน dataset
    if output_root.exists():
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    # import ตรงนี้ เพื่อให้ไฟล์อื่นที่ import crop_one จากไฟล์นี้ไม่ต้องโหลดโมเดล
    from POS_Model1 import model
    files = [p for p in source_root.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS]

    if not files:
        log('ไม่พบรูปภาพใน SQL_DATASET ไม่มีอะไรให้ครอป')
        print('[PROGRESS] 0/0', flush=True)
        return

    log(f'[PROGRESS] 0/{len(files)}')
    total = 0
    for index, source in enumerate(files, 1):
        image = cv2.imread(str(source))
        if image is None:
            log(f'ข้ามรูปอ่านไม่ได้: {source.name}')
            log(f'[PROGRESS] {index}/{len(files)}')
            continue
        results = model(image, conf=MODEL1_MIN_CONF, verbose=False)
        result = results[0]
        product_code = source.parent.name
        if result.obb is None or len(result.obb) == 0:
            log(f'ไม่พบสินค้าในรูป: {source.name}')
            log(f'[PROGRESS] {index}/{len(files)}')
            continue
        polygons = result.obb.xyxyxyxy.cpu().numpy()
        confidences = result.obb.conf.cpu().numpy()
        destination_dir = output_root / product_code
        for n, keep in enumerate(filter_overlapping(polygons, confidences), 1):
            crop = crop_one(image, polygons[keep])
            if crop.size == 0:
                continue
            destination_dir.mkdir(parents=True, exist_ok=True)
            destination = destination_dir / f'{source.stem}_crop_{n}.jpg'
            cv2.imwrite(str(destination), crop)
            total += 1
        log(f'[PROGRESS] {index}/{len(files)}')
    log(f'ครอปเสร็จ {total} ภาพ -> {output_root}')

if __name__ == '__main__':
    main()