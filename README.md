# V-POS — Computer Vision Point of Sale

ระบบขายหน้าร้านอัจฉริยะด้วย Computer Vision วางสินค้าบนถาด กล้องตรวจจับและระบุสินค้าทุกชิ้นอัตโนมัติ (แม้วางเอียง) ดึงราคาจากฐานข้อมูล แล้วชำระเงิน พร้อมเว็บหลังบ้านสำหรับจัดการคลังสินค้าและดูยอดขาย

A self-checkout system: put products on a tray, a two-stage YOLO pipeline finds and identifies every item — even rotated ones — and the POS builds the cart, takes payment and records the sale. A Streamlit back-office handles inventory, product photos and sales reports, and can retrain the classifier when new products are added.

**Back-office demo:** https://project-cvpos-warehouse.streamlit.app/

## How it works

```
Webcam (OpenCV)
     │
     ▼
Model 1 — YOLO26s-OBB      finds every product as a rotated box
     │  perspective crop    straightens each item
     ▼
Model 2 — YOLOv8s           identifies which product each crop is
     │
     ▼
TiDB / MySQL  ──►  cart (all found → confirm, extra → remove, missing → retake)
     │
     ▼
Payment (PromptPay QR or cash)  ──►  sale saved
```

### Adding a new product (no manual labelling)

1. Shop owner adds the product and a few photos on the web back-office
2. `Update_Model2.py` pulls new photos from the database (incremental)
3. Model 1 detects and crops each photo automatically, and the crop becomes a full-frame label
4. Model 2 retrains locally; the owner picks which version the POS uses

## Engineering decisions

| Problem | Decision |
|---|---|
| Axis-aligned boxes on tilted products also covered neighbouring items, so crops were dirty | Switched Model 1 to **OBB** (rotated boxes) and added a perspective transform to straighten each crop |
| One detector doing both "where" and "which product" needs retraining and relabelling for every new product | Split into a **class-agnostic detector** (Model 1, rarely changes) and a **classifier** (Model 2, retrained automatically from shop photos) |
| Streamlit Cloud has limited resources for training | Back-office stays on the cloud; Model 2 trains on the local POS machine |
| Several crops from one photo are near-identical; a random split put copies of the same photo in train and test | The split now groups crops by **source photo**, so a photo is entirely in train, val or test (see below) |
| Only ~10 photos per product; reflective packaging was misread | More photos per product, with varied angle, distance and lighting |

## Results

| | Precision | Recall | mAP50 | mAP50-95 |
|---|---|---|---|---|
| Model 1 · YOLO26s-OBB (detection) | 98.6 % | 98.9 % | 99.4 % | 86.9 % |
| Model 2 · YOLOv8s (9 products) | 97.4 % | 99.4 % | 99.4 % | 99.4 % |

> **Honest caveat on Model 2.** These numbers were measured on a split where about 95 % of test crops came from photos that also had crops in the training set, so they overstate real-world accuracy. The dataset split in `POS/Update_Model2.py` now keeps each source photo in a single split. Retraining with it, and testing on photos taken on a different day and under different light, gives the figure to trust.

## Repository layout

| Path | What it is |
|---|---|
| `POS/POS_Storefront.py` | **Start here** — the POS desktop app (PySide6) |
| `POS/POS_Camera.py`, `POS_Model1.py`, `POS_Sales.py`, `POS_payment.py` | camera, detection + crop, cart and sale, payment |
| `POS/Update_Model2.py` | sync photos from DB → crop → build dataset → train |
| `POS/Crop_Model2.py`, `POS/Train_Model2.py` | the same pipeline split into steps for the POS settings screen |
| `POS/Model1_OBB.pt`, `POS/models/Model2.pt` | trained weights used by the POS |
| `POS/SQL_DATASET/` | product photos synced from the database |
| `Warehouse/` | Streamlit back-office: inventory, storefront settings, sales reports |

## Run locally

```bash
cp .streamlit/secrets.example.toml .streamlit/secrets.toml   # fill in DB credentials

# Back-office
pip install -r Warehouse/requirements.txt
streamlit run Warehouse/app.py

# POS (needs a webcam). Streamlit reads secrets from the folder you run in,
# so the POS needs its own copy
pip install -r POS/requirements.txt
mkdir -p POS/.streamlit && cp .streamlit/secrets.toml POS/.streamlit/
cd POS && python POS_Storefront.py
```

Retrain Model 2 from the latest product photos: `cd POS && python Update_Model2.py`

## Tech stack

Python · Ultralytics YOLO (OBB + detection) · OpenCV · PySide6 / Qt · Streamlit · TiDB Cloud (MySQL) · pandas

---
Programming by Nuttawan Inyaem (B6627225). Team: Nuttawan Inyaem, Chutarat Namkul (B6746568). ENG62 3110 Machine Learning · ENG62 3111 Deep Learning, Suranaree University of Technology
