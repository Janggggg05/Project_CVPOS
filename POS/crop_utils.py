# -*- coding: utf-8 -*-
"""ฟังก์ชันครอปและตัดกล่องซ้อนที่ใช้ร่วมกันทั้งตอนเตรียมข้อมูลเทรน Model 2
และตอนขายจริงที่หน้า POS

เหตุผลที่แยกออกมาเป็นไฟล์เดียว: ภาพที่ป้อนเข้า Model 2 ตอนใช้งานจริงต้อง
ครอปด้วยวิธีเดียวกับภาพที่ใช้เทรนเป๊ะ ๆ ถ้าแต่ละไฟล์เขียนวิธีครอปของตัวเอง
(เช่น ตอนเทรนหมุนภาพให้ตรง แต่ตอนขายไม่หมุน) โมเดลจะเจอภาพหน้าตาคนละแบบ
กับที่เรียนมา ความแม่นยำตอนใช้งานจริงจะตกโดยไม่มีใครรู้ตัว

ไฟล์นี้ไม่ import โมเดลใด ๆ จึงเรียกใช้ได้จากทุกสคริปต์โดยไม่ต้องโหลดโมเดลซ้ำ
"""
from __future__ import annotations

import cv2
import numpy as np

# เผื่อขอบรอบกรอบตรวจจับของ Model 1 (พิกเซล) ให้ Model 2 เห็นบริบทรอบวัตถุ
# (โลโก้/ขอบซอง) ไม่ให้กรอบตัดข้อมูลสำคัญทิ้ง
CROP_PADDING = 10

# Object ของ Model 1 ที่ confidence ต่ำกว่านี้ไม่นำมาครอป ใช้ค่าเดียวกัน
# ทั้งตอนเตรียมข้อมูลเทรนและตอนขาย
MODEL1_MIN_CONF = 0.5

# กล่องสองกล่องซ้อนกันเกิน IoU นี้ ถือว่าเป็นของชิ้นเดียวกัน เก็บไว้แค่
# กล่องที่ confidence สูงสุด (Model 1 บางทีตรวจจับของชิ้นเดียวเป็นหลายกล่อง)
NMS_IOU_THRESHOLD = 0.5


def crop_one(image: np.ndarray, polygon, padding: int = CROP_PADDING) -> np.ndarray:
    """ครอปแบบสี่เหลี่ยมตรง (axis-aligned) ครอบ polygon 4 จุดของ OBB + ขอบเผื่อ"""
    points = np.asarray(polygon, dtype=np.float32).reshape((-1, 1, 2)).astype("int32")
    x, y, w, h = cv2.boundingRect(points)

    height, width = image.shape[:2]
    x1 = max(0, x - padding)
    y1 = max(0, y - padding)
    x2 = min(width, x + w + padding)
    y2 = min(height, y + h + padding)

    return image[y1:y2, x1:x2]


def polygon_bbox(polygon) -> tuple[float, float, float, float]:
    points = np.asarray(polygon, dtype=np.float32).reshape(-1, 2)
    return (
        float(points[:, 0].min()),
        float(points[:, 1].min()),
        float(points[:, 0].max()),
        float(points[:, 1].max()),
    )


def bbox_iou(box_a, box_b) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b

    inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter_area = inter_w * inter_h

    if inter_area <= 0:
        return 0.0

    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter_area

    return inter_area / union if union > 0 else 0.0


def filter_overlapping(polygons, confidences, iou_threshold: float = NMS_IOU_THRESHOLD) -> list[int]:
    """NMS แบบง่าย ไม่สนใจ class: คืน index ของกล่องที่เก็บไว้ เรียงจาก
    confidence สูงไปต่ำ ตัดกล่องที่ซ้อนกล่องที่มั่นใจกว่าเกิน iou_threshold"""
    order = sorted(range(len(polygons)), key=lambda i: float(confidences[i]), reverse=True)

    kept: list[int] = []
    kept_boxes: list[tuple[float, float, float, float]] = []

    for i in order:
        box = polygon_bbox(polygons[i])
        if any(bbox_iou(box, other) > iou_threshold for other in kept_boxes):
            continue
        kept.append(i)
        kept_boxes.append(box)

    return kept
