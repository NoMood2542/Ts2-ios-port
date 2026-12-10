#!/usr/bin/env python3
"""Build a local Nagori package for the user's Sims 2 Legacy Collection.

This tool packages only after a matching Legacy PE-derived WebAssembly engine
and a verified Nagori host contract have been supplied in engine-manifest.json.
It never uploads game data or binaries and never modifies the input game folder.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

SCHEMA = "sims2-nagori-engine-manifest-v1"
EXPECTED_EXE_SHA256 = "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88"
EXPECTED_IJL15_SHA256 = "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1"
PACKS_REQUIRED = (
    "Base", "EP1", "EP2", "EP3", "EP4", "EP5", "EP6", "EP7", "EP8", "EP9",
    "SP1", "SP2", "SP4", "SP5", "SP6", "SP7",
)
PACKS_OPTIONAL = ("SP3",)
ENGINE_MANIFEST_NAME = "engine-manifest.json"


class BuildError(RuntimeError):
    """A validation or packaging error that should stop the build."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_relative_path(value: Any, *, label: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise BuildError(f"{label}: expected a non-empty POSIX relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise BuildError(f"{label}: unsafe relative path: {value!r}")
    if path.parts and ":" in path.parts[0]:
        raise BuildError(f"{label}: drive-qualified paths are not allowed: {value!r}")
    return path


def resolve_input_file(root: Path, relative: PurePosixPath, *, label: str) -> Path:
    candidate = root
    for part in relative.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise BuildError(f"{label}: symlinks are not allowed: {relative.as_posix()}")
    resolved = candidate.resolve(strict=False)
    if not resolved.is_relative_to(root.resolve()):
        raise BuildError(f"{label}: path escapes its input root: {relative.as_posix()}")
    if not candidate.is_file():
        raise BuildError(f"{label}: file not found: {candidate}")
    return candidate


def load_json(path: Path, *, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BuildError(f"{label}: not found: {path}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BuildError(f"{label}: invalid UTF-8 JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise BuildError(f"{label}: top-level JSON value must be an object")
    return value


def validate_game_root(game_root: Path) -> dict[str, Any]:
    root = game_root.resolve()
    if not root.is_dir():
        raise BuildError(f"Legacy game root is not a directory: {root}")

    missing_packs: list[str] = []
    pack_summaries: list[dict[str, Any]] = []
    for pack in PACKS_REQUIRED:
        pack_dir = root / pack
        if pack_dir.is_symlink():
            raise BuildError(f"Symlinked pack directory is not allowed: {pack_dir}")
        tsdata = pack_dir / "TSData"
        if tsdata.is_symlink():
            raise BuildError(f"Symlinked TSData directory is not allowed: {tsdata}")
        marker = tsdata / "Control" / "control0.dat"
        if not pack_dir.is_dir() or not tsdata.is_dir() or not marker.is_file():
            missing_packs.append(pack)
            continue
        pack_summaries.append({"pack": pack, "control0_bytes": marker.stat().st_size})

    if missing_packs:
        raise BuildError(
            "Legacy folder is incomplete; missing TSData/Control/control0.dat for: "
            + ", ".join(missing_packs)
        )

    exe_rel = PurePosixPath("EP9/TSBin/Sims2EP9.exe")
    dll_rel = PurePosixPath("EP9/TSBin/ijl15.dll")
    exe = resolve_input_file(root, exe_rel, label="Legacy executable")
    dll = resolve_input_file(root, dll_rel, label="Legacy ijl15 library")
    exe_hash = sha256_file(exe)
    dll_hash = sha256_file(dll)
    if exe_hash != EXPECTED_EXE_SHA256:
        raise BuildError(
            "Sims2EP9.exe SHA-256 mismatch. This builder is pinned to the audited Legacy build; "
            f"expected {EXPECTED_EXE_SHA256}, found {exe_hash}."
        )
    if dll_hash != EXPECTED_IJL15_SHA256:
        raise BuildError(
            "ijl15.dll SHA-256 mismatch. This builder is pinned to the audited Intel JPEG library; "
            f"expected {EXPECTED_IJL15_SHA256}, found {dll_hash}."
        )

    present_optional = [pack for pack in PACKS_OPTIONAL if (root / pack / "TSData").is_dir()]
    return {
        "root": str(root),
        "exe": {"path": exe_rel.as_posix(), "size": exe.stat().st_size, "sha256": exe_hash},
        "ijl15": {"path": dll_rel.as_posix(), "size": dll.stat().st_size, "sha256": dll_hash},
        "required_packs": pack_summaries,
        "optional_packs_present": present_optional,
        "optional_packs_missing": [pack for pack in PACKS_OPTIONAL if pack not in present_optional],
    }


def node_validate_wasm(node: str, wasm_path: Path, compressed: bool) -> dict[str, Any]:
    # Node is used only as a standards-compliant WebAssembly validator. The
    # builder does not inspect or alter module instructions.
    script = r'''const fs=require("fs"); const zlib=require("zlib");
const p=process.argv[1], gz=process.argv[2]==="1";
try {
  const raw=fs.readFileSync(p);
  const wasm=gz ? zlib.gunzipSync(raw) : raw;
  const mod=new WebAssembly.Module(wasm);
  const imports=WebAssembly.Module.imports(mod), exports=WebAssembly.Module.exports(mod);
  process.stdout.write(JSON.stringify({valid:true,bytes:wasm.length,imports:imports.length,exports:exports.length}));
} catch(e) { process.stderr.write(String(e && e.stack || e)); process.exit(2); }
'''
    try:
        proc = subprocess.run(
            [node, "-e", script, str(wasm_path), "1" if compressed else "0"],
            capture_output=True, text=True, check=False,
        )
    except OSError as exc:
        raise BuildError(f"Node.js could not be started ({node!r}): {exc}") from exc
    if proc.returncode != 0:
        raise BuildError(f"WebAssembly validation failed via Node.js: {proc.stderr.strip()}")
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise BuildError(f"Node.js returned an invalid validation report: {proc.stdout!r}") from exc
    if result.get("valid") is not True:
        raise BuildError("Node.js did not confirm a valid WebAssembly module")
    return result


def validate_engine(engine_root: Path, game_identity: dict[str, Any], node: str) -> dict[str, Any]:
    root = engine_root.resolve()
    if not root.is_dir():
        raise BuildError(f"Engine root is not a directory: {root}")
    manifest = load_json(root / ENGINE_MANIFEST_NAME, label="Engine manifest")
    if manifest.get("schema") != SCHEMA:
        raise BuildError(
            f"Unsupported engine manifest schema; expected {SCHEMA!r}. "
            "A Mac Golden Reference package is not a Legacy engine."
        )

    game = manifest.get("game")
    if not isinstance(game, dict) or game.get("id") != "sims2-legacy-ep9":
        raise BuildError("Engine manifest must identify game.id='sims2-legacy-ep9'")
    source = game.get("source")
    if not isinstance(source, dict):
        raise BuildError("Engine manifest is missing game.source hashes")
    if source.get("exe_sha256") != game_identity["exe"]["sha256"]:
        raise BuildError("Engine was not built from the exact Sims2EP9.exe found in the selected game folder")
    if source.get("ijl15_sha256") != game_identity["ijl15"]["sha256"]:
        raise BuildError("Engine was not built from the exact ijl15.dll found in the selected game folder")

    target = manifest.get("target")
    if not isinstance(target, dict):
        raise BuildError("Engine manifest is missing target configuration")
    if target.get("format") != "wasm32-emscripten" or target.get("runtime") != "web":
        raise BuildError("Nagori package requires a WebAssembly/Emscripten web runtime build")
    wasm_value = target.get("wasm_path")
    wasm_rel = safe_relative_path(wasm_value, label="target.wasm_path")
    wasm_package_value = target.get("wasm_package_path")
    wasm_package_rel = safe_relative_path(wasm_package_value, label="target.wasm_package_path")
    wasm_file = resolve_input_file(root, wasm_rel, label="WebAssembly module")
    compressed = wasm_file.suffix.lower() == ".gz"
    if compressed and target.get("wasm_compression") != "gzip":
        raise BuildError("A .gz WebAssembly file must declare target.wasm_compression='gzip'")
    if not compressed and target.get("wasm_compression") not in (None, "none"):
        raise BuildError("Uncompressed WebAssembly must use wasm_compression='none' or omit it")
    expected_wasm_hash = target.get("wasm_sha256")
    actual_wasm_hash = sha256_file(wasm_file)
    if not isinstance(expected_wasm_hash, str) or actual_wasm_hash != expected_wasm_hash.lower():
        raise BuildError(
            "WebAssembly SHA-256 does not match engine manifest; "
            f"expected {expected_wasm_hash!r}, found {actual_wasm_hash}"
        )
    wasm_validation = node_validate_wasm(node, wasm_file, compressed)

    host = manifest.get("nagori_host")
    if not isinstance(host, dict) or host.get("provider") != "Nagori":
        raise BuildError("Engine manifest must identify the intended host as Nagori")
    if host.get("status") != "verified":
        raise BuildError(
            "Nagori host compatibility is not verified. Refusing to package a WASM build "
            "whose bridge/render contract is still unknown."
        )
    if not isinstance(host.get("contract_id"), str) or not host["contract_id"].strip():
        raise BuildError("nagori_host.contract_id is required")
    if not isinstance(host.get("contract_version"), str) or not host["contract_version"].strip():
        raise BuildError("nagori_host.contract_version is required")
    evidence = host.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        raise BuildError("Nagori host verification must cite at least one evidence item")
    for index, item in enumerate(evidence):
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip() for k in ("kind", "reference")):
            raise BuildError(f"nagori_host.evidence[{index}] must include non-empty kind and reference")

    port = manifest.get("port")
    if not isinstance(port, dict):
        raise BuildError("Engine manifest is missing the Nagori port.json object")
    if port.get("format") != 1 or port.get("origin") != "pc" or port.get("runtime") != "web":
        raise BuildError("port metadata must use format=1, origin='pc', runtime='web'")
    if port.get("id") != "sims2-legacy":
        raise BuildError("port.id must be 'sims2-legacy'")
    module_value = port.get("module")
    module_rel = safe_relative_path(module_value, label="port.module")
    if module_rel.as_posix() not in ("index.html", "index.htm"):
        raise BuildError("port.module must point to the package's index.html entry point")

    data = port.get("data")
    if not isinstance(data, dict) or data.get("kind") != "pc-folder" or data.get("root") != "Sims2":
        raise BuildError("port.data must describe a pc-folder with root='Sims2'")
    required = data.get("required")
    if not isinstance(required, list) or not required:
        raise BuildError("port.data.required must contain required game-folder markers")
    required_paths = [safe_relative_path(v, label="port.data.required item") for v in required]
    must_require = {
        "EP9/TSBin/Sims2EP9.exe",
        "EP9/TSBin/ijl15.dll",
        "Base/TSData/Control/control0.dat",
        "EP9/TSData/Control/control0.dat",
    }
    if not must_require.issubset({p.as_posix() for p in required_paths}):
        raise BuildError("port.data.required must include both Legacy binaries and Base/EP9 control0.dat markers")

    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise BuildError("Engine manifest files[] is empty")
    sources_seen: set[str] = set()
    package_seen: set[str] = set()
    file_rows = []
    for index, row in enumerate(files):
        if not isinstance(row, dict):
            raise BuildError(f"files[{index}] must be an object")
        source_rel = safe_relative_path(row.get("source"), label=f"files[{index}].source")
        package_rel = safe_relative_path(row.get("package_path"), label=f"files[{index}].package_path")
        source_key, package_key = source_rel.as_posix(), package_rel.as_posix()
        if source_key in sources_seen or package_key in package_seen:
            raise BuildError(f"Duplicate engine file mapping at files[{index}]")
        if package_key in ("port.json", ENGINE_MANIFEST_NAME) or package_key.startswith("Sims2/"):
            raise BuildError(f"Engine file cannot overwrite generated metadata or game data: {package_key}")
        sources_seen.add(source_key)
        package_seen.add(package_key)
        source_file = resolve_input_file(root, source_rel, label=f"Engine file[{index}]")
        actual_hash = sha256_file(source_file)
        if row.get("sha256") != actual_hash:
            raise BuildError(f"Engine file SHA-256 mismatch: {source_key}")
        file_rows.append({
            "source": source_key,
            "package_path": package_key,
            "size": source_file.stat().st_size,
            "sha256": actual_hash,
        })

    if module_rel.as_posix() not in package_seen:
        raise BuildError(f"Engine file manifest does not package {module_rel.as_posix()}")
    wasm_rows = [row for row in file_rows if row["source"] == wasm_rel.as_posix()]
    if not wasm_rows:
        raise BuildError("target.wasm_path must also appear in files[] so it is included in the package")
    if wasm_rows[0]["package_path"] != wasm_package_rel.as_posix():
        raise BuildError("target.wasm_package_path must match the package_path of target.wasm_path in files[]")
    environment = port.get("environment", {})
    if not isinstance(environment, dict):
        raise BuildError("port.environment must be a JSON object")
    if compressed and environment.get("NAGORI_WASM_GZ") not in (1, True, "1"):
        raise BuildError("Compressed WASM requires port.environment.NAGORI_WASM_GZ=1")

    return {
        "root": str(root),
        "manifest": manifest,
        "port": port,
        "files": file_rows,
        "wasm": {
            "path": wasm_rel.as_posix(),
            "package_path": wasm_package_rel.as_posix(),
            "sha256": actual_wasm_hash,
            "compressed": compressed,
            "validation": wasm_validation,
        },
        "host": host,
    }


def iter_game_files(game_root: Path):
    # Preserve the separate Base/EP/SP TSData trees. The only TSBin files
    # included are the two pinned files used to identify/validate this Legacy
    # release; crashpad and Steam client DLLs are not runtime dependencies here.
    for pack in (*PACKS_REQUIRED, *PACKS_OPTIONAL):
        pack_dir = game_root / pack
        if pack_dir.is_symlink():
            raise BuildError(f"Symlinked pack directory is not allowed: {pack_dir}")
        if not pack_dir.is_dir():
            continue
        tsdata = pack_dir / "TSData"
        if tsdata.is_symlink():
            raise BuildError(f"Symlinked TSData directory is not allowed: {tsdata}")
        for path in sorted(tsdata.rglob("*")):
            if path.is_symlink():
                raise BuildError(f"Symlink in game data is not allowed: {path}")
            if path.is_file():
                relative = path.relative_to(game_root).as_posix()
                yield path, f"Sims2/{relative}"
    for rel in ("EP9/TSBin/Sims2EP9.exe", "EP9/TSBin/ijl15.dll"):
        source = game_root / Path(*PurePosixPath(rel).parts)
        yield source, f"Sims2/{rel}"


def zip_write_file(archive: zipfile.ZipFile, source: Path, package_path: str):
    # Reproducible metadata and ZIP_STORED avoid spending hours recompressing
    # already-compressed .package/media assets in a multi-GB Legacy install.
    info = zipfile.ZipInfo(package_path, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (0o100644 & 0xFFFF) << 16
    info.compress_type = zipfile.ZIP_STORED
    with source.open("rb") as src, archive.open(info, "w", force_zip64=True) as dst:
        shutil.copyfileobj(src, dst, length=1024 * 1024)


def build_package(game_root: Path, engine_root: Path, output: Path, *, node: str) -> dict[str, Any]:
    game_root = game_root.resolve()
    engine_root = engine_root.resolve()
    output = output.resolve()
    if output.is_relative_to(game_root) or output.is_relative_to(engine_root):
        raise BuildError("Output ZIP must be outside both input directories")
    if output.exists() and output.is_dir():
        raise BuildError(f"Output path is a directory: {output}")

    game_report = validate_game_root(game_root)
    engine_report = validate_engine(engine_root, game_report, node)
    required_paths = engine_report["port"]["data"]["required"]
    # The archive's data markers must exist in the exact paths that Nagori will check.
    included_game_paths = {destination for _, destination in iter_game_files(game_root)}
    for raw in required_paths:
        relative = safe_relative_path(raw, label="required game marker")
        resolve_input_file(game_root, relative, label="Required Legacy game marker")
        if f"Sims2/{relative.as_posix()}" not in included_game_paths:
            raise BuildError(f"port.data.required path is outside the selected package layout: {relative.as_posix()}")

    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    os.close(fd)
    temp_output = Path(temp_name)
    try:
        with zipfile.ZipFile(temp_output, "w", allowZip64=True) as archive:
            port_bytes = (json.dumps(engine_report["port"], indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
            info = zipfile.ZipInfo("port.json", date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100644 & 0xFFFF) << 16
            info.compress_type = zipfile.ZIP_STORED
            archive.writestr(info, port_bytes)

            for row in sorted(engine_report["files"], key=lambda x: x["package_path"]):
                src = engine_root / Path(*PurePosixPath(row["source"]).parts)
                zip_write_file(archive, src, row["package_path"])

            for src, destination in sorted(iter_game_files(game_root), key=lambda pair: pair[1]):
                zip_write_file(archive, src, destination)

        with zipfile.ZipFile(temp_output, "r") as archive:
            bad = archive.testzip()
            if bad is not None:
                raise BuildError(f"ZIP CRC verification failed at {bad}")
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise BuildError("ZIP contains duplicate paths")
            if "port.json" not in names:
                raise BuildError("Final ZIP is missing port.json")
            for required in required_paths:
                if f"Sims2/{required}" not in names:
                    raise BuildError(f"Final ZIP is missing required game file: Sims2/{required}")
        os.replace(temp_output, output)
    except Exception:
        temp_output.unlink(missing_ok=True)
        raise

    archive_sha = sha256_file(output)
    with zipfile.ZipFile(output, "r") as archive:
        file_count = len(archive.infolist())
        uncompressed_bytes = sum(info.file_size for info in archive.infolist())
    return {
        "schema": "sims2-nagori-build-report-v1",
        "status": "BUILT",
        "output": str(output),
        "zip_bytes": output.stat().st_size,
        "zip_sha256": archive_sha,
        "file_count": file_count,
        "uncompressed_bytes": uncompressed_bytes,
        "game": {
            "exe_sha256": game_report["exe"]["sha256"],
            "ijl15_sha256": game_report["ijl15"]["sha256"],
            "required_packs": [row["pack"] for row in game_report["required_packs"]],
            "optional_packs_missing": game_report["optional_packs_missing"],
        },
        "engine": {
            "wasm_path": engine_report["wasm"]["path"],
            "wasm_sha256": engine_report["wasm"]["sha256"],
            "wasm_validation": engine_report["wasm"]["validation"],
            "nagori_host_contract": engine_report["host"].get("contract_id"),
            "nagori_host_contract_version": engine_report["host"].get("contract_version"),
        },
    }


def inspect_game(game_root: Path) -> dict[str, Any]:
    return {"schema": "sims2-legacy-input-report-v1", "status": "VALID", **validate_game_root(game_root)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True, help="The user's local Legacy Collection root (Base, EP1...EP9, SP1...)")
    parser.add_argument("--inspect-game", action="store_true", help="Validate the local Legacy input only; do not create a ZIP")
    parser.add_argument("--engine-root", type=Path, help="Directory containing engine-manifest.json and the Nagori WebAssembly runtime files")
    parser.add_argument("--output", type=Path, help="Output Nagori ZIP path")
    parser.add_argument("--report", type=Path, help="Optional JSON report path; defaults to <output>.report.json")
    parser.add_argument("--node", default="node", help="Node.js executable used for WebAssembly validation")
    args = parser.parse_args(argv)

    try:
        if args.inspect_game:
            report = inspect_game(args.game_root)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0
        if args.engine_root is None or args.output is None:
            parser.error("--engine-root and --output are required unless --inspect-game is used")
        report_path = (args.report or args.output.with_suffix(args.output.suffix + ".report.json")).resolve()
        output_path = args.output.resolve()
        if report_path == output_path:
            raise BuildError("Build report path must differ from the output ZIP path")
        if report_path.is_relative_to(args.game_root.resolve()) or report_path.is_relative_to(args.engine_root.resolve()):
            raise BuildError("Build report must be outside both input directories")
        report = build_package(args.game_root, args.engine_root, output_path, node=args.node)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    except BuildError as exc:
        print(f"BUILD BLOCKED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
