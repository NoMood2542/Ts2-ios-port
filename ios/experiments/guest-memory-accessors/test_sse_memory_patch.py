import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

from capstone.x86 import X86_OP_MEM, X86_OP_REG, X86_REG_XMM0, X86_REG_MM0

from patch_sse_ext import patch_sse_source

REPO_ROOT = Path(__file__).resolve().parents[3]
UPSTREAM_SSE = REPO_ROOT / "vendor/upstream/tools/sse_ext.py"


class Mem:
    base = 0
    index = 0
    disp = 0
    segment = 0


class Op:
    def __init__(self, kind, size=16, reg=0):
        self.type = kind
        self.size = size
        self.reg = reg
        self.mem = Mem()
        self.imm = 0


class Insn:
    def __init__(self, operands):
        self.operands = operands


class FakeLifter:
    def _fmt_mem_addr(self, mem):
        return "effective_address()"

    def _fmt_mem_blob_read(self, mem, size):
        return f"CHECKED_XMM_READ({size}, effective_address())"

    def _fmt_mem_bytes_read(self, mem, size, consumer):
        return f"CHECKED_BYTES({size}, {consumer})"

    def _fmt_mem_read(self, mem, size):
        return f"CHECKED_SCALAR_READ({size}, effective_address())"

    def _fmt_mem_write(self, mem, size, value):
        return f"CHECKED_SCALAR_WRITE({size}, effective_address(), {value})"

    def _fmt_mem_fill_at(self, address, byte_value, size):
        return f"CHECKED_FILL({address}, {size})"

    def _fmt_mem_write_at(self, address, size, value):
        return f"CHECKED_WRITE_AT({address}, {size}, {value});"


def load_patched_module():
    if not UPSTREAM_SSE.is_file():
        raise FileNotFoundError(f"pinned upstream SSE source missing: {UPSTREAM_SSE}")
    patched = patch_sse_source(UPSTREAM_SSE.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "sse_ext_patched.py"
        path.write_text(patched, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("sse_ext_patched", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module


class SSEMemoryPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_patched_module()

    def test_source_patch_fails_closed_on_upstream_drift(self):
        with self.assertRaisesRegex(ValueError, "expected exactly one"):
            patch_sse_source("def unrelated(): pass")

    def test_xmm_memory_operand_uses_checked_sixteen_byte_read(self):
        insn = Insn([
            Op(X86_OP_REG, 16, X86_REG_XMM0),
            Op(X86_OP_MEM, 16),
        ])
        output = self.module.lift_ext(FakeLifter(), insn, "paddb", "/* test */")
        joined = "\n".join(output)
        self.assertIn("CHECKED_XMM_READ(16, effective_address())", joined)
        self.assertNotIn("xmm_ld(", joined)

    def test_pmov_memory_operand_uses_checked_exact_width_read(self):
        insn = Insn([
            Op(X86_OP_REG, 16, X86_REG_XMM0),
            Op(X86_OP_MEM, 4),
        ])
        output = self.module.lift_ext(FakeLifter(), insn, "pmovzxbd", "/* test */")
        joined = "\n".join(output)
        self.assertIn("CHECKED_BYTES(4,", joined)
        self.assertNotIn("memcpy(", joined)
        self.assertNotIn("ADDR(", joined)

    def test_fldenv_uses_checked_two_byte_read(self):
        insn = Insn([Op(X86_OP_MEM, 2)])
        output = self.module.lift_ext(FakeLifter(), insn, "fldenv", "/* test */")
        self.assertIn("CHECKED_SCALAR_READ(2", "\n".join(output))

    def test_fnstenv_uses_checked_fill_and_offset_writes(self):
        insn = Insn([Op(X86_OP_MEM, 28)])
        output = self.module.lift_ext(FakeLifter(), insn, "fnstenv", "/* test */")
        joined = "\n".join(output)
        self.assertIn("CHECKED_FILL(_e, 28)", joined)
        self.assertIn("CHECKED_WRITE_AT(_e, 2", joined)
        self.assertIn("CHECKED_WRITE_AT((_e + 4u), 2", joined)
        self.assertIn("CHECKED_WRITE_AT((_e + 8u), 2", joined)
        self.assertNotIn("memset(", joined)

    def test_movddup_memory_uses_checked_eight_byte_read(self):
        insn = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 8)])
        output = self.module.lift_ext(FakeLifter(), insn, "movddup", "/* test */")
        self.assertIn("CHECKED_SCALAR_READ(8", "\n".join(output))

    def test_pextrb_memory_destination_uses_checked_write(self):
        insn = Insn([Op(X86_OP_MEM, 1), Op(X86_OP_REG, 16, X86_REG_XMM0), Op(0, 1)])
        output = self.module.lift_ext(FakeLifter(), insn, "pextrb", "/* test */")
        self.assertIn("CHECKED_SCALAR_WRITE(1", "\n".join(output))

    def test_pinsrb_memory_source_uses_checked_one_byte_read(self):
        insn = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 1), Op(0, 1)])
        output = self.module.lift_ext(FakeLifter(), insn, "pinsrb", "/* test */")
        self.assertIn("CHECKED_SCALAR_READ(1", "\n".join(output))

    def test_pinsrw_memory_source_uses_checked_two_byte_read(self):
        insn = Insn([Op(X86_OP_REG, 8, X86_REG_MM0), Op(X86_OP_MEM, 2), Op(0, 1)])
        output = self.module.lift_ext(FakeLifter(), insn, "pinsrw", "/* test */")
        self.assertIn("CHECKED_SCALAR_READ(2", "\n".join(output))

    def test_fisttp_memory_destination_uses_checked_width(self):
        insn = Insn([Op(X86_OP_MEM, 4)])
        output = self.module.lift_ext(FakeLifter(), insn, "fisttp", "/* test */")
        self.assertIn("CHECKED_SCALAR_WRITE(4", "\n".join(output))

    def test_patched_source_has_no_two_targeted_raw_paths(self):
        source = patch_sse_source(UPSTREAM_SSE.read_text(encoding="utf-8"))
        self.assertNotIn("xmm_ld({addr(op)})", source)
        self.assertNotIn("memcpy(_b, (const void *)ADDR(", source)


if __name__ == "__main__":
    unittest.main()
