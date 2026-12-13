#!/usr/bin/env python3
"""Extract only pinned files from a remote ZIP64 archive using HTTP byte ranges."""
from __future__ import annotations
import argparse
import binascii
import hashlib
import json
import os
from pathlib import Path
import struct
import urllib.request
import zlib

EXPECTED = {
    "EP9/TSBin/Sims2EP9.exe": (
        "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88",
        "original/Sims2EP9.exe",
    ),
    "EP9/TSBin/ijl15.dll": (
        "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1",
        "original/ijl15.dll",
    ),
}
URL = "https://dl.apkvision.net/the-sims-2/The-Sims-2-apkvision.zip"
UA = "NagoriRemoteZipExtractor/1.0"

class RangeReader:
    def __init__(self, url: str):
        self.source_url = url
        self.url = url
        self.requests = 0
        self.bytes_read = 0
        req = urllib.request.Request(
            url,
            headers={"User-Agent": UA, "Accept-Encoding": "identity"},
            method="HEAD",
        )
        with urllib.request.urlopen(req, timeout=45) as response:
            self.size = int(response.headers["Content-Length"])
            self.etag = response.headers.get("ETag")
            self.last_modified = response.headers.get("Last-Modified")
            self.accept_ranges = response.headers.get("Accept-Ranges", "")
            # Send Range requests to the resolved object URL, not through a
            # redirecting download page/CDN entry point. Some redirect handlers
            # strip or fail to forward Range headers.
            self.url = response.geturl()
        if self.size <= 0 or self.accept_ranges.lower() != "bytes":
            raise RuntimeError(
                "Resolved origin does not advertise byte ranges "
                f"(size={self.size}, accept_ranges={self.accept_ranges!r}, "
                f"url={self.url!r})"
            )

    def _refresh_url(self) -> None:
        """Refresh a possibly expiring CDN redirect without changing the file."""
        req = urllib.request.Request(
            self.source_url,
            headers={"User-Agent": UA, "Accept-Encoding": "identity"},
            method="HEAD",
        )
        with urllib.request.urlopen(req, timeout=45) as response:
            refreshed_size = int(response.headers["Content-Length"])
            refreshed_etag = response.headers.get("ETag")
            if refreshed_size != self.size:
                raise RuntimeError(
                    f"Remote archive size changed: {self.size} -> {refreshed_size}"
                )
            if self.etag and refreshed_etag and self.etag != refreshed_etag:
                raise RuntimeError("Remote archive ETag changed during extraction")
            self.url = response.geturl()

    def read(self, start: int, end: int) -> bytes:
        if start < 0 or end < start or end >= self.size:
            raise ValueError(f"Invalid range {start}-{end} for {self.size}-byte object")
        expected = f"bytes {start}-{end}/{self.size}"
        last_error = None
        length = end - start + 1

        # Avoid mutating the CDN URL with cache-busting query parameters: some
        # download hosts use signed redirect URLs where extra query parameters
        # invalidate the signature. Instead, retry with cache directives and
        # a validator while keeping the exact resolved object URL.
        for attempt in range(4):
            headers = {
                "Range": f"bytes={start}-{end}",
                "User-Agent": UA,
                "Accept": "*/*",
                "Accept-Encoding": "identity",
                "Connection": "close",
            }
            if attempt == 1:
                headers["Cache-Control"] = "no-cache, no-store, max-age=0"
                headers["Pragma"] = "no-cache"
            elif attempt == 2:
                if self.etag and not self.etag.startswith("W/"):
                    headers["If-Range"] = self.etag
                elif self.last_modified:
                    headers["If-Range"] = self.last_modified
                headers["Cache-Control"] = "no-cache"
            elif attempt == 3:
                self._refresh_url()
                headers["Cache-Control"] = "no-cache"
                if self.etag and not self.etag.startswith("W/"):
                    headers["If-Range"] = self.etag
                elif self.last_modified:
                    headers["If-Range"] = self.last_modified

            req = urllib.request.Request(self.url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=90) as response:
                    got = response.headers.get("Content-Range", "")
                    if response.status == 206 and got == expected:
                        data = response.read(length)
                        if len(data) != length:
                            raise RuntimeError(
                                f"Short range: got {len(data)}, expected {length}"
                            )
                        self.requests += 1
                        self.bytes_read += len(data)
                        return data
                    last_error = (
                        f"HTTP {response.status}, Content-Range={got!r}, "
                        f"Content-Length={response.headers.get('Content-Length')!r}, "
                        f"final_url={response.geturl()!r}, expected={expected!r}"
                    )
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"

        raise RuntimeError(f"Range not honored after retries: {last_error}")

def zip_directory(reader: RangeReader):
    tail_size = min(reader.size, 65557)
    tail_start = reader.size - tail_size
    # Keep each tail request below 32 KiB: some CDN edges ignore ranges just
    # above 64 KiB even when HEAD advertises byte-range support.
    tail_parts = []
    cursor = tail_start
    while cursor < reader.size:
        stop = min(cursor + 32768, reader.size) - 1
        tail_parts.append(reader.read(cursor, stop))
        cursor = stop + 1
    tail = b"".join(tail_parts)
    eocd_pos = tail.rfind(b"PK\x05\x06")
    if eocd_pos < 0 or eocd_pos + 22 > len(tail):
        raise RuntimeError("ZIP EOCD not found in archive tail")
    eocd = struct.unpack_from("<4s4H2IH", tail, eocd_pos)
    _, disk, cd_disk, entries_disk, entries_total, cd_size, cd_offset, comment_len = eocd
    if eocd_pos + 22 + comment_len != len(tail):
        raise RuntimeError("ZIP EOCD comment does not terminate at EOF")
    eocd_abs = tail_start + eocd_pos

    if (entries_disk == 0xFFFF or entries_total == 0xFFFF or
            cd_size == 0xFFFFFFFF or cd_offset == 0xFFFFFFFF):
        locator = reader.read(eocd_abs - 20, eocd_abs - 1)
        sig, zip64_disk, zip64_offset, disk_count = struct.unpack("<4sIQI", locator)
        if sig != b"PK\x06\x07" or zip64_disk != 0 or disk_count != 1:
            raise RuntimeError("Invalid ZIP64 locator")
        record = reader.read(zip64_offset, zip64_offset + 55)
        values = struct.unpack("<4sQHHIIQQQQ", record)
        sig, record_size, _, _, disk, cd_disk, entries_disk, entries_total, cd_size, cd_offset = values
        if sig != b"PK\x06\x06" or record_size < 44 or disk != 0 or cd_disk != 0:
            raise RuntimeError("Invalid ZIP64 EOCD")
    elif disk != 0 or cd_disk != 0:
        raise RuntimeError("Multi-disk ZIP archives are unsupported")

    if cd_offset + cd_size > reader.size:
        raise RuntimeError("Central directory extends beyond archive")
    central = reader.read(cd_offset, cd_offset + cd_size - 1)
    entries = {}
    pos = 0
    count = 0
    while pos + 46 <= len(central):
        fields = struct.unpack_from("<4sHHHHHHIIIHHHHHII", central, pos)
        (sig, _, _, flags, method, _, _, crc, comp_size, uncomp_size,
         name_len, extra_len, comment_len, disk_start, _, _, local_offset) = fields
        if sig != b"PK\x01\x02":
            break
        name_start = pos + 46
        name_bytes = central[name_start:name_start + name_len]
        extra_start = name_start + name_len
        extra = central[extra_start:extra_start + extra_len]
        name = name_bytes.decode("utf-8" if flags & 0x800 else "cp437")
        cursor = 0
        zip64_values = []
        while cursor + 4 <= len(extra):
            tag, length = struct.unpack_from("<HH", extra, cursor)
            payload = extra[cursor + 4:cursor + 4 + length]
            if tag == 0x0001:
                p = 0
                if uncomp_size == 0xFFFFFFFF:
                    zip64_values.append(("uncomp", struct.unpack_from("<Q", payload, p)[0])); p += 8
                if comp_size == 0xFFFFFFFF:
                    zip64_values.append(("comp", struct.unpack_from("<Q", payload, p)[0])); p += 8
                if local_offset == 0xFFFFFFFF:
                    zip64_values.append(("offset", struct.unpack_from("<Q", payload, p)[0])); p += 8
                if disk_start == 0xFFFF:
                    zip64_values.append(("disk", struct.unpack_from("<I", payload, p)[0])); p += 4
                break
            cursor += 4 + length
        for key, value in zip64_values:
            if key == "uncomp": uncomp_size = value
            elif key == "comp": comp_size = value
            elif key == "offset": local_offset = value
            elif key == "disk": disk_start = value
        if disk_start != 0:
            raise RuntimeError("Multi-disk member is unsupported")
        if name in EXPECTED:
            entries[name] = {
                "flags": flags, "method": method, "crc": crc,
                "compressed_size": comp_size, "size": uncomp_size,
                "local_offset": local_offset,
            }
        pos = extra_start + extra_len + comment_len
        count += 1
    if count != entries_total:
        raise RuntimeError(f"Central directory entry count mismatch: parsed {count}, expected {entries_total}")
    missing = set(EXPECTED) - set(entries)
    if missing:
        raise RuntimeError("Required ZIP members missing: " + ", ".join(sorted(missing)))
    return entries, entries_total, cd_size

def extract_member(reader: RangeReader, name: str, meta: dict, destination: Path):
    if meta["flags"] & 1:
        raise RuntimeError(f"Encrypted ZIP member is unsupported: {name}")
    if meta["method"] not in (0, 8):
        raise RuntimeError(f"Unsupported compression method {meta['method']} for {name}")
    local = reader.read(meta["local_offset"], meta["local_offset"] + 29)
    fields = struct.unpack("<4s5H3I2H", local)
    if fields[0] != b"PK\x03\x04":
        raise RuntimeError(f"Invalid local ZIP header for {name}")
    local_name_len, local_extra_len = fields[-2], fields[-1]
    data_start = meta["local_offset"] + 30 + local_name_len + local_extra_len
    compressed = reader.read(data_start, data_start + meta["compressed_size"] - 1)
    raw = compressed if meta["method"] == 0 else zlib.decompress(compressed, -15)
    if len(raw) != meta["size"]:
        raise RuntimeError(f"Uncompressed size mismatch for {name}")
    if (binascii.crc32(raw) & 0xFFFFFFFF) != meta["crc"]:
        raise RuntimeError(f"CRC mismatch for {name}")
    actual = hashlib.sha256(raw).hexdigest()
    expected, relative = EXPECTED[name]
    if actual != expected:
        raise RuntimeError(f"SHA256 mismatch for {name}: {actual}")
    target = destination / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return {"path": name, "bytes": len(raw), "sha256": actual, "output": relative}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("upstream"))
    parser.add_argument("--url", default=URL)
    args = parser.parse_args()
    reader = RangeReader(args.url)
    entries, entry_count, cd_bytes = zip_directory(reader)
    extracted = [extract_member(reader, name, entries[name], args.output) for name in EXPECTED]
    report = {
        "status": "PASS",
        "archive_bytes": reader.size,
        "archive_etag": reader.etag,
        "zip_entries": entry_count,
        "central_directory_bytes": cd_bytes,
        "range_requests": reader.requests,
        "transferred_bytes": reader.bytes_read,
        "members": extracted,
    }
    print(json.dumps(report, indent=2))
    if reader.bytes_read >= reader.size:
        raise SystemExit("FAIL: range extraction transferred the entire archive")

if __name__ == "__main__":
    main()
