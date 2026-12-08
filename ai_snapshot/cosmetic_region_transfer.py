"""Experimental eye/lip-only DiffAM composite that preserves source skin.

The images must share the same aligned 256x256 crop. This is a post-processing
candidate, not a retrained diffusion model or a validated privacy method.
"""

import argparse
import json
from pathlib import Path

import cv2
import dlib
import numpy as np


PREDICTOR = Path(__file__).resolve().parent / "weights/shape_predictor_68_face_landmarks.dat"


def points_for(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    faces = dlib.get_frontal_face_detector()(gray, 1)
    if len(faces) != 1:
        raise ValueError(f"Expected one face; found {len(faces)}")
    shape = dlib.shape_predictor(str(PREDICTOR))(gray, faces[0])
    return np.array([(shape.part(i).x, shape.part(i).y) for i in range(68)], dtype=np.float32)


def cosmetic_mask(points, eye_scale=1.0, lip_scale=1.0, feather=5.0,
                  lip_shape="ellipse", lip_feather=1.5,
                  lip_interior="preserve_source"):
    if not .5 <= eye_scale <= 1.5 or not .5 <= lip_scale <= 1.5 or not 0 <= feather <= 15:
        raise ValueError("Mask scale or feather out of range")
    if (lip_shape not in ("ellipse", "polygon") or not 0 <= lip_feather <= 5 or
            lip_interior not in ("preserve_source", "transfer")):
        raise ValueError("Lip shape or feather out of range")
    mask = np.zeros((256, 256), dtype=np.uint8)
    for brow_ids, eye_ids in ((range(17, 22), range(36, 42)),
                              (range(22, 27), range(42, 48))):
        brow = points[list(brow_ids)]
        eye = points[list(eye_ids)]
        group = np.vstack([brow, eye])
        center = np.rint(group.mean(axis=0)).astype(int)
        x_radius = int(np.ceil((group[:, 0].max() - group[:, 0].min()) * .62 * eye_scale))
        y_radius = int(np.ceil((group[:, 1].max() - group[:, 1].min()) * .72 * eye_scale))
        cv2.ellipse(mask, tuple(center), (x_radius, y_radius), 0, 0, 360, 255, -1,
                    lineType=cv2.LINE_AA)
    if lip_shape == "ellipse":
        lips = points[48:60]
        center = np.rint(lips.mean(axis=0)).astype(int)
        x_radius = int(np.ceil((lips[:, 0].max() - lips[:, 0].min()) * .60 * lip_scale))
        y_radius = int(np.ceil((lips[:, 1].max() - lips[:, 1].min()) * .72 * lip_scale))
        cv2.ellipse(mask, tuple(center), (x_radius, y_radius), 0, 0, 360, 255, -1,
                    lineType=cv2.LINE_AA)
        if feather:
            return cv2.GaussianBlur(mask.astype(np.float32) / 255, (0, 0), feather)
        return mask.astype(np.float32) / 255
    # The former oval included philtrum skin above the upper lip. Keep the
    # transferred pixels inside the actual outer lip boundary instead.
    eye_mask = mask.astype(np.float32) / 255
    if feather:
        eye_mask = cv2.GaussianBlur(eye_mask, (0, 0), feather)
    lips = points[48:60]
    center = lips.mean(axis=0)
    lip_points = np.rint(center + (lips - center) * lip_scale).astype(np.int32)
    lip_mask = np.zeros_like(mask)
    cv2.fillPoly(lip_mask, [lip_points], 255)
    if lip_interior == "preserve_source":
        cv2.fillPoly(lip_mask, [np.rint(points[60:68]).astype(np.int32)], 0)
    lip_alpha = lip_mask.astype(np.float32) / 255
    if lip_feather:
        lip_alpha = cv2.GaussianBlur(lip_alpha, (0, 0), lip_feather)
    return np.maximum(eye_mask, lip_alpha)


def composite(source_path, diffam_path, output_path, eye_scale=1.0,
              lip_scale=1.0, feather=5.0, lip_shape="ellipse", lip_feather=1.5,
              lip_interior="preserve_source"):
    source = cv2.imread(str(source_path), cv2.IMREAD_COLOR)
    diffam = cv2.imread(str(diffam_path), cv2.IMREAD_COLOR)
    if source is None or diffam is None or source.shape != (256, 256, 3) or diffam.shape != source.shape:
        raise ValueError("Inputs must be aligned RGB 256x256 images")
    points = points_for(source)
    mask = cosmetic_mask(points, eye_scale, lip_scale, feather, lip_shape,
                         lip_feather, lip_interior)
    output = np.rint(source.astype(np.float32) * (1 - mask[:, :, None]) +
                     diffam.astype(np.float32) * mask[:, :, None]).astype(np.uint8)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output_path), output):
        raise OSError(f"Could not save {output_path}")
    return {"changed_fraction": float(np.any(output != source, axis=2).mean()),
            "mask_mean": float(mask.mean()),
            "eye_scale": eye_scale, "lip_scale": lip_scale, "feather": feather,
            "lip_shape": lip_shape, "lip_feather": lip_feather,
            "lip_interior": lip_interior}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--diffam", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--eye-scale", type=float, default=1.0)
    p.add_argument("--lip-scale", type=float, default=1.0)
    p.add_argument("--feather", type=float, default=5.0)
    p.add_argument("--lip-shape", choices=("ellipse", "polygon"), default="ellipse")
    p.add_argument("--lip-feather", type=float, default=1.5)
    p.add_argument("--lip-interior", choices=("preserve_source", "transfer"),
                   default="preserve_source")
    a = p.parse_args()
    print(json.dumps(composite(a.source, a.diffam, a.output,
                               a.eye_scale, a.lip_scale, a.feather,
                               a.lip_shape, a.lip_feather, a.lip_interior)))
