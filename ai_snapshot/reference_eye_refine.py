"""Reference-guided cleanup of blue eye makeup left by SSAT++.

This conservative postprocess changes chroma only within the source eye-makeup
region when the source has blue/cyan makeup and the reference does not. The eye
opening (iris, sclera and lashes inside the landmark polygon) is protected.
It is deterministic image processing; no model weights are trained.
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from cosmetic_region_transfer import cosmetic_mask, points_for


BLUE_HUE_MIN = 85  # OpenCV HSV hue is 0..179.
BLUE_HUE_MAX = 132
MIN_SATURATION = 55


def makeup_region(image, points):
    mask = cosmetic_mask(points, eye_scale=1.1, lip_scale=1.0, feather=0,
                         lip_shape="polygon", lip_feather=0) > .5
    # Include a narrow band under each eye for eyeliner/tear-shaped makeup.
    # A blue pixel still has to pass the colour gate before it is changed.
    for ids in (slice(36, 42), slice(42, 48)):
        eye = points[ids]
        left = max(0, int(np.floor(eye[:, 0].min())) - 10)
        right = min(image.shape[1], int(np.ceil(eye[:, 0].max())) + 11)
        top = max(0, int(np.floor(eye[:, 1].max())) - 2)
        bottom = min(image.shape[0], int(np.ceil(eye[:, 1].max())) + 27)
        mask[top:bottom, left:right] = True
    mask[max(0, int(points[48:60, 1].min()) - 10):, :] = False
    eye_opening = np.zeros(image.shape[:2], dtype=np.uint8)
    for ids in (slice(36, 42), slice(42, 48)):
        cv2.fillPoly(eye_opening, [np.rint(points[ids]).astype(np.int32)], 255)
    eye_opening = cv2.dilate(eye_opening, np.ones((5, 5), np.uint8))
    return mask & (eye_opening == 0)


def lower_eye_region(shape, points):
    region = np.zeros(shape[:2], dtype=np.uint8)
    for ids in (slice(36, 42), slice(42, 48)):
        eye = points[ids]
        left = max(0, int(np.floor(eye[:, 0].min())) - 10)
        right = min(shape[1], int(np.ceil(eye[:, 0].max())) + 11)
        top = max(0, int(np.ceil(eye[:, 1].max())) + 3)
        bottom = min(shape[0], int(np.ceil(eye[:, 1].max())) + 27)
        region[top:bottom, left:right] = 1
    return region


def blue_pixels(image, region):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    saturated_blue = ((hsv[:, :, 0] >= BLUE_HUE_MIN) &
                      (hsv[:, :, 0] <= BLUE_HUE_MAX) &
                      (hsv[:, :, 1] >= MIN_SATURATION))
    # Pale blue makeup can have low HSV saturation, especially under an eye.
    cool_tint = (lab[:, :, 2] < 125) & (lab[:, :, 1] < 142)
    return region & (saturated_blue | cool_tint)


def refine(source_path, current_path, reference_path, output_path, dark_strength=0.0):
    if not 0 <= dark_strength <= 1:
        raise ValueError("dark_strength must be between 0 and 1")
    source, current, reference = [cv2.imread(str(path), cv2.IMREAD_COLOR)
                                  for path in (source_path, current_path, reference_path)]
    if any(image is None or image.shape != (256, 256, 3)
           for image in (source, current, reference)):
        raise ValueError("Expected three 256x256 colour images")
    source_points = points_for(source)
    reference_points = points_for(reference)
    source_region = makeup_region(source, source_points)
    reference_region = makeup_region(reference, reference_points)
    source_blue = blue_pixels(source, source_region)
    reference_blue = blue_pixels(reference, reference_region)
    source_fraction = float(source_blue.sum() / max(1, source_region.sum()))
    reference_fraction = float(reference_blue.sum() / max(1, reference_region.sum()))
    output = current.copy()
    inpainted_pixels = 0
    softened_dark_pixels = 0
    applied = source_blue.sum() >= 30 and source_fraction >= .01 and reference_fraction < .02
    target_ab = None
    if applied:
        reference_lab = cv2.cvtColor(reference, cv2.COLOR_BGR2LAB).astype(np.float32)
        reference_hsv = cv2.cvtColor(reference, cv2.COLOR_BGR2HSV)
        dark = (reference_region & (reference_lab[:, :, 0] < 120) &
                (reference_hsv[:, :, 1] > 35))
        sample = reference_lab[dark if dark.sum() >= 30 else reference_region]
        target_ab = np.median(sample[:, 1:3], axis=0)
        current_lab = cv2.cvtColor(current, cv2.COLOR_BGR2LAB).astype(np.float32)
        neutral_lab = current_lab.copy()
        neutral_lab[:, :, 1:3] = target_ab
        neutral = cv2.cvtColor(np.rint(neutral_lab).astype(np.uint8), cv2.COLOR_LAB2BGR)
        # Feather only the selected colour and clip back to the protected eye region.
        alpha = cv2.GaussianBlur(source_blue.astype(np.float32), (0, 0), 1.2)
        alpha *= source_region.astype(np.float32) * .95
        output = np.rint(current.astype(np.float32) * (1 - alpha[:, :, None]) +
                         neutral.astype(np.float32) * alpha[:, :, None]).astype(np.uint8)
        # Remove a pale blue trail below the eye. Chroma matching alone turns
        # such a trail gray but leaves its unnatural bright/dark shape intact.
        lower = lower_eye_region(source.shape, source_points)
        trail = source_blue & (lower > 0)
        if trail.sum() >= 5:
            trail = cv2.dilate(trail.astype(np.uint8), np.ones((5, 5), np.uint8))
            trail *= lower
            inpainted_pixels = int(trail.sum())
            output = cv2.inpaint(output, trail, 3, cv2.INPAINT_TELEA)
        if dark_strength:
            # Near a mismatching blue eye shadow, fade its heavy dark halo while
            # keeping the eye opening, lashline and brow geometry intact.
            source_lab = cv2.cvtColor(source, cv2.COLOR_BGR2LAB)
            near_blue = cv2.dilate(source_blue.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
            eye_opening = np.zeros(source.shape[:2], np.uint8)
            brow = np.zeros_like(eye_opening)
            for eye_ids, brow_ids in ((slice(36, 42), slice(17, 22)),
                                      (slice(42, 48), slice(22, 27))):
                cv2.fillPoly(eye_opening, [np.rint(source_points[eye_ids]).astype(np.int32)], 255)
                cv2.polylines(brow, [np.rint(source_points[brow_ids]).astype(np.int32)],
                              False, 255, 3)
            protected = cv2.dilate(eye_opening, np.ones((9, 9), np.uint8)) > 0
            protected |= cv2.dilate(brow, np.ones((7, 7), np.uint8)) > 0
            dark = source_region & near_blue & (source_lab[:, :, 0] < 110) & ~protected
            if dark.sum() >= 10:
                dark = cv2.dilate(dark.astype(np.uint8), np.ones((3, 3), np.uint8))
                dark *= (source_region & ~protected).astype(np.uint8)
                softened_dark_pixels = int(dark.sum())
                repaired = cv2.inpaint(output, dark, 4, cv2.INPAINT_TELEA)
                alpha_dark = cv2.GaussianBlur(dark.astype(np.float32), (0, 0), 1.4)
                alpha_dark *= dark_strength * (source_region & ~protected)
                output = np.rint(output.astype(np.float32) * (1 - alpha_dark[:, :, None]) +
                                 repaired.astype(np.float32) * alpha_dark[:, :, None]).astype(np.uint8)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output_path), output):
        raise OSError(f"Could not save {output_path}")
    return {"applied": bool(applied), "source_blue_pixels": int(source_blue.sum()),
            "source_eye_region_pixels": int(source_region.sum()),
            "reference_blue_pixels": int(reference_blue.sum()),
            "source_blue_fraction": source_fraction,
            "reference_blue_fraction": reference_fraction,
            "reference_dark_ab": target_ab.tolist() if target_ab is not None else None,
            "under_eye_inpainted_pixels": inpainted_pixels,
            "softened_dark_pixels": softened_dark_pixels,
            "dark_strength": dark_strength,
            "changed_pixels": int(np.any(output != current, axis=2).sum())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dark-strength", type=float, default=0.0)
    args = parser.parse_args()
    print(json.dumps(refine(args.source, args.current, args.reference, args.output,
                            args.dark_strength)))
