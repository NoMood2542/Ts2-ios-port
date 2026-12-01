import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
UPSTREAM = REPO_ROOT / "vendor/upstream"
sys.path.insert(0, str(UPSTREAM))

from capstone.x86 import X86_OP_MEM, X86_OP_REG, X86_REG_MM0
from tools.ios_guest_pcrecomp.lift32 import Lifter
from lifter_adapter import install_checked_memory_adapter


class Mem:
    base = 0
    index = 0
    scale = 1
    disp = 0x1234
    segment = 0


class Operand:
    def __init__(self, kind, size=4, reg=0):
        self.type = kind
        self.size = size
        self.reg = reg
        self.mem = Mem()


class RealLifterAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.originals = install_checked_memory_adapter(Lifter)

    def test_real_lifter_scalar_reads_and_writes_use_checked_abi(self):
        lifter = Lifter()
        op = Operand(X86_OP_MEM, 4)
        self.assertEqual(lifter._fmt_mem_read(op.mem, 4), "RECOMP_GUEST_READ32(0x1234)")
        self.assertEqual(lifter._fmt_mem_write(op.mem, 4, "eax"),
                         "RECOMP_GUEST_WRITE32(0x1234, eax)")

    def test_real_lifter_mmx_memory_read_and_write_use_checked_abi(self):
        lifter = Lifter()
        op = Operand(X86_OP_MEM, 8)
        self.assertEqual(lifter._mm_read(op), "RECOMP_GUEST_READ64(0x1234)")
        self.assertEqual(lifter._mm_write(op, "value"),
                         "RECOMP_GUEST_WRITE64(0x1234, value)")

    def test_register_paths_remain_unchanged(self):
        lifter = Lifter()
        op = Operand(X86_OP_REG, 8, X86_REG_MM0)
        self.assertEqual(lifter._mm_read(op), "_mm[0]")
        self.assertEqual(lifter._mm_write(op, "value"), "_mm[0] = value")

    def test_real_lifter_blob_and_byte_reads_use_checked_runtime_helpers(self):
        lifter = Lifter()
        self.assertIn("recomp_guest_read_bytes((uint32_t)(0x1234), &_gm_blob_value, 16u)",
                      lifter._fmt_mem_blob_read(Mem(), 16))
        bytes_expr = lifter._fmt_mem_bytes_read(
            Mem(), 4, "_xmm[0] = xmm_mov(_gm_bytes_read_data)"
        )
        self.assertIn("recomp_guest_read_bytes((uint32_t)(0x1234), _gm_bytes_read_data, 4u)",
                      bytes_expr)
        self.assertIn("_xmm[0] = xmm_mov(_gm_bytes_read_data)", bytes_expr)

    def test_real_lifter_xmm_blob_store_uses_checked_write_helper(self):
        lifter = Lifter()
        expr = lifter._fmt_mem_blob_write(Mem(), 16, "_xmm[0]")
        self.assertIn("recomp_guest_write_bytes((uint32_t)(0x1234), &(_xmm[0]), 16u)", expr)

    def test_real_lifter_blob_write_uses_checked_byte_helper(self):
        lifter = Lifter()
        expr = lifter._fmt_mem_bytes_write(
            Mem(), 10, "fp_st80(_gm_bytes_write_data, fp_pop())"
        )
        self.assertIn("fp_st80(_gm_bytes_write_data, fp_pop())", expr)
        self.assertIn("recomp_guest_write_bytes((uint32_t)(0x1234), _gm_bytes_write_data, 10u)", expr)

    def test_real_lifter_bulk_fill_and_address_write_use_checked_helpers(self):
        lifter = Lifter()
        self.assertEqual(
            lifter._fmt_mem_fill_at("_e", "0", 28),
            "recomp_guest_fill_bytes((uint32_t)(_e), (uint8_t)(0), 28u)"
        )
        self.assertEqual(
            lifter._fmt_mem_write_at("(_e + 4u)", 2, "value"),
            "RECOMP_GUEST_WRITE16((uint32_t)((_e + 4u)), value);"
        )

    def test_real_lifter_x87_memory_source_uses_checked_reads(self):
        lifter = Lifter()
        f32 = lifter._fmt_fpu_src([Operand(X86_OP_MEM, 4)])
        f64 = lifter._fmt_fpu_src([Operand(X86_OP_MEM, 8)])
        integer = lifter._fmt_fpu_src([Operand(X86_OP_MEM, 2)])
        self.assertIn("recomp_guest_read_bytes", f32)
        self.assertIn("recomp_guest_read_bytes", f64)
        self.assertIn("RECOMP_GUEST_READ16", integer)

    def test_unsupported_width_fails_closed(self):
        lifter = Lifter()
        with self.assertRaises(ValueError):
            lifter._fmt_mem_read(Mem(), 10)
        with self.assertRaises(ValueError):
            lifter._fmt_mem_write(Mem(), 16, "value")


if __name__ == "__main__":
    unittest.main()
