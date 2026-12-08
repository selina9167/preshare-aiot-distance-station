"""Check syntax, snapshot provenance and unintended public binary/credential files."""
import ast
import ipaddress
import hashlib
import json
from pathlib import Path
import re
ROOT = Path(__file__).resolve().parents[1]
SKIP = {".git", "__pycache__", ".venv", "venv"}
FORBIDDEN = {".pth", ".pt", ".onnx", ".dat", ".pdf", ".jpg", ".jpeg", ".png", ".webp", ".mp4", ".zip"}

def main():
    count = 0
    patterns = [re.compile(r"gh[pousr]_" + r"[A-Za-z0-9]{30,}"), re.compile(r"github_pat_" + r"[A-Za-z0-9_]{30,}")]
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP for part in path.relative_to(ROOT).parts):
            continue
        rel = path.relative_to(ROOT)
        if path.suffix.lower() in FORBIDDEN or path.name in {".env", "id_rsa", "id_ed25519"}:
            raise SystemExit("Unexpected private/binary asset: " + str(rel))
        text = path.read_text(encoding="utf-8")
        if any(pattern.search(text) for pattern in patterns):
            raise SystemExit("Credential-like content: " + str(rel))
        if re.search(r"/(?:home|Users)/[A-Za-z0-9_.-]+/", text):
            raise SystemExit("Private workstation path/address: " + str(rel))
        for address in re.findall(r"(?<![0-9])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9/])", text):
            try:
                if ipaddress.ip_address(address) in ipaddress.ip_network("100.64.0.0/10"):
                    raise SystemExit("Private tailnet address: " + str(rel))
            except ValueError:
                pass
        if path.suffix == ".py":
            ast.parse(text, filename=str(rel))
            count += 1
    for row in json.loads((ROOT / "ai_snapshot/SOURCE_MANIFEST.json").read_text()):
        path = ROOT / "ai_snapshot" / row["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise SystemExit("Snapshot changed without provenance update: " + row["path"])
    print("PASS:", count, "Python sources parsed; snapshot hashes matched; no forbidden public assets found.")
    print("This is not an inference, hardware test, complete secret scan or licensing certification.")

if __name__ == "__main__":
    main()
