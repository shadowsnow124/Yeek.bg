"""Downloads the AI models into the models folder. Setup.bat runs this.

Each model comes with code that runs on this PC, so the exact versions are fixed here
and every file is checked. Running it again only fetches what is missing or damaged.
"""
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Name: (version on Hugging Face, {file: its SHA-256})
MODELS = {
    "BiRefNet_lite": ("2ae66b9b0d60c56f52edeb37328a1fa5e425bfcc", {
        "config.json": "9dc8614fccddd40c601aeadc69b9db6dd820598179b2a2198492e6ffa016a824",
        "BiRefNet_config.py": "e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52",
        "birefnet.py": "af8568b5be406bf4d2a68a7ed6d72e40f73b37a1fb6fc9ebd71b5b3cbcd069c9",
        "model.safetensors": "4417d89795250e698c3cb0ae8df15743810065f646f48a694fdfa7ca052d0815",
    }),
    "BiRefNet": ("ee8863f3d5a45cee9a24359528309b5b8b8ced06", {
        "config.json": "c97ea21569daf66b205491a4635147dd3bc42c7c168b89d7d75b53f67ef548ae",
        "BiRefNet_config.py": "e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52",
        "birefnet.py": "208771ae626f653d64128fbf2d6ac9f8e645c5cc5e286258a73ec3322bbfe5ef",
        "model.safetensors": "9ab37426bf4de0567af6b5d21b16151357149139362e6e8992021b8ce356a154",
    }),
    "BiRefNet_HR": ("076862d288157a5a3bd2b3febeb47d0c76a042e9", {
        "config.json": "9afedeafb3250180fb7f74a7c7b179e192b20927feedcb10761f26568a86ce4a",
        "BiRefNet_config.py": "e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52",
        "birefnet.py": "2a45b4e0ece72d7c4212bca1a988e7d7e52bfe9f98ec59c58b8809c8a8b7a831",
        "model.safetensors": "9d678bafec0b0019fbb073b7fd02f05ede25dc4b15254f23b2fb0be333200c0d",
    }),
    "BiRefNet_HR-matting": ("235c7cfcaf922db398d9ef61365f7709dea159f0", {
        "config.json": "d0b779ee9a76bf079673c5852c346f439591f016ca0d778a87bbd1dcbe24398a",
        "BiRefNet_config.py": "e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52",
        "birefnet.py": "2a45b4e0ece72d7c4212bca1a988e7d7e52bfe9f98ec59c58b8809c8a8b7a831",
        "model.safetensors": "a5a4de698739ea5e0e8bbab28e1b293dde95092b87a442d566cbc585c53cef55",
    }),
}


def bad_files(folder: Path, files: dict[str, str]) -> list[str]:
    """The files that are missing or damaged."""
    bad = []
    for name, sha256 in files.items():
        try:
            with open(folder / name, "rb") as file:
                good = hashlib.file_digest(file, "sha256").hexdigest() == sha256
        except OSError:
            good = False
        if not good:
            bad.append(name)
    return bad


def ready(folder: Path, files: dict[str, str]) -> bool:
    return not bad_files(folder, files)


def download(name: str, folder: Path, version: str, bad: list[str]) -> None:
    from huggingface_hub import snapshot_download
    there = [file for file in bad if (folder / file).exists()]
    gone = [file for file in bad if file not in there]
    # Damaged files must be forced, or they can be taken for good ones. Missing files aren't,
    # so that a download that was cut off carries on where it stopped.
    for files, force in ((gone, False), (there, True)):
        if files:
            snapshot_download(f"ZhengPeng7/{name}", revision=version, allow_patterns=files,
                              local_dir=folder, force_download=force)


def main():
    os.environ["HF_HOME"] = str(ROOT / ".cache" / "hf")  # leave nothing outside this folder
    failed = []
    for name, (version, files) in MODELS.items():
        folder = ROOT / "models" / name
        bad = bad_files(folder, files)
        if not bad:
            print(f"{name}: already here")
            continue
        print(f"{name}: downloading", flush=True)
        try:
            download(name, folder, version, bad)
        except Exception as error:
            print(f"{name}: {error}", flush=True)
        if not ready(folder, files):
            failed.append(name)
    if failed:
        sys.exit(f"Couldn't download {', '.join(failed)}. Check your internet connection, then try again.")


if __name__ == "__main__":
    main()
