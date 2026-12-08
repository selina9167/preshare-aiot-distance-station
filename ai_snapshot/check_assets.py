"""Check local model assets; never download models or read API credentials."""
import argparse
import hashlib
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protect", action="store_true")
    parser.add_argument("--swap", action="store_true")
    parser.add_argument("--verify-hashes", action="store_true")
    parser.add_argument("--prepare-dirs", action="store_true")
    args = parser.parse_args()
    if args.prepare_dirs:
        for path in ["examples/images/non-makeup", "examples/images/makeup", "examples/images/warp", "weights", "samples"]:
            (ROOT / path).mkdir(parents=True, exist_ok=True)
        print("Prepared local directories. Models and photos are not downloaded.")
    required = {"ssatpp_00999.pth", "face_parsing_79999.pth", "shape_predictor_68_face_landmarks.dat"}
    if args.protect or args.swap:
        required.add("irse50.pth")
    if args.swap:
        required.update(["blendswap.pth", "det_10g.onnx"])
    assets = {Path(row["path"]).name: row for row in json.loads((ROOT / "MODEL_ASSETS.json").read_text())}
    ready = True
    for name in sorted(required):
        path = ROOT / "weights" / name
        if not path.is_file():
            print("MISSING", name)
            ready = False
            continue
        if path.stat().st_size != assets[name]["bytes"]:
            print("SIZE_MISMATCH", name)
            ready = False
            continue
        if args.verify_hashes:
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != assets[name]["sha256"]:
                print("HASH_MISMATCH", name)
                ready = False
                continue
        print("OK", name)
    print("Asset presence is not proof of an executed inference or valid license.")
    raise SystemExit(0 if ready else 1)

if __name__ == "__main__":
    main()
