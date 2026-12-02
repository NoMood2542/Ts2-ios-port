import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from patch_lifter_memory import patch_lifter_source, patch_liftlib_source, patch_lift32_sse_source


class PinnedLifterMemoryPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = REPO_ROOT / "vendor/upstream/reference/pcrecomp/tools/lift/lift32.py"
        if not cls.path.is_file():
            raise FileNotFoundError(cls.path)
        cls.original = cls.path.read_text(encoding="utf-8")
        cls.patched = patch_lifter_source(cls.original)
        cls.liftlib_path = REPO_ROOT / "vendor/upstream/tools/liftlib.py"
        cls.liftlib_original = cls.liftlib_path.read_text(encoding="utf-8")
        cls.liftlib_patched = patch_liftlib_source(cls.liftlib_original)
        cls.sse_lifter_path = REPO_ROOT / "vendor/upstream/reference/pcrecomp/tools/lift/lift32_sse.py"
        cls.sse_lifter_original = cls.sse_lifter_path.read_text(encoding="utf-8")
        cls.sse_lifter_patched = patch_lift32_sse_source(cls.sse_lifter_original)

    def test_all_patched_python_sources_are_syntactically_valid(self):
        try:
            compile(self.patched, str(self.path), "exec")
        except SyntaxError as exc:
            lines = self.patched.splitlines()
            lo = max(0, (exc.lineno or 1) - 8)
            hi = min(len(lines), (exc.lineno or 1) + 5)
            print("\\n".join(f"{i + 1}: {lines[i]!r}" for i in range(lo, hi)))
            raise
        compile(self.liftlib_patched, str(self.liftlib_path), "exec")
        compile(self.sse_lifter_patched, str(self.sse_lifter_path), "exec")

    def test_sse_lifter_load_store_and_mxcsr_paths_use_checked_helpers(self):
        self.assertIn("L._fmt_mem_blob_read(op.mem, 16)", self.sse_lifter_patched)
        self.assertIn("L._fmt_mem_blob_write(d.mem, 16", self.sse_lifter_patched)
        self.assertIn("L._fmt_mem_read", self.sse_lifter_patched)
        self.assertIn("L._fmt_mem_write", self.sse_lifter_patched)
        for token in ("MEM8(", "MEM16(", "MEM32(", "MEM64(", "xmm_ld(", "xmm_st("):
            self.assertNotIn(token, self.sse_lifter_patched)

    def test_liftlib_special_paths_use_checked_memory_helpers(self):
        self.assertIn("RECOMP_GUEST_READ32(esp)", self.liftlib_patched)
        self.assertIn("RECOMP_GUEST_WRITE", self.liftlib_patched)
        self.assertIn("self._fmt_mem_blob_read(source.mem, 16)", self.liftlib_patched)
        self.assertNotIn("xmm_ld({self._fmt_mem_addr(source.mem)})", self.liftlib_patched)

    def test_memory_bit_modify_uses_atomic_checked_runtime_helper(self):
        self.assertIn("recomp_guest_bitop32", self.patched)
        self.assertIn("RECOMP_GUEST_READ32", self.patched)
        self.assertNotIn("MEM32({addr}) = {v}", self.patched)

    def test_pop_memory_destination_uses_checked_write_formatter(self):
        self.assertIn("self._fmt_write(ops[0]", self.patched)
        self.assertNotIn("POP32(esp, {self._fmt_read(ops[0])}", self.patched)

    def test_rep_movs_uses_checked_copy_helper(self):
        self.assertIn("recomp_guest_copy_bytes(edi, esi, _b)", self.patched)
        self.assertIn("recomp_guest_copy_bytes(edi - _b", self.patched)
        self.assertNotIn("memmove((void*)ADDR(", self.patched)

    def test_rep_stos_uses_checked_repeated_fill(self):
        self.assertIn("recomp_guest_fill_repeat", self.patched)
        for token in ("memset((void*)ADDR(", "MEMSET16((void*)ADDR(", "MEMSET32((void*)ADDR("):
            self.assertNotIn(token, self.patched)

    def test_x87_and_indirect_memory_paths_use_checked_helpers(self):
        for token in (
            "self._fmt_mem_bytes_read(ops[0].mem, 10",
            "fp_ld80(_gm_bytes_read_data)",
            "self._fmt_mem_read(ops[0].mem, 2)",
            "self._fmt_mem_read(ops[0].mem, 4)",
            "self._fmt_mem_read(ops[0].mem, 8)",
            "self._fmt_mem_write(ops[0].mem, 2",
            "self._fmt_mem_write(ops[0].mem, 4",
            "self._fmt_mem_write(ops[0].mem, 8",
            "self._fmt_mem_bytes_read(",
            "ops[0].mem, 10",
            "self._fmt_mem_bytes_write(ops[0].mem, 10"
        ):
            self.assertIn(token, self.patched)
        for token in ("*(double*)ADDR(", "*(float*)ADDR(",
                      "fp_ld80((const uint8_t*)ADDR(", "fp_st80((uint8_t*)ADDR("):
            self.assertNotIn(token, self.patched)

    def test_bit_test_modify_uses_atomic_checked_runtime_helper(self):
        self.assertIn("recomp_guest_bitop32", self.patched)
        self.assertNotIn('a = f"MEM32({addr})"', self.patched)
        self.assertNotIn('write = lambda v: f"MEM32({addr}) = {v}"', self.patched)

    def test_scalar_string_operations_use_checked_accessors(self):
        for token in (
            "RECOMP_GUEST_WRITE8(edi, RECOMP_GUEST_READ8(esi))",
            "RECOMP_GUEST_WRITE16(edi, RECOMP_GUEST_READ16(esi))",
            "RECOMP_GUEST_WRITE32(edi, RECOMP_GUEST_READ32(esi))",
            "SET_LO8(eax, RECOMP_GUEST_READ8(esi))",
            "SET_LO16(eax, RECOMP_GUEST_READ16(esi))",
            "eax = RECOMP_GUEST_READ32(esi)",
            "RECOMP_GUEST_READ8', 2: 'RECOMP_GUEST_READ16'",
        ):
            self.assertIn(token, self.patched)


if __name__ == "__main__":
    unittest.main()
