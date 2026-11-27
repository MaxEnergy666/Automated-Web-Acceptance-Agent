"""Install the exact public ONNX model and tokenizer used by the P4 snapshot."""

import argparse
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

MODEL = "bge-small-zh-v1.5"
RELEASE = "46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59"
SOURCE = f"https://huggingface.co/Qdrant/{MODEL}/resolve/{RELEASE}"
FILES = {
    "config.json": (739, "9088751d39abbf86ec3d19ffca92ad62ad19075f7e59712e6c71217fa125d1d3"),
    "model_optimized.onnx": (94781076, "1294ea4b6331115a353d81f96b85e8c8d7fdcc284453d5b2fab5b016230aad38"),
    "ort_config.json": (1234, "97e78d1d21c2eb719e865b018f17915df6a12ed987446eb7f3f3a783a5afb1e1"),
    "special_tokens_map.json": (125, "b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3"),
    "tokenizer.json": (439125, "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26"),
    "tokenizer_config.json": (367, "e6f3b96db926a37d4039995fbf5ad17de158dfb8f6343d607e4dbaad18d75f5a"),
    "vocab.txt": (109540, "45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c"),
}


def default_directory():
    state = Path(os.getenv("ACCEPTANCE_STATE_DIR", Path.home() / ".local/state/website-acceptance/p2"))
    cache = Path(os.getenv("ACCEPTANCE_EMBEDDING_CACHE", state / "models"))
    return Path(os.getenv("ACCEPTANCE_EMBEDDING_MODEL_DIR", cache / MODEL)).expanduser()


def verify(directory):
    for name, (size, digest) in FILES.items():
        path = directory / name
        if path.stat().st_size != size:
            raise ValueError(f"unexpected file size for {name}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"checksum mismatch for {name}")


def copy_bounded(source, target, size):
    with source, target.open("xb") as output:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            size -= len(chunk)
            if size < 0:
                raise ValueError(f"unexpected file size for {target.name}")
            output.write(chunk)


def install(destination, source_dir):
    if destination.exists():
        verify(destination)
        return
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="p4-embedding-", dir=destination.parent) as temporary:
        staged = Path(temporary) / MODEL
        staged.mkdir(mode=0o700)
        for name, (size, _) in FILES.items():
            source = (source_dir / name).open("rb") if source_dir else urlopen(f"{SOURCE}/{name}", timeout=45)
            copy_bounded(source, staged / name, size)
        verify(staged)
        try:
            staged.rename(destination)
        except OSError:
            if not destination.is_dir():
                raise
            verify(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=default_directory(), help="model directory to create or verify")
    parser.add_argument("--from-dir", type=Path, help="copy from previously downloaded files instead of downloading")
    args = parser.parse_args()
    try:
        install(args.directory, args.from_dir)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Model installation failed: {error}\n")
    print(f"Verified {MODEL} at revision {RELEASE} in {args.directory}")


if __name__ == "__main__":
    main()
