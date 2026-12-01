"""Exercise the adapter through the exact pinned pcrecomp formatter methods."""

import ast
import os
import unittest
from pathlib import Path

from formatter_adapter import CheckedMemoryFormatter

REPO_ROOT = Path(__file__).resolve().parents[3]
UPSTREAM_LIFT32 = Path(
    os.environ.get(
        "PCRECOMP_LIFT32",
        str(REPO_ROOT / "vendor/pcrecomp/tools/lift/lift32.py"),
    )
)


class MemoryOperand:
    base = 0
    index = 0
    disp = 0
    segment = 0


class Operand:
    type = 3  # X86_OP_MEM supplied to the extracted upstream methods
    size = 4
    mem = MemoryOperand()


def load_vendor_formatter():
    if not UPSTREAM_LIFT32.is_file():
        raise FileNotFoundError(
            f"Pinned pcrecomp source is required at {UPSTREAM_LIFT32}"
        )
    tree = ast.parse(UPSTREAM_LIFT32.read_text())
    lifter = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Lifter"
    )
    wanted = {
        "_fmt_read", "_fmt_write", "_fmt_mem_addr",
        "_fmt_mem_read", "_fmt_mem_write",
    }
    methods = [
        node for node in lifter.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in wanted
    ]
    if {node.name for node in methods} != wanted:
        raise AssertionError("Pinned upstream formatter method set changed")
    fixture_class = ast.ClassDef(
        name="VendorLifterFixture",
        bases=[],
        keywords=[],
        body=methods,
        decorator_list=[],
    )
    module = ast.Module(body=[fixture_class], type_ignores=[])
    ast.fix_missing_locations(module)
    namespace = {
        "X86_OP_REG": 1,
        "X86_OP_IMM": 2,
        "X86_OP_MEM": 3,
        "X86_REG_FS": 101,
        "X86_REG_GS": 102,
        "X86_REG_ES": 103,
        "reg_name": lambda reg: f"reg_{reg}",
    }
    exec(compile(module, str(UPSTREAM_LIFT32), "exec"), namespace)
    return namespace["VendorLifterFixture"]


class PinnedUpstreamContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vendor_lifter = load_vendor_formatter()

    def make_lifter(self):
        class PatchedLifter(CheckedMemoryFormatter, self.vendor_lifter):
            guest_memory_expr = "memory"
            _patched_disp = None
            _patched_imm = None
            reloc = None
            dos = False
            mmx_register_map = {201: 0}
        return PatchedLifter()

    def test_upstream_read_dispatch_uses_checked_adapter(self):
        out = self.make_lifter()._fmt_read(Operand())
        self.assertIn("guest_read_bytes(memory", out)
        self.assertIn("4u", out)

    def test_upstream_write_dispatch_uses_assignment_expression_adapter(self):
        out = self.make_lifter()._fmt_write(Operand(), "rhs")
        self.assertIn("guest_write_bytes(memory", out)
        self.assertTrue(out.startswith("({"))
        self.assertTrue(out.endswith("})"))

    def test_mmx_memory_read_bypasses_are_intercepted(self):
        out = self.make_lifter()._mm_read(Operand())
        self.assertIn("guest_read_bytes(memory", out)
        self.assertIn("8u", out)

    def test_mmx_memory_write_bypasses_are_intercepted(self):
        out = self.make_lifter()._mm_write(Operand(), "mmx_value")
        self.assertIn("guest_write_bytes(memory", out)
        self.assertIn("8u", out)
        self.assertTrue(out.startswith("({"))

    def test_mmx_register_behavior_is_preserved(self):
        operand = Operand()
        operand.type = 1
        operand.reg = 201
        lifter = self.make_lifter()
        self.assertEqual(lifter._mm_read(operand), "_mm[0]")
        self.assertEqual(lifter._mm_write(operand, "v"), "_mm[0] = v")

    def test_upstream_unknown_width_fails_closed(self):
        operand = Operand()
        operand.size = 3
        with self.assertRaisesRegex(ValueError, "unsupported operand width"):
            self.make_lifter()._fmt_read(operand)
        with self.assertRaisesRegex(ValueError, "unsupported operand width"):
            self.make_lifter()._fmt_write(operand, "rhs")


if __name__ == "__main__":
    unittest.main()
