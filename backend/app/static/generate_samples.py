"""Generate 3 deterministic synthetic sample water images for judge demos."""

from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parent / "samples"


def _save(name, img):
    OUT.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT / name), img)
    print("wrote", name)


def make_clear():
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    # BGR pale blue-white tap water with soft gradient + subtle ripples
    for y in range(480):
        t = y / 480
        # BGR clear blue (RGB ~115,185,235) -> FUI 1-3, low turbidity
        img[y, :] = (235 - int(25 * t), 188 - int(18 * t), 118 - int(12 * t))
    for i in range(40):
        y = 30 + i * 11
        cv2.ellipse(img, (320, y), (260, 26), 0, 200, 340, (210, 225, 235), 1)
    cv2.rectangle(img, (0, 430), (640, 480), (190, 210, 225), -1)
    return img


def make_algal():
    rng = np.random.default_rng(7)
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    for y in range(480):
        t = y / 480
        img[y, :] = (60 - int(15 * t), 150 - int(20 * t), 45)  # BGR green-dominant
    # algal mats / patches
    for _ in range(260):
        cx, cy = int(rng.integers(0, 640)), int(rng.integers(0, 480))
        r = int(rng.integers(6, 34))
        color = (int(rng.integers(30, 80)), int(rng.integers(150, 210)), int(rng.integers(30, 80)))
        cv2.circle(img, (cx, cy), r, color, -1)
    # darker green base texture
    noise = rng.normal(0, 8, img.shape)
    img = np.clip(img.astype(float) + noise, 0, 255).astype(np.uint8)
    return img


def make_turbid():
    rng = np.random.default_rng(11)
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    for y in range(480):
        t = y / 480
        img[y, :] = (75 + int(40 * t), 110 + int(30 * t), 150 + int(30 * t))  # BGR brownish (R high)
    for _ in range(500):
        cx, cy = int(rng.integers(0, 640)), int(rng.integers(0, 480))
        r = int(rng.integers(2, 10))
        shade = int(rng.integers(90, 180))
        cv2.circle(img, (cx, cy), r, (shade - 30, shade, shade + 35), -1)
    noise = rng.normal(0, 10, img.shape)
    img = np.clip(img.astype(float) + noise, 0, 255).astype(np.uint8)
    return img


if __name__ == "__main__":
    _save("clear_tap.png", make_clear())
    _save("algal_lake.png", make_algal())
    _save("turbid_river.png", make_turbid())
