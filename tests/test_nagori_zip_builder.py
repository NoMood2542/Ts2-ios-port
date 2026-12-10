from __future__ import annotations

import gzip
import hashlib
import json
import tempfile
import unittest
import zipfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import nagori_zip_builder as builder


WASM_MINIMAL = bytes.fromhex("0061736d01000000")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class NagoriZipBuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.game = self.root / "Legacy"
        self.engine = self.root / "Engine"
        self.out = self.root / "out" / "Sims2-Legacy-Nagori.zip"
        self.game.mkdir()
        self.engine.mkdir()

        exe = b"test legacy exe image"
        dll = b"test ijl15 image"
        builder.EXPECTED_EXE_SHA256 = digest(exe)
        builder.EXPECTED_IJL15_SHA256 = digest(dll)

        for pack in builder.PACKS_REQUIRED:
            marker = self.game / pack / "TSData" / "Control" / "control0.dat"
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_bytes(b"control0")
        exe_path = self.game / "EP9" / "TSBin" / "Sims2EP9.exe"
        dll_path = self.game / "EP9" / "TSBin" / "ijl15.dll"
        exe_path.parent.mkdir(parents=True, exist_ok=True)
        exe_path.write_bytes(exe)
        dll_path.write_bytes(dll)
        (self.game / "Base" / "Extras").mkdir(parents=True, exist_ok=True)
        (self.game / "Base" / "Extras" / "pack-note.txt").write_text("keep me", encoding="utf-8")
        (self.game / "EP9" / "TSBin" / "crashpad_handler.exe").write_bytes(b"auxiliary pack file")

        wasm_path = self.engine / "sims2_recomp.wasm.gz"
        wasm_path.write_bytes(gzip.compress(WASM_MINIMAL, mtime=0))
        (self.engine / "index.html").write_text("<!doctype html><title>test</title>", encoding="utf-8")
        (self.engine / "sims2_recomp.js").write_text("// test loader\n", encoding="utf-8")

        files = []
        for name in ("index.html", "sims2_recomp.js", "sims2_recomp.wasm.gz"):
            path = self.engine / name
            files.append({"source": name, "package_path": name, "sha256": builder.sha256_file(path)})
        port = {
            "format": 1,
            "id": "sims2-legacy",
            "title": "The Sims 2 Legacy Collection",
            "origin": "pc",
            "runtime": "web",
            "module": "index.html",
            "data": {
                "kind": "pc-folder",
                "name": "The Sims 2 Legacy Collection game folder",
                "root": "Sims2",
                "required": [
                    "EP9/TSBin/Sims2EP9.exe",
                    "EP9/TSBin/ijl15.dll",
                    "Base/TSData/Control/control0.dat",
                    "EP9/TSData/Control/control0.dat",
                ],
            },
            "environment": {"NAGORI_WASM_GZ": 1},
            "draw": "app",
            "minAppVersion": "4.9.2",
        }
        manifest = {
            "schema": builder.SCHEMA,
            "game": {
                "id": "sims2-legacy-ep9",
                "source": {
                    "exe_sha256": builder.EXPECTED_EXE_SHA256,
                    "ijl15_sha256": builder.EXPECTED_IJL15_SHA256,
                },
            },
            "target": {
                "format": "wasm32-emscripten",
                "runtime": "web",
                "wasm_path": "sims2_recomp.wasm.gz",
                "wasm_package_path": "sims2_recomp.wasm.gz",
                "wasm_compression": "gzip",
                "wasm_sha256": builder.sha256_file(wasm_path),
            },
            "nagori_host": {
                "provider": "Nagori",
                "status": "verified",
                "contract_id": "test-host-contract",
                "contract_version": "1",
                "evidence": [{"kind": "official-doc", "reference": "test://host-contract"}],
            },
            "port": port,
            "files": files,
        }
        (self.engine / builder.ENGINE_MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )

    def tearDown(self):
        self.tmp.cleanup()
        builder.EXPECTED_EXE_SHA256 = "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88"
        builder.EXPECTED_IJL15_SHA256 = "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1"

    def test_game_root_validation(self):
        report = builder.validate_game_root(self.game)
        self.assertEqual(report["exe"]["sha256"], builder.EXPECTED_EXE_SHA256)
        self.assertEqual(len(report["required_packs"]), len(builder.PACKS_REQUIRED))
        self.assertIn("SP3", report["optional_packs_missing"])

    def test_build_creates_zip_with_port_engine_and_user_game_data(self):
        report = builder.build_package(self.game, self.engine, self.out, node="node")
        self.assertEqual(report["status"], "BUILT")
        with zipfile.ZipFile(self.out) as archive:
            names = set(archive.namelist())
            self.assertIn("port.json", names)
            self.assertIn("index.html", names)
            self.assertIn("sims2_recomp.wasm.gz", names)
            self.assertIn("Sims2/Base/TSData/Control/control0.dat", names)
            self.assertIn("Sims2/EP9/TSBin/Sims2EP9.exe", names)
            self.assertIn("Sims2/Base/Extras/pack-note.txt", names)
            self.assertIn("Sims2/EP9/TSBin/crashpad_handler.exe", names)

    def test_refuses_unverified_host_contract(self):
        path = self.engine / builder.ENGINE_MANIFEST_NAME
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["nagori_host"]["status"] = "unknown"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(builder.BuildError, "Nagori host compatibility is not verified"):
            builder.build_package(self.game, self.engine, self.out, node="node")
        self.assertFalse(self.out.exists())

    def test_refuses_wrong_engine_source_hash(self):
        path = self.engine / builder.ENGINE_MANIFEST_NAME
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["game"]["source"]["exe_sha256"] = "0" * 64
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(builder.BuildError, "not built from the exact Sims2EP9.exe"):
            builder.build_package(self.game, self.engine, self.out, node="node")
        self.assertFalse(self.out.exists())

    def test_refuses_path_traversal(self):
        with self.assertRaises(builder.BuildError):
            builder.safe_relative_path("../outside.exe", label="test")

    def test_refuses_wasm_hash_mismatch(self):
        path = self.engine / builder.ENGINE_MANIFEST_NAME
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["target"]["wasm_sha256"] = "0" * 64
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(builder.BuildError, "WebAssembly SHA-256 does not match"):
            builder.build_package(self.game, self.engine, self.out, node="node")
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
