#!/usr/bin/env python3
"""Extract metadata-only diagnostics for one lifted guest function.

The archive contains paths, addresses, function names and hashes only. It never
copies game-derived C bodies, original PE inputs, object files, or executables.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

PINNED_UPSTREAM = "7721ffd150492ee2b8126e9c7ff0e85763afaf42"
TARGET = "sub_A0933FEA"
ADDRESS_RE = re.compile(r"(?i)(?:\\bsub_A0933FEA\\b|\\b0x0*A0933FEA\\b|\\bA0933FEA\\b)")
CONTROL_NAMES = {"if", "for", "while", "switch", "catch", "sizeof", "_Generic"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def mask_comments_and_literals(source: str) -> str:
    """Blank comments and quoted literals while preserving offsets/newlines."""
    chars = list(source)
    i = 0
    n = len(source)
    state = "code"
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if state == "code":
            if ch == "/" and nxt == "*":
                chars[i] = chars[i + 1] = " "
                i += 2
                state = "block_comment"
                continue
            if ch == "/" and nxt == "/":
                chars[i] = chars[i + 1] = " "
                i += 2
                state = "line_comment"
                continue
            if ch == '"':
                chars[i] = " "
                state = "string"
            elif ch == "'":
                chars[i] = " "
                state = "char"
        elif state == "block_comment":
            if ch == "*" and nxt == "/":
                chars[i] = chars[i + 1] = " "
                i += 2
                state = "code"
                continue
            if ch != "\\n":
                chars[i] = " "
        elif state == "line_comment":
            if ch == "\\n":
                state = "code"
            else:
                chars[i] = " "
        elif state in ("string", "char"):
            if ch == "\\\\":
                chars[i] = " "
                if i + 1 < n and source[i + 1] != "\\n":
                    chars[i + 1] = " "
                    i += 2
                    continue
            elif (state == "string" and ch == '"') or (state == "char" and ch == "'"):
                chars[i] = " "
                state = "code"
            elif ch != "\\n":
                chars[i] = " "
        i += 1
    return "".join(chars)


def function_spans(source: str) -> list[dict[str, int | str]]:
    """Best-effort top-level C function spans, suitable for generated C."""
    masked = mask_comments_and_literals(source)
    spans: list[dict[str, int | str]] = []
    last_boundary = 0
    i = 0
    while i < len(masked):
        ch = masked[i]
        if ch == "{":
            prefix = masked[last_boundary:i].strip()
            prefix = re.sub(r"(?m)^\\s*#.*?$", "", prefix).strip()
            match = re.search(r"([A-Za-z_]\\w*)\\s*\\([^;{}]*\\)\\s*$", prefix, re.S)
            if match and match.group(1) not in CONTROL_NAMES:
                name = match.group(1)
                open_pos = i
                nested = 1
                j = i + 1
                while j < len(masked) and nested:
                    if masked[j] == "{":
                        nested += 1
                    elif masked[j] == "}":
                        nested -= 1
                    j += 1
                if nested == 0:
                    spans.append({"name": name, "start": last_boundary, "open": open_pos, "end": j})
                    i = j
                    last_boundary = j
                    continue
            nested = 1
            i += 1
            while i < len(masked) and nested:
                if masked[i] == "{":
                    nested += 1
                elif masked[i] == "}":
                    nested -= 1
                i += 1
            if nested == 0:
                last_boundary = i
            continue
        elif ch == ";":
            last_boundary = i + 1
        i += 1
    return spans


def line_number(source: str, offset: int) -> int:
    return source.count("\\n", 0, offset) + 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream", type=Path, default=Path("upstream"))
    parser.add_argument("--output", type=Path, default=Path("build/ios-guest-function-diagnostic.zip"))
    args = parser.parse_args()

    root = args.upstream.resolve()
    manifest_path = root / "build/ios-generated/manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"generated source manifest is missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format") != "sims2-ios-generated-source-bundle-v1":
        raise SystemExit("unsupported generated source manifest format")
    if manifest.get("upstream_commit") != PINNED_UPSTREAM:
        raise SystemExit("generated source manifest does not match the pinned upstream commit")
    if manifest.get("contains_original_game_binaries") is not False:
        raise SystemExit("refusing diagnostic extraction from a bundle that may contain game binaries")

    records = manifest.get("sources", [])
    if not records:
        raise SystemExit("generated source manifest contains no source records")

    file_reports: list[dict[str, object]] = []
    fragments: dict[str, str] = {}
    definitions: list[dict[str, object]] = []
    callers: list[dict[str, object]] = []
    direct_call_sites: dict[str, dict[str, object]] = {}
    referencing_functions: list[dict[str, object]] = []
    unmatched_refs: list[dict[str, object]] = []
    seen_paths: set[str] = set()

    for record in records:
        for kind in ("source", "compiled_source"):
            relative = record.get(kind)
            if not isinstance(relative, str) or relative in seen_paths:
                continue
            seen_paths.add(relative)
            path = (root / relative).resolve()
            try:
                path.relative_to(root)
            except ValueError:
                raise SystemExit(f"manifest source path escapes upstream: {relative}")
            if not path.is_file() or path.suffix.lower() not in {".c", ".h", ".inc"}:
                continue
            source = path.read_text(encoding="utf-8", errors="replace")
            masked = mask_comments_and_literals(source)
            matches = list(ADDRESS_RE.finditer(masked))
            if not matches:
                continue
            spans = function_spans(source)
            file_row: dict[str, object] = {
                "path": relative,
                "role": kind,
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
                "occurrences": [],
            }
            for match in matches:
                line = line_number(source, match.start())
                containing = next(
                    (span for span in spans if int(span["start"]) <= match.start() < int(span["end"])),
                    None,
                )
                line_start = masked.rfind("\\n", 0, match.start()) + 1
                line_end = masked.find("\\n", match.start())
                if line_end < 0:
                    line_end = len(masked)
                masked_line = masked[line_start:line_end]
                original_lines = source.splitlines()
                original_line = original_lines[line - 1] if line <= len(original_lines) else ""
                is_direct_call = bool(re.search(
                    r"\\bRECOMP_CALL\\s*\\(\\s*sub_A0933FEA\\s*\\)",
                    masked_line,
                ))
                guest_call = re.search(r"/\\*\\s*0x([0-9A-Fa-f]+):", original_line) if is_direct_call else None
                guest_call_va = guest_call.group(1).upper() if guest_call else None
                occurrence = {
                    "line": line,
                    "token": match.group(0),
                    "enclosing_function": containing["name"] if containing else None,
                    "direct_call": is_direct_call,
                    "guest_call_va": guest_call_va,
                }
                file_row["occurrences"].append(occurrence)
                if containing:
                    name = str(containing["name"])
                    frag_key = f"{relative}|{name}|{containing['start']}"
                    if frag_key not in fragments:
                        fragment = source[int(containing["start"]):int(containing["end"])].strip() + "\\n"
                        fragments[frag_key] = fragment
                    item = {
                        "path": relative,
                        "role": kind,
                        "line": line,
                        "function": name,
                        "fragment_key": frag_key,
                    }
                    if name == TARGET:
                        if not any(x["path"] == relative and x["role"] == kind and x["function"] == name for x in definitions):
                            definitions.append(item)
                    else:
                        destination = callers if is_direct_call else referencing_functions
                        if is_direct_call and guest_call_va and kind == "source":
                            row = direct_call_sites.setdefault(guest_call_va, {
                                "guest_call_va": "0x" + guest_call_va,
                                "source": relative,
                                "caller_functions": [],
                            })
                            if name not in row["caller_functions"]:
                                row["caller_functions"].append(name)
                        if not any(x["path"] == relative and x["role"] == kind and x["function"] == name for x in destination):
                            if is_direct_call:
                                item["guest_call_va"] = "0x" + guest_call_va if guest_call_va else None
                            destination.append(item)
                else:
                    unmatched_refs.append({
                        "path": relative,
                        "role": kind,
                        "line": line,
                        "token": match.group(0),
                    })
            file_reports.append(file_row)

    function_body_hashes = []
    for key, body in sorted(fragments.items()):
        relative, name, _offset = key.split("|", 2)
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        function_body_hashes.append({
            "source": relative,
            "function": name,
            "sha256": digest,
        })

    has_refs = bool(callers or referencing_functions or unmatched_refs)
    direct_call_instruction_count = sum(
        1
        for file_row in file_reports if file_row["role"] == "source"
        for occurrence in file_row["occurrences"] if occurrence.get("direct_call")
    )
    report = {
        "format": "sims2-ios-guest-function-diagnostic-v1",
        "upstream_commit": PINNED_UPSTREAM,
        "target": TARGET,
        "guest_address": "0xA0933FEA",
        "status": (
            "TARGET_DEFINITION_AND_REFERENCES_FOUND" if definitions and has_refs
            else "TARGET_DEFINITION_FOUND" if definitions
            else "REFERENCES_FOUND_NO_DEFINITION" if file_reports
            else "TARGET_SYMBOL_NOT_FOUND"
        ),
        "target_definition_count": len(definitions),
        "direct_caller_function_count": len({x["function"] for x in callers if x["role"] == "source"}),
        "direct_call_instruction_count": direct_call_instruction_count,
        "unique_guest_call_address_count": len(direct_call_sites),
        "direct_call_sites": list(direct_call_sites.values()),
        "matched_files": file_reports,
        "definitions": definitions,
        "direct_callers": callers,
        "other_referencing_functions": referencing_functions,
        "references_outside_recognized_functions": unmatched_refs,
        "function_body_hashes": function_body_hashes,
        "limitations": [
            "Function-boundary discovery is a lightweight parser for generated C, not a full C AST.",
            "Occurrences inside preprocessor-disabled branches may be reported.",
            "A symbol reference is not proof that the referenced function executed at runtime.",
            "This archive is diagnostic source material only; it does not establish the runtime stall root cause.",
        ],
        "contains_original_game_binaries": False,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr("report.json", json.dumps(report, indent=2) + "\\n")

    print(f"GUEST_DIAGNOSTIC_STATUS={report['status']}")
    print(f"GUEST_TARGET_DEFINITIONS={len(definitions)}")
    print(f"GUEST_DIRECT_CALLER_FUNCTIONS={report['direct_caller_function_count']}")
    print(f"GUEST_DIRECT_CALL_INSTRUCTIONS={report['direct_call_instruction_count']}")
    print(f"GUEST_UNIQUE_CALL_ADDRESSES={report['unique_guest_call_address_count']}")
    print(f"GUEST_MATCHED_FILES={len(file_reports)}")
    print(f"GUEST_DIAGNOSTIC_BYTES={args.output.stat().st_size}")
    print(f"GUEST_DIAGNOSTIC_SHA256={sha256(args.output)}")
    print(f"GUEST_DIAGNOSTIC_PATH={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
