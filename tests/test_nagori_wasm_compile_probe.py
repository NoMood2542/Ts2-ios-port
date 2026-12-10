import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import nagori_wasm_compile_probe as probe


HEADER_FIXTURE = """#if defined(_MSC_VER) || (!defined(__aarch64__) && !defined(__arm__) && \\
    !(defined(VOID_DESKTOP_TEST) && defined(__linux__) && defined(__x86_64__)))
#error "This header is the ARM runtime model; x86 builds use native/recomp_types.h"
#endif
#if defined(__aarch64__) || (defined(VOID_DESKTOP_TEST) && defined(__x86_64__))
#ifndef VOID_GUEST_BASE
#define VOID_GUEST_BASE 0x2000000000ull
#endif
#define VOID_GUEST_SPAN 0x100000000ull
#define VOID_GUEST_SEGMENTED 0
#elif defined(__arm__)
#ifndef VOID_GUEST_BASE
#define VOID_GUEST_BASE 0ull
#endif
#define VOID_GUEST_SPAN 0ull
#define VOID_GUEST_SEGMENTED 1
#endif
"""


class WasmProbeTests(unittest.TestCase):
    def test_wasm_header_is_explicit_compile_only_branch(self):
        result = probe.make_wasm_header(HEADER_FIXTURE)
        self.assertIn("#if defined(_MSC_VER) || !defined(__wasm32__)", result)
        self.assertIn("#elif defined(__wasm32__)", result)
        self.assertIn("#define VOID_GUEST_BASE 0ull", result)
        self.assertIn("#define VOID_GUEST_SEGMENTED 1", result)
        self.assertIn("#if defined(__aarch64__)", result)
        self.assertIn("0x2000000000ull", result)  # retained but unreachable for wasm32

    def test_unknown_header_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "architecture guard"):
            probe.make_wasm_header("/* changed upstream header */")

    def test_expected_legacy_image_hashes_are_pinned(self):
        self.assertEqual(
            probe.EXPECTED_IMAGES["Sims2EP9"],
            "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88",
        )
        self.assertEqual(
            probe.EXPECTED_IMAGES["ijl15"],
            "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1",
        )

    def test_path_escape_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "escapes upstream root"):
            probe.inside(Path("/tmp/upstream"), Path("/tmp/outside/file.c"))


if __name__ == "__main__":
    unittest.main()
