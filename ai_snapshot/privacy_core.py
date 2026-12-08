"""Shared fixed 8/255 upper-eye candidate functions from the existing project."""
from pathlib import Path
import cv2,numpy as np,torch
import torch.nn.functional as F
from PIL import Image
from cosmetic_region_transfer import points_for

def build_mask(source_path, seg_path, include_cheeks=True, upper_eyes_only=False):
    source = cv2.imread(str(source_path))
    labels = np.asarray(Image.open(seg_path).convert("L"))
    if source is None or source.shape != (256, 256, 3) or labels.shape != (256, 256):
        raise ValueError("原圖或人臉分割圖尺寸不符")
    p = points_for(source)
    mask = np.zeros((256, 256), np.uint8)
    for brow, eye in ((p[17:22], p[36:42]), (p[22:27], p[42:48])):
        group = np.vstack((brow, eye))
        center = np.rint(group.mean(axis=0)).astype(int)
        rx = int(np.ceil(np.ptp(group[:, 0]) * .57))
        ry = int(np.ceil(np.ptp(group[:, 1]) * .63))
        cv2.ellipse(mask, tuple(center), (max(3, rx), max(3, ry)), 0, 0, 360, 255, -1)
        if upper_eyes_only:
            lower_edge = int(round(np.mean(eye[:, 1])))
            mask[lower_edge + 1:, max(0, center[0] - rx):min(256, center[0] + rx + 1)] = 0
        # Keep pupil, iris and eyelid pixels unchanged.
        eye_poly = cv2.convexHull(np.rint(eye).astype(np.int32))
        cv2.fillConvexPoly(mask, eye_poly, 0)
        cv2.polylines(mask, [np.rint(brow).astype(np.int32)], False, 255, 4)
    if include_cheeks:
        # Small cheek ellipses sit lateral to the nose and above the smile lines.
        eye_y = float(np.mean(p[36:48, 1]))
        for jaw_index, nose_index in ((2, 31), (14, 35)):
            center_x = int(round(.62 * p[jaw_index, 0] + .38 * p[nose_index, 0]))
            center_y = int(round(eye_y + .29 * (p[57, 1] - eye_y)))
            cv2.ellipse(mask, (center_x, center_y), (14, 10), 0, 0, 360, 255, -1)
    # Only facial skin, eyebrows and eye makeup; protect nose, lips, mouth,
    # hair, background, and image regions outside the face segmentation.
    permitted = np.isin(labels, (1, 2, 3, 4, 5)).astype(np.uint8)
    mask = cv2.bitwise_and(mask, mask, mask=permitted)
    mask = cv2.GaussianBlur(mask.astype(np.float32) / 255, (0, 0), 1.2)
    mask[~np.isin(labels, (1, 2, 3, 4, 5))] = 0
    if not .003 < float(mask.mean()) < .12:
        raise ValueError(f"妝容遮罩面積異常：{mask.mean():.4f}")
    return mask

def embedding(model, image):
    small = F.interpolate(image * 2 - 1, size=(112, 112), mode="bilinear", align_corners=False)
    return F.normalize(model(small), dim=1)

def bounded_delta(grid, epsilon, mask_tensor, color_mode, direction):
    field = F.interpolate(grid, size=(256, 256), mode="bicubic", align_corners=False)
    if direction == "darken":
        delta = -torch.sigmoid(field) * epsilon * mask_tensor
    else:
        delta = torch.tanh(field) * epsilon * mask_tensor
    if color_mode == "neutral":
        delta = delta.expand(-1, 3, -1, -1)
    return delta
