import sys
import types
import unittest
from pathlib import Path

from capstone.x86 import X86_OP_MEM

REPO_ROOT = Path(__file__).resolve().parents[3]
UPSTREAM = REPO_ROOT / "vendor/upstream"
sys.path.insert(0, str(UPSTREAM))
sys.path.insert(0, str(UPSTREAM / "tools"))
# The ephemeral checkout intentionally contains patched submodule sources.
# Skip prepare_dependencies' dirty-tree guard in this isolated import test.
prepare_stub = types.ModuleType("prepare_dependencies")
prepare_stub.prepare = lambda name: None
sys.modules["prepare_dependencies"] = prepare_stub
tools_package = types.ModuleType("tools")
tools_package.__path__ = [
    str(UPSTREAM / "tools"),
    str(UPSTREAM / "reference/pcrecomp/tools"),
]
sys.modules["tools"] = tools_package
from tools.liftlib import CheckedLifter


class ActualLiftlibAdapterIntegrationTests(unittest.TestCase):
    def test_checked_adapter_is_installed_before_checkedlifter_creation(self):
        lifter = CheckedLifter()
        mem = type("Mem", (), {"base": 0, "index": 0, "scale": 1, "disp": 0, "segment": 0})()
        read = lifter._fmt_mem_read(mem, 4)
        write = lifter._fmt_mem_write(mem, 4, "0x12345678u")
        blob = lifter._fmt_mem_blob_read(mem, 16)
        byte_read = lifter._fmt_mem_bytes_read(mem, 10, "consume_x87(_gm_bytes_read_data)")
        byte_write = lifter._fmt_mem_bytes_write(mem, 10, "produce_x87(_gm_bytes_write_data)")
        fill = lifter._fmt_mem_fill_at("edi", "0", "28")
        address_write = lifter._fmt_mem_write_at("edi", 2, "value")

        self.assertIn("RECOMP_GUEST_READ32", read)
        self.assertIn("RECOMP_GUEST_WRITE32", write)
        self.assertIn("recomp_guest_read_bytes", blob)
        self.assertIn("recomp_guest_read_bytes", byte_read)
        self.assertIn("recomp_guest_write_bytes", byte_write)
        self.assertIn("recomp_guest_fill_bytes", fill)
        self.assertIn("RECOMP_GUEST_WRITE16", address_write)


if __name__ == "__main__":
    unittest.main()
