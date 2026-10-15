from __future__ import annotations
import argparse
from pathlib import Path
import cv2
from POS_Model1 import model

EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp'}

CROP_PADDING = 10

def log(msg):
    print(f'[Crop_Model2] {msg}', flush=True)

def crop_one(image, polygon, padding=CROP_PADDING):
    points = polygon.reshape((-1, 1, 2)).astype('int32')
    x, y, w, h = cv2.boundingRect(points)
    x2, y2 = x + w, y + h

    x -= padding
    y -= padding
    x2 += padding
    y2 += padding

    height, width = image.shape[:2]
    x = max(0, x)
    y = max(0, y)
    x2 = min(width, x2)
    y2 = min(height, y2)

    return image[y:y2, x:x2]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model-dir', type=Path, required=True)
    args = parser.parse_args()
    root = args.model_dir.expanduser().resolve()
    source_root = root / 'SQL_DATASET'
    output_root = root / 'tranmodel' / 'crops'
    if not source_root.exists():
        raise FileNotFoundError(f'ไม่พบ SQL_DATASET: {source_root}')
    output_root.mkdir(parents=True, exist_ok=True)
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
        results = model(image, conf=0.1, verbose=False)
        result = results[0]
        product_code = source.parent.name
        polygons = result.obb.xyxyxyxy.cpu().numpy() if result.obb is not None else []
        destination_dir = output_root / product_code
        for n, polygon in enumerate(polygons, 1):
            crop = crop_one(image, polygon)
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
