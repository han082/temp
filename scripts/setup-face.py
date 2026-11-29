"""Download the OpenCV demo models after dependency installation."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

MODELS = [
    ("face_detection_yunet", "face_detection_yunet_2023mar.onnx",
     "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    ("face_recognition_sface", "face_recognition_sface_2021dec.onnx",
     "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"),
]


def main():
    models = Path(__file__).resolve().parents[1] / "gateway" / "models"
    models.mkdir(exist_ok=True)
    for repo, name, digest in MODELS:
        path = models / name
        if path.exists() and sha256(path.read_bytes()).hexdigest() == digest:
            print(name, "already verified")
            continue
        url = f"https://huggingface.co/opencv/{repo}/resolve/main/{name}"
        with urlopen(url, timeout=60) as response:
            data = response.read(45_000_000)
        if sha256(data).hexdigest() != digest:
            raise SystemExit(f"Unexpected SHA-256 for {name}")
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(path)
        print(name, "downloaded and verified")


if __name__ == "__main__":
    main()
