"""Portable picture-only pipeline, adapted from the tested local demo."""
import base64,hashlib,json,os,subprocess,sys,time,uuid
from pathlib import Path
import cv2,numpy as np,torch
from PIL import Image
from dataset_makeup import MakeupDataset
from model import MakeupGAN
from options import MakeupOptions
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'vendor'))
from face_parsing.model import BiSeNet

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write_json(p,d):Path(p).write_text(json.dumps(d,ensure_ascii=False,indent=2))
class Pipeline:
    def __init__(self,gpu=0):
        torch.set_num_threads(4)
        self.device=torch.device(f'cuda:{gpu}' if gpu>=0 else 'cpu')
        if gpu>=0 and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable; use --gpu -1 for CPU')
        self.opts=MakeupOptions().parser.parse_args([]);self.opts.phase='test_pair';self.opts.gpu=gpu
        opts=MakeupOptions().parser.parse_args([]);opts.phase='test_pair';opts.dataroot=str(ROOT/'examples/images')
        self.dataset=MakeupDataset(opts)
        self.model=MakeupGAN(self.opts);self.model.resume(str(ROOT/'weights/ssatpp_00999.pth'));self.model.eval().requires_grad_(False)
        self.parser=BiSeNet(n_classes=19).to(self.device)
        self.parser.load_state_dict(torch.load(ROOT/'weights/face_parsing_79999.pth',map_location=self.device),strict=True)
        self.parser.eval().requires_grad_(False)
        self.detector=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml')
    def prepare(self, image, role, run_dir):
        rgb = np.asarray(image)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        faces = self.detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5,
                                               minSize=(60, 60))
        rotation = 0
        selection = "single_face"
        if len(faces) > 1:
            # Haar occasionally treats clothing or high-contrast background as
            # a second face. Accept a dominant face only when clearly larger.
            ordered = sorted(faces, key=lambda box: int(box[2]) * int(box[3]), reverse=True)
            if int(ordered[0][2]) * int(ordered[0][3]) >= 1.5 * int(ordered[1][2]) * int(ordered[1][3]):
                faces = ordered[:1]
                selection = "dominant_face"
        if len(faces) == 0:
            # A deterministic small-angle fallback helps tilted portrait
            # photos without changing already successful frontal inputs.
            for angle in (10, -10, 15, -15, 20, -20):
                center = (image.width / 2, image.height / 2)
                matrix = cv2.getRotationMatrix2D(center, angle, 1)
                rotated = cv2.warpAffine(rgb, matrix, image.size,
                                         flags=cv2.INTER_LINEAR,
                                         borderMode=cv2.BORDER_REFLECT_101)
                found = self.detector.detectMultiScale(
                    cv2.cvtColor(rotated, cv2.COLOR_RGB2GRAY),
                    scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
                if len(found) == 1:
                    image = Image.fromarray(rotated)
                    faces = found
                    rotation = angle
                    selection = "rotation_fallback"
                    break
        if len(faces) != 1:
            raise ValueError(f"{role} 偵測到 {len(faces)} 張臉；請上傳單人、正面、清晰的照片")
        x, y, w, h = map(int, faces[0])
        # Square crop with a face margin, constrained to actual pixels: no black padding.
        # Face alignment is not guaranteed.
        side = min(int(max(w, h) * 1.55), image.width, image.height)
        cx, cy = x + w // 2, y + h // 2 + int(h * .1)
        left = max(0, min(cx - side // 2, image.width - side))
        top = max(0, min(cy - side // 2, image.height - side))
        crop = image.crop((left, top, left + side, top + side)).resize(
            (256, 256), Image.Resampling.LANCZOS)
        return self.prepare_256(crop, role, run_dir, {"face_box": [x, y, w, h],
            "crop": [left, top, side], "rotation_degrees": rotation,
            "face_selection": selection})

    def prepare_256(self, image, role, run_dir, geometry=None):
        image = image.convert("RGB")
        if image.size != (256, 256):
            raise ValueError("模型中間影像必須是 256×256")
        path = run_dir / f"{role}.png"
        image.save(path)
        array = np.asarray(image).astype(np.float32) / 255.0
        normalized = (array - np.array([.485, .456, .406], dtype=np.float32)) / np.array(
            [.229, .224, .225], dtype=np.float32)
        tensor = torch.from_numpy(normalized.transpose(2, 0, 1)[None]).to(self.device)
        with torch.inference_mode():
            labels = self.parser(tensor)[0].argmax(dim=1)[0].byte().cpu().numpy()
        if np.count_nonzero(labels == 1) < 500:
            raise ValueError(f"{role} 人臉分割失敗，請更換正面照片")
        seg_path = run_dir / f"{role}_seg.png"
        Image.fromarray(labels, mode="L").save(seg_path)
        parse = self.dataset.load_parse(str(seg_path))
        masks = self.dataset.local_masks(parse)
        return {
            "path": path, "seg_path": seg_path, "image": torch.from_numpy(
                (array * 2 - 1).transpose(2, 0, 1)[None].copy()).float(),
            "parse": torch.from_numpy(parse.transpose(2, 0, 1)[None].copy()).float(),
            "masks": [torch.from_numpy(mask.transpose(2, 0, 1)[None].copy()).float()
                      for mask in masks],
            "geometry": geometry or {"source": "SSAT++ stage 1 output", "size": [256, 256]},
        }

    @staticmethod
    def pair_data(nonmakeup, makeup):
        data = {"non_makeup": nonmakeup["image"], "makeup": makeup["image"],
                "non_makeup_parse": nonmakeup["parse"], "makeup_parse": makeup["parse"]}
        for prefix, entry in (("non_makeup", nonmakeup), ("makeup", makeup)):
            for suffix, value in zip(("all", "face", "brow", "eye", "lip"), entry["masks"]):
                data[f"{prefix}_{suffix}_mask"] = value
        return data

    @staticmethod
    def save_output(tensor, path):
        pixels = ((tensor[0, :3].detach().cpu().permute(1, 2, 0).numpy() + 1) * 127.5)
        Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGB").save(path)
