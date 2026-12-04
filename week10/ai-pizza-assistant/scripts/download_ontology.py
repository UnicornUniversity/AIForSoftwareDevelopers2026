"""Download the original Stanford Pizza Ontology and verify its checksum.

    python scripts/download_ontology.py
    python scripts/download_ontology.py --check

The file is written to ``ontology/pizza.owl`` and never modified afterwards.
If the network is unavailable but a byte-identical local copy already exists,
the script reports that rather than substituting another ontology.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import urllib.request
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from src.config import (  # noqa: E402
    EXPECTED_BYTES,
    EXPECTED_SHA256,
    PIZZA_ONTOLOGY_PATH,
)
from src.vocabulary import ONTOLOGY_URL  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def describe(path: Path) -> None:
    print(f"file:    {path}")
    print(f"bytes:   {path.stat().st_size:,}")
    print(f"sha256:  {sha256(path)}")


def verify(path: Path) -> bool:
    if not path.exists():
        print(f"missing: {path}")
        return False
    size = path.stat().st_size
    digest = sha256(path)
    ok = size == EXPECTED_BYTES and digest.lower() == EXPECTED_SHA256.lower()
    print(f"expected bytes:  {EXPECTED_BYTES:,}")
    print(f"expected sha256: {EXPECTED_SHA256}")
    describe(path)
    print("checksum: OK" if ok else "checksum: MISMATCH")
    return ok


def download(dest: Path) -> bool:
    print(f"downloading {ONTOLOGY_URL}")
    request = urllib.request.Request(
        ONTOLOGY_URL, headers={"User-Agent": "ai-pizza-assistant/1.0"}
    )
    with tempfile.NamedTemporaryFile(delete=False, suffix=".owl") as handle:
        temp_path = Path(handle.name)
        with urllib.request.urlopen(request, timeout=60) as response:
            handle.write(response.read())
    try:
        if not verify(temp_path):
            print("refusing to install a file that does not match the checksum")
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        temp_path.replace(dest)
        print(f"wrote {dest}")
        return True
    finally:
        temp_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="verify the existing file only"
    )
    args = parser.parse_args()

    dest = Path(PIZZA_ONTOLOGY_PATH)
    if dest.exists() and verify(dest):
        print("already present and verified; nothing to do.")
        return 0
    if args.check:
        return 1

    try:
        return 0 if download(dest) else 1
    except Exception as exc:  # network errors are expected when offline
        print(f"download failed: {exc}")
        print("Place a byte-identical verified copy of pizza.owl in ontology/")
        print("without editing it, then run this script with --check.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
