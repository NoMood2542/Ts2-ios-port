import importlib.util
import sys
import unittest
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_EAX, X86_REG_MM0, X86_REG_XMM0

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "vendor/upstream"))
from tools.ios_guest_pcrecomp.lift32 import Lifter
from lifter_adapter import install_checked_memory_adapter

PATCHED_SSE = REPO_ROOT / "vendor/upstream/tools/sse_ext.py"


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
        self.imm = 0


class Insn:
    def __init__(self, operands):
        self.operands = operands


class InstructionProxy:
    def __init__(self, instruction):
        self._instruction = instruction

    def __getattr__(self, name):
        return getattr(self._instruction, name)

    def get_branch_target(self):
        return None


class IntegratedFormatter:
    def _fmt_mem_addr(self, mem):
        return "effective_address()"

    def _fmt_mem_blob_read(self, mem, size):
        return f"CHECKED_BLOB_READ({size}, effective_address())"

    def _fmt_mem_bytes_read(self, mem, size, consumer):
        return f"CHECKED_BYTES_READ({size}, {consumer})"

    def _fmt_mem_read(self, mem, size):
        return f"CHECKED_SCALAR_READ({size}, effective_address())"

    def _fmt_mem_write(self, mem, size, value):
        return f"CHECKED_SCALAR_WRITE({size}, effective_address(), {value})"

    def _fmt_mem_fill_at(self, address, byte_value, size):
        return f"CHECKED_FILL({address}, {size})"

    def _fmt_mem_write_at(self, address, size, value):
        return f"CHECKED_WRITE_AT({address}, {size}, {value});"


def load_patched_sse():
    if not PATCHED_SSE.is_file():
        raise FileNotFoundError(f"integrated patched SSE source missing: {PATCHED_SSE}")
    spec = importlib.util.spec_from_file_location("integrated_sse_ext", PATCHED_SSE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class IntegratedPatchPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_patched_sse()

    def test_integrated_xmm_and_pmov_use_checked_memory_hooks(self):
        lifter = IntegratedFormatter()
        xmm = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 16)])
        pmov = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 4)])
        xmm_out = "\n".join(self.module.lift_ext(lifter, xmm, "paddb", "/* xmm */"))
        pmov_out = "\n".join(self.module.lift_ext(lifter, pmov, "pmovzxbd", "/* pmov */"))
        self.assertIn("CHECKED_BLOB_READ(16", xmm_out)
        self.assertIn("CHECKED_BYTES_READ(4", pmov_out)

    def test_integrated_scalar_and_fpu_paths_use_checked_hooks(self):
        lifter = IntegratedFormatter()
        fldenv = Insn([Op(X86_OP_MEM, 2)])
        fnstenv = Insn([Op(X86_OP_MEM, 28)])
        movddup = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 8)])
        a = "\n".join(self.module.lift_ext(lifter, fldenv, "fldenv", "/* fldenv */"))
        b = "\n".join(self.module.lift_ext(lifter, fnstenv, "fnstenv", "/* fnstenv */"))
        c = "\n".join(self.module.lift_ext(lifter, movddup, "movddup", "/* movddup */"))
        self.assertIn("CHECKED_SCALAR_READ(2", a)
        self.assertIn("CHECKED_FILL(_e, 28)", b)
        self.assertIn("CHECKED_WRITE_AT((_e + 8u), 2", b)
        self.assertIn("CHECKED_SCALAR_READ(8", c)

    def test_patched_sse_runs_through_actual_pinned_lifter_adapter(self):
        install_checked_memory_adapter(Lifter)
        lifter = Lifter()
        xmm = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 16)])
        pmov = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 4)])
        fnstenv = Insn([Op(X86_OP_MEM, 28)])
        xmm_out = "\\n".join(self.module.lift_ext(lifter, xmm, "paddb", "/* xmm */"))
        pmov_out = "\\n".join(self.module.lift_ext(lifter, pmov, "pmovzxbd", "/* pmov */"))
        env_out = "\\n".join(self.module.lift_ext(lifter, fnstenv, "fnstenv", "/* fnstenv */"))
        self.assertIn("recomp_guest_read_bytes", xmm_out)
        self.assertIn("_gm_blob_value", xmm_out)
        self.assertIn("recomp_guest_read_bytes", pmov_out)
        self.assertIn("_gm_bytes_read_data", pmov_out)
        self.assertIn("recomp_guest_fill_bytes", env_out)
        self.assertIn("RECOMP_GUEST_WRITE16", env_out)

    def test_actual_lifter_covers_remaining_patched_x87_and_sse_memory_forms(self):
        install_checked_memory_adapter(Lifter)
        lifter = Lifter()
        fldenv = Insn([Op(X86_OP_MEM, 2)])
        fisttp = Insn([Op(X86_OP_MEM, 2)])
        movddup = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 8)])
        pextrb = Insn([Op(X86_OP_MEM, 1), Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_IMM, 1)])
        pinsrb = Insn([Op(X86_OP_REG, 16, X86_REG_XMM0), Op(X86_OP_MEM, 1), Op(X86_OP_IMM, 1)])
        pinsrw = Insn([Op(X86_OP_REG, 8, X86_REG_MM0), Op(X86_OP_MEM, 2), Op(X86_OP_IMM, 2)])

        outputs = {
            "fldenv": self.module.lift_ext(lifter, fldenv, "fldenv", "/* fldenv */"),
            "fisttp": self.module.lift_ext(lifter, fisttp, "fisttp", "/* fisttp */"),
            "movddup": self.module.lift_ext(lifter, movddup, "movddup", "/* movddup */"),
            "pextrb": self.module.lift_ext(lifter, pextrb, "pextrb", "/* pextrb */"),
            "pinsrb": self.module.lift_ext(lifter, pinsrb, "pinsrb", "/* pinsrb */"),
            "pinsrw": self.module.lift_ext(lifter, pinsrw, "pinsrw", "/* pinsrw */"),
        }
        rendered = {name: "\\n".join(lines) for name, lines in outputs.items()}
        self.assertIn("RECOMP_GUEST_READ16", rendered["fldenv"])
        self.assertIn("RECOMP_GUEST_WRITE16", rendered["fisttp"])
        self.assertIn("RECOMP_GUEST_READ64", rendered["movddup"])
        self.assertIn("RECOMP_GUEST_WRITE8", rendered["pextrb"])
        self.assertIn("RECOMP_GUEST_READ8", rendered["pinsrb"])
        self.assertIn("RECOMP_GUEST_READ16", rendered["pinsrw"])

    def test_real_liftlib_installs_adapter_before_checked_lifter_subclass(self):
        liftlib_path = REPO_ROOT / "vendor/upstream/tools/liftlib.py"
        adapter_path = REPO_ROOT / "vendor/upstream/tools/ios_guest_memory_adapter.py"
        self.assertTrue(adapter_path.is_file(), "adapter must be copied into upstream tools")
        source = liftlib_path.read_text(encoding="utf-8")
        import_pos = source.find("from ios_guest_pcrecomp.lift32 import Lifter")
        install_pos = source.find("install_checked_memory_adapter(Lifter)")
        subclass_pos = source.find("class CheckedLifter(Lifter)")
        self.assertGreaterEqual(import_pos, 0)
        self.assertGreater(install_pos, import_pos)
        self.assertGreater(subclass_pos, install_pos)
        self.assertIn("def checked_read(self, mem, size):", adapter_path.read_text(encoding="utf-8"))

    def test_actual_patched_lifter_bitops_and_control_flow_use_checked_memory(self):
        install_checked_memory_adapter(Lifter)
        lifter = Lifter()
        decoder = Cs(CS_ARCH_X86, CS_MODE_32)
        decoder.detail = True
        cases = {
            "bt": bytes.fromhex("0f a3 08"),
            "bts": bytes.fromhex("0f ab 08"),
            "btr": bytes.fromhex("0f b3 08"),
            "btc": bytes.fromhex("0f bb 08"),
            "indirect_call": bytes.fromhex("ff 10"),
            "indirect_jump": bytes.fromhex("ff 20"),
            "les": bytes.fromhex("c4 00"),
            "fld_tbyte": bytes.fromhex("db 28"),
            "fstp_tbyte": bytes.fromhex("db 38"),
        }
        class InstructionProxy:
            def __init__(self, capstone_insn):
                self.mnemonic = capstone_insn.mnemonic
                self.op_str = capstone_insn.op_str
                self.operands = capstone_insn.operands
                self.address = capstone_insn.address
                self.size = capstone_insn.size
                self.bytes = capstone_insn.bytes
                self.id = capstone_insn.id
                self.prefix = capstone_insn.prefix

            def get_branch_target(self):
                return None

        rendered = {}
        for name, code in cases.items():
            insn = InstructionProxy(next(decoder.disasm(code, 0x1000)))
            rendered[name] = "\\n".join(lifter.lift_instruction(InstructionProxy(insn)))
        for name in ("bts", "btr", "btc"):
            self.assertIn("recomp_guest_bitop32", rendered[name], name)
        self.assertIn("RECOMP_GUEST_READ32", rendered["bt"])
        self.assertIn("RECOMP_GUEST_READ32", rendered["indirect_call"])
        self.assertIn("RECOMP_GUEST_READ32", rendered["indirect_jump"])
        self.assertIn("RECOMP_GUEST_READ32", rendered["les"])
        self.assertIn("recomp_guest_read_bytes", rendered["fld_tbyte"])
        self.assertIn("recomp_guest_write_bytes", rendered["fstp_tbyte"])

    def test_actual_sse_lifter_memory_loads_and_stores_use_checked_abi(self):
        install_checked_memory_adapter(Lifter)
        lifter = Lifter()
        decoder = Cs(CS_ARCH_X86, CS_MODE_32)
        decoder.detail = True

        class InstructionProxy:
            def __init__(self, capstone_insn):
                self.mnemonic = capstone_insn.mnemonic
                self.op_str = capstone_insn.op_str
                self.operands = capstone_insn.operands
                self.address = capstone_insn.address
                self.size = capstone_insn.size
                self.bytes = capstone_insn.bytes

            def get_branch_target(self):
                return None

        cases = {
            "ldmxcsr": ("0f ae 10", "RECOMP_GUEST_READ32"),
            "stmxcsr": ("0f ae 18", "RECOMP_GUEST_WRITE32"),
            "movss_load": ("f3 0f 10 00", "RECOMP_GUEST_READ32"),
            "movss_store": ("f3 0f 11 00", "RECOMP_GUEST_WRITE32"),
            "movups_load": ("0f 10 00", "recomp_guest_read_bytes"),
            "movups_store": ("0f 11 00", "recomp_guest_write_bytes"),
            "movlps_load": ("0f 12 00", "RECOMP_GUEST_READ64"),
            "movlps_store": ("0f 13 00", "RECOMP_GUEST_WRITE64"),
        }
        for name, (encoding, expected) in cases.items():
            decoded = next(decoder.disasm(bytes.fromhex(encoding), 0x2000))
            rendered = "\\n".join(lifter.lift_instruction(InstructionProxy(decoded)))
            self.assertIn(expected, rendered, name)

    def test_actual_lifter_x87_segment_stack_and_string_memory_paths_use_checked_abi(self):
        install_checked_memory_adapter(Lifter)

        class SyntheticInstruction:
            def __init__(self, mnemonic, operands=()):
                self.mnemonic = mnemonic
                self.op_str = ""
                self.operands = list(operands)
                self.address = 0x3000
                self.size = 1
                self.bytes = b"\\x90"
                self.id = 0
                self.prefix = [0, 0, 0, 0]

            def get_branch_target(self):
                return None

        def mem(size):
            return Op(X86_OP_MEM, size)

        def reg(size=4):
            return Op(X86_OP_REG, size, X86_REG_EAX)

        cases = {
            "fild16": ("fild", [mem(2)], "RECOMP_GUEST_READ16"),
            "fild32": ("fild", [mem(4)], "RECOMP_GUEST_READ32"),
            "fild64": ("fild", [mem(8)], "RECOMP_GUEST_READ64"),
            "fstp32": ("fstp", [mem(4)], "recomp_guest_write_bytes"),
            "fstp64": ("fstp", [mem(8)], "recomp_guest_write_bytes"),
            "fstp80": ("fstp", [mem(10)], "recomp_guest_write_bytes"),
            "fistp16": ("fistp", [mem(2)], "RECOMP_GUEST_WRITE16"),
            "fistp32": ("fistp", [mem(4)], "RECOMP_GUEST_WRITE32"),
            "fistp64": ("fistp", [mem(8)], "RECOMP_GUEST_WRITE64"),
            "fimul16": ("fimul", [mem(2)], "RECOMP_GUEST_READ16"),
            "fnstsw": ("fnstsw", [mem(2)], "RECOMP_GUEST_WRITE16"),
            "fnstcw": ("fnstcw", [mem(2)], "RECOMP_GUEST_WRITE16"),
            "fldcw": ("fldcw", [mem(2)], "RECOMP_GUEST_READ16"),
            "xlat": ("xlat", [], "RECOMP_GUEST_READ8"),
            "scasd": ("scasd", [], "RECOMP_GUEST_READ32"),
            "les": ("les", [reg(), mem(6)], "RECOMP_GUEST_READ32"),
            "indirect_call": ("call", [mem(4)], "RECOMP_GUEST_READ32"),
            "indirect_jump": ("jmp", [mem(4)], "RECOMP_GUEST_READ32"),
            "push_mem": ("push", [mem(4)], "RECOMP_GUEST_READ32"),
            "pop_mem": ("pop", [mem(4)], "RECOMP_GUEST_WRITE32"),
        }
        lifter = Lifter(computed_ret=True)
        rendered = {}
        for name, (mnemonic, operands, expected) in cases.items():
            instruction = SyntheticInstruction(mnemonic, operands)
            rendered[name] = "\\n".join(lifter.lift_instruction(instruction))
            self.assertIn(expected, rendered[name], name)

        ret = SyntheticInstruction("ret")
        ret_code = "\\n".join(lifter.lift_instruction(ret))
        self.assertIn("RECOMP_GUEST_READ32(esp)", ret_code)

    def test_integrated_source_has_no_direct_scalar_memory_macros(self):
        source = PATCHED_SSE.read_text(encoding="utf-8")
        for token in ("MEM8(", "MEM16(", "MEM32(", "MEM64(",
                      "memcpy(_b, (const void *)ADDR(",
                      "memset((void *)ADDR(", "xmm_ld({addr(op)})"):
            self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
