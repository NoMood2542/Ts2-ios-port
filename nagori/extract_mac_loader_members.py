#!/usr/bin/env python3
"""Range-extract the reusable Nagori filesystem/audio bridge from the Mac reference ZIP."""
from __future__ import annotations
import binascii
import hashlib
import http.cookiejar
import json
from pathlib import Path
import re
import struct
import urllib.parse
import urllib.request
import zlib

DRIVE_URL = "https://drive.usercontent.google.com/download?id=11kpAIDvpbDNlTJxgAXK1xEMeBReBYDyB&export=download&authuser=0"
TARGETS = ("index.html", "port.json", "shrek2-glue.js", "nopfs-page.js", "ufront-audio.js")
UA = "Mozilla/5.0 NagoriMacLoaderRangeExtractor/1.0"

class DriveZipRanges:
    def __init__(self, url: str):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.headers = {"User-Agent": UA}
        req = urllib.request.Request(url, headers={**self.headers, "Range": "bytes=0-1"})
        with self.opener.open(req, timeout=45) as response:
            body = response.read(1024 * 1024)
            final = response.geturl()
            if response.status == 206 and response.headers.get("Content-Range", "").startswith("bytes 0-1/"):
                self.url = final
            else:
                html = body.decode("utf-8", "ignore")
                match = re.search(r"[?&]confirm=([0-9A-Za-z_-]+)", html) or re.search(
                    r'name="confirm"\s+value="([^"]+)"', html
                )
                if not match:
                    raise RuntimeError("Google Drive confirmation token not found")
                parts = urllib.parse.urlsplit(final)
                query = urllib.parse.parse_qs(parts.query)
                query["confirm"] = [match.group(1)]
                self.url = urllib.parse.urlunsplit(
                    (parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query, doseq=True), parts.fragment)
                )
        first = self._request(0, 1)
        self.size = first[1]
        self.requests = 1
        self.bytes_read = len(first[0])

    def _request(self, start: int, end: int):
        req = urllib.request.Request(
            self.url, headers={**self.headers, "Range": f"bytes={start}-{end}"}
        )
        with self.opener.open(req, timeout=90) as response:
            content_range = response.headers.get("Content-Range", "")
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
            if response.status != 206 or not match:
                raise RuntimeError(f"Drive did not honor byte range: HTTP {response.status}, {content_range!r}")
            got_start, got_end, total = map(int, match.groups())
            if (got_start, got_end) != (start, end):
                raise RuntimeError(f"Wrong Content-Range: {content_range}")
            data = response.read(end - start + 1)
        if len(data) != end - start + 1:
            raise RuntimeError(f"Short range {start}-{end}: got {len(data)} bytes")
        return data, total

    def read(self, start: int, end: int) -> bytes:
        if start < 0 or end < start or end >= self.size:
            raise ValueError(f"Invalid range {start}-{end} for {self.size}-byte object")
        data, total = self._request(start, end)
        if total != self.size:
            raise RuntimeError("Drive object size changed during extraction")
        self.requests += 1
        self.bytes_read += len(data)
        return data

def central_directory(reader: DriveZipRanges):
    tail_size = min(reader.size, 65557)
    tail_start = reader.size - tail_size
    tail = reader.read(tail_start, reader.size - 1)
    eocd_pos = tail.rfind(b"PK\x05\x06")
    if eocd_pos < 0:
        raise RuntimeError("ZIP EOCD not found")
    eocd = struct.unpack_from("<4s4H2IH", tail, eocd_pos)
    _, disk, cd_disk, n_disk, n_total, cd_size, cd_offset, comment_len = eocd
    absolute = tail_start + eocd_pos
    if eocd_pos + 22 + comment_len != len(tail):
        raise RuntimeError("ZIP EOCD comment does not end at EOF")
    if n_total == 0xFFFF or cd_size == 0xFFFFFFFF or cd_offset == 0xFFFFFFFF:
        locator = reader.read(absolute - 20, absolute - 1)
        sig, zip_disk, zip_offset, disks = struct.unpack("<4sIQI", locator)
        if sig != b"PK\x06\x07" or zip_disk or disks != 1:
            raise RuntimeError("Invalid ZIP64 locator")
        record = reader.read(zip_offset, zip_offset + 55)
        fields = struct.unpack("<4sQHHIIQQQQ", record)
        sig, record_size, _, _, disk, cd_disk, n_disk, n_total, cd_size, cd_offset = fields
        if sig != b"PK\x06\x06" or record_size < 44 or disk or cd_disk:
            raise RuntimeError("Invalid ZIP64 EOCD")
    elif disk or cd_disk:
        raise RuntimeError("Multi-disk ZIP unsupported")
    central = reader.read(cd_offset, cd_offset + cd_size - 1)
    entries = {}
    pos = 0
    count = 0
    while pos + 46 <= len(central):
        f = struct.unpack_from("<4sHHHHHHIIIHHHHHII", central, pos)
        if f[0] != b"PK\x01\x02":
            break
        flags, method, crc, comp, uncomp = f[3], f[4], f[7], f[8], f[9]
        name_len, extra_len, comment_len, disk_start, local_offset = f[10], f[11], f[12], f[13], f[16]
        name_start = pos + 46
        name_raw = central[name_start:name_start + name_len]
        extra_start = name_start + name_len
        extra = central[extra_start:extra_start + extra_len]
        name = name_raw.decode("utf-8" if flags & 0x800 else "cp437")
        cursor = 0
        while cursor + 4 <= len(extra):
            tag, length = struct.unpack_from("<HH", extra, cursor)
            payload = extra[cursor + 4:cursor + 4 + length]
            if tag == 1:
                p = 0
                if uncomp == 0xFFFFFFFF:
                    uncomp = struct.unpack_from("<Q", payload, p)[0]; p += 8
                if comp == 0xFFFFFFFF:
                    comp = struct.unpack_from("<Q", payload, p)[0]; p += 8
                if local_offset == 0xFFFFFFFF:
                    local_offset = struct.unpack_from("<Q", payload, p)[0]; p += 8
                if disk_start == 0xFFFF:
                    disk_start = struct.unpack_from("<I", payload, p)[0]; p += 4
                break
            cursor += 4 + length
        if disk_start != 0:
            raise RuntimeError("Multi-disk member unsupported")
        if name in TARGETS:
            entries[name] = {"flags": flags, "method": method, "crc": crc,
                             "compressed": comp, "size": uncomp, "offset": local_offset}
        pos = extra_start + extra_len + comment_len
        count += 1
    if count != n_total:
        raise RuntimeError(f"ZIP entry count mismatch: {count} != {n_total}")
    missing = set(TARGETS) - set(entries)
    if missing:
        raise RuntimeError("Missing loader members: " + ", ".join(sorted(missing)))
    return entries, count, cd_size

def extract(reader, name, meta, out_dir):
    if meta["flags"] & 1:
        raise RuntimeError(f"Encrypted member: {name}")
    if meta["method"] not in (0, 8):
        raise RuntimeError(f"Unsupported compression method {meta['method']} for {name}")
    local = reader.read(meta["offset"], meta["offset"] + 29)
    fields = struct.unpack("<4s5H3I2H", local)
    if fields[0] != b"PK\x03\x04":
        raise RuntimeError(f"Bad local header: {name}")
    name_len, extra_len = fields[-2], fields[-1]
    start = meta["offset"] + 30 + name_len + extra_len
    compressed = reader.read(start, start + meta["compressed"] - 1)
    data = compressed if meta["method"] == 0 else zlib.decompress(compressed, -15)
    if len(data) != meta["size"] or (binascii.crc32(data) & 0xFFFFFFFF) != meta["crc"]:
        raise RuntimeError(f"Size/CRC mismatch: {name}")
    target = out_dir / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return {"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("build/mac-loader"))
    args = parser.parse_args()
    reader = DriveZipRanges(DRIVE_URL)
    entries, count, cd_size = central_directory(reader)
    files = [extract(reader, name, entries[name], args.output) for name in TARGETS]
    print(json.dumps({
        "status": "PASS", "archive_bytes": reader.size, "zip_entries": count,
        "central_directory_bytes": cd_size, "range_requests": reader.requests,
        "transferred_bytes": reader.bytes_read, "files": files,
        "note": "Only the three loader bridge JS files were transferred; no Mac game engine or game data."
    }, indent=2))
    if reader.bytes_read >= reader.size:
        raise SystemExit("FAIL: unexpectedly transferred the full Mac ZIP")

if __name__ == "__main__":
    main()
