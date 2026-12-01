#!/usr/bin/env python3
"""Stage hash-pinned game images from a private ZIP for the upstream lifter.

The ZIP is fetched only when both TS2_LIFT_INPUTS_URL and
TS2_LIFT_INPUTS_ARCHIVE_SHA256 are configured as Codemagic secrets.
Exit status 2 means inputs are not configured; status 1 means invalid input.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

UPSTREAM = Path("upstream")
FILES = {
    "original/Sims2EP9.exe": "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88",
    "original/ijl15.dll": "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    url = os.environ.get("TS2_LIFT_INPUTS_URL")
    expected_archive_hash = os.environ.get("TS2_LIFT_INPUTS_ARCHIVE_SHA256", "").lower()
    if not url and not expected_archive_hash:
        print("SKIP: private lift inputs are not configured")
        return 2
    if not url or len(expected_archive_hash) != 64 or any(c not in "0123456789abcdef" for c in expected_archive_hash):
        raise SystemExit("Both TS2_LIFT_INPUTS_URL and a 64-character TS2_LIFT_INPUTS_ARCHIVE_SHA256 are required")
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise SystemExit("Lift input archive URL must use HTTPS")

    with tempfile.TemporaryDirectory(prefix="ts2-lift-inputs-") as temp_name:
        temp = Path(temp_name)
        archive = temp / "inputs.zip"
        digest = hashlib.sha256()
        request = Request(url, headers={"User-Agent": "Ts2-ios-port-CI/1"})
        with urlopen(request, timeout=120) as response, archive.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != expected_archive_hash:
            raise SystemExit("Private lift-input archive SHA-256 mismatch")

        staged = temp / "original"
        staged.mkdir()
        try:
            with ZipFile(archive) as zipped:
                names = set(zipped.namelist())
                missing = sorted(set(FILES) - names)
                if missing:
                    raise SystemExit("Lift-input archive is missing: " + ", ".join(missing))
                for member, expected_hash in FILES.items():
                    target = staged / Path(member).name
                    with zipped.open(member) as source, target.open("wb") as output:
                        shutil.copyfileobj(source, output, 1024 * 1024)
                    if sha256_file(target) != expected_hash:
                        raise SystemExit(f"Pinned game image hash mismatch: {Path(member).name}")
        except BadZipFile as error:
            raise SystemExit("Private lift-input archive is not a valid ZIP") from error

        destination = UPSTREAM / "original"
        destination.mkdir(parents=True, exist_ok=True)
        for member in FILES:
            shutil.copy2(staged / Path(member).name, destination / Path(member).name)
        example = UPSTREAM / "port.example.json"
        port = UPSTREAM / "port.json"
        if not port.exists():
            port.write_bytes(example.read_bytes())

    print("PASS: private lift inputs staged and match the pinned module hashes")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"Lift input preparation failed: {type(error).__name__}", file=sys.stderr)
        raise SystemExit(1)
