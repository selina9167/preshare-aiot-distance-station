"""Transfer eye makeup and recolor the source lip shape from a style photo.

SSAT++ supplies the eye-region candidate. The target's original lip geometry
and texture supply the lip pixels, avoiding asymmetric model lip artifacts.
This is deterministic image postprocessing, not model training.
"""

import argparse
import base64
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, PngImagePlugin

from cosmetic_region_transfer import cosmetic_mask, points_for
from reference_eye_refine import refine as refine_blue_eye_makeup


def polygon_mask(points, shape, scale=1.0, inner=False):
    ids = slice(60, 68) if inner else slice(48, 60)
    contour = points[ids]
    center = contour.mean(axis=0)
    contour = np.rint(center + (contour - center) * scale).astype(np.int32)
    mask = np.zeros(shape[:2], dtype=np.uint8)
    cv2.fillPoly(mask, [contour], 255)
    return mask


def robust_stats(lab, mask):
    pixels = lab[mask > 0]
    if len(pixels) < 25:
        raise ValueError("Could not measure enough lip pixels")
    return np.median(pixels, axis=0), np.percentile(pixels, 75, axis=0) - np.percentile(pixels, 25, axis=0)


def composite(source_path, transfer_path, reference_path, output_path,
              eye_scale=0.5, lip_scale=1.03, lip_feather=0.8):
    source = cv2.imread(str(source_path), cv2.IMREAD_COLOR)
    transfer = cv2.imread(str(transfer_path), cv2.IMREAD_COLOR)
    reference = cv2.imread(str(reference_path), cv2.IMREAD_COLOR)
    if any(im is None or im.shape != (256, 256, 3) for im in (source, transfer, reference)):
        raise ValueError("All inputs must be aligned RGB 256x256 images")
    source_points = points_for(source)
    reference_points = points_for(reference)
    source_lip = polygon_mask(source_points, source.shape)
    reference_lip = polygon_mask(reference_points, reference.shape)
    cv2.fillPoly(source_lip, [np.rint(source_points[60:68]).astype(np.int32)], 0)
    cv2.fillPoly(reference_lip, [np.rint(reference_points[60:68]).astype(np.int32)], 0)
    source_lab = cv2.cvtColor(source, cv2.COLOR_BGR2LAB).astype(np.float32)
    reference_lab = cv2.cvtColor(reference, cv2.COLOR_BGR2LAB).astype(np.float32)
    source_median, source_iqr = robust_stats(source_lab, source_lip)
    reference_median, reference_iqr = robust_stats(reference_lab, reference_lip)

    # Normalize lip chroma to the reference while retaining source lip shading.
    # Clipped local variation prevents strongly saturated source makeup from
    # dominating a subtle reference, and avoids painting a uniform flat patch.
    scale = np.clip(reference_iqr / np.maximum(source_iqr, 3), 0.35, 1.1)
    colour = source_lab.copy()
    colour[:, :, 0] = reference_median[0] + (source_lab[:, :, 0] - source_median[0]) * 0.82
    for channel in (1, 2):
        colour[:, :, channel] = (reference_median[channel] +
                                  (source_lab[:, :, channel] - source_median[channel]) * scale[channel])
    colour = cv2.cvtColor(np.clip(colour, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)

    lip_alpha = polygon_mask(source_points, source.shape, scale=lip_scale).astype(np.float32) / 255
    if lip_feather:
        lip_alpha = cv2.GaussianBlur(lip_alpha, (0, 0), lip_feather)
    # Retain visible teeth from the input rather than tinting them with lipstick.
    inner = polygon_mask(source_points, source.shape, inner=True) > 0
    teeth_like = (source_lab[:, :, 0] > 145) & (
        np.abs(source_lab[:, :, 1] - 128) + np.abs(source_lab[:, :, 2] - 128) < 38)
    lip_alpha[inner & teeth_like] = 0

    eye_alpha = cosmetic_mask(source_points, eye_scale=eye_scale, lip_scale=1.0,
                              feather=5.0, lip_shape="polygon", lip_feather=0)
    eye_alpha[max(0, int(source_points[48:60, 1].min()) - 10):, :] = 0
    base = source.astype(np.float32) * (1 - eye_alpha[:, :, None]) + transfer.astype(np.float32) * eye_alpha[:, :, None]
    result = np.rint(base * (1 - lip_alpha[:, :, None]) + colour.astype(np.float32) * lip_alpha[:, :, None]).astype(np.uint8)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output_path), result):
        raise OSError(f"Could not write {output_path}")
    eye_refinement = refine_blue_eye_makeup(source_path, output_path,
                                           reference_path, output_path)
    final = cv2.imread(str(output_path), cv2.IMREAD_COLOR)
    # Separate region maps let the web client blend each makeup region without
    # further model inference. Cover both ordinary shadow and the cleanup band.
    from reference_eye_refine import makeup_region
    eye_region = makeup_region(source, source_points).astype(np.uint8) * 255
    for ids in (slice(36, 42), slice(42, 48)):
        cv2.fillPoly(eye_region, [np.rint(source_points[ids]).astype(np.int32)], 255)
    eye_region = cv2.GaussianBlur(cv2.dilate(eye_region, np.ones((9, 9), np.uint8)), (0, 0), 2)
    lip_region = np.rint(lip_alpha * 255).astype(np.uint8)
    encoded_masks = {}
    for name, mask in (("eye_mask.png", eye_region), ("lip_mask.png", lip_region)):
        if not cv2.imwrite(str(output_path.parent / name), mask):
            raise OSError(f"Could not save {name}")
        encoded_masks[name] = base64.b64encode((output_path.parent / name).read_bytes()).decode("ascii")
    # Keep the result self-contained and compatible with already running servers.
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("BloomRegionMasks", json.dumps(encoded_masks))
    Image.fromarray(cv2.cvtColor(final, cv2.COLOR_BGR2RGB)).save(output_path, pnginfo=metadata)
    return {"method": "reference_lip_colour_on_source_geometry", "eye_scale": eye_scale,
            "lip_scale": lip_scale, "lip_feather": lip_feather,
            "source_lip_median_lab": source_median.tolist(),
            "reference_lip_median_lab": reference_median.tolist(),
            "source_lip_iqr_lab": source_iqr.tolist(),
            "reference_lip_iqr_lab": reference_iqr.tolist(),
            "teeth_protected_pixels": int(np.count_nonzero(inner & teeth_like)),
            "changed_fraction": float(np.any(final != source, axis=2).mean()),
            "eye_refinement": eye_refinement}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--transfer", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--eye-scale", type=float, default=0.5)
    p.add_argument("--lip-scale", type=float, default=1.03)
    p.add_argument("--lip-feather", type=float, default=0.8)
    a = p.parse_args()
    print(json.dumps(composite(a.source, a.transfer, a.reference, a.output,
                               a.eye_scale, a.lip_scale, a.lip_feather)))
