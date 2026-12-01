import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ios_memory_codegen import (Access, copy_stmt, fill_stmt, read_expr, write_expr,
                                read_x87_80_expr, write_x87_80_stmt, write_blob_stmt,\n                                read_bytes_expr)
from formatter_adapter import CheckedMemoryFormatter


class FakeLifter(CheckedMemoryFormatter):
    def _fmt_mem_addr(self, mem):
        return f"({mem})"


class FormatterAdapterTests(unittest.TestCase):
    def setUp(self):
        self.lifter = FakeLifter()

    def test_read_adapter_returns_rvalue_expression(self):
        out = self.lifter._fmt_mem_read("effective_address()", 4)
        self.assertIn("guest_read_bytes", out)
        self.assertEqual(out.count("effective_address()"), 1)

    def test_write_adapter_returns_assignment_compatible_expression(self):
        out = self.lifter._fmt_mem_write("effective_address()", 4, "next_value()")
        self.assertTrue(out.startswith("({"))
        self.assertTrue(out.endswith("})"))
        self.assertEqual(out.count("effective_address()"), 1)
        self.assertEqual(out.count("next_value()"), 1)
        self.assertIn("guest_write_bytes", out)

    def test_unknown_width_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "unsupported operand width"):
            self.lifter._fmt_mem_read("ea", 3)
        with self.assertRaisesRegex(ValueError, "unsupported operand width"):
            self.lifter._fmt_mem_write("ea", 10, "value")

    def test_assignment_expression_yields_stored_value(self):
        out = self.lifter._fmt_mem_write("ea", 2, "rhs")
        self.assertIn("uint16_t _gm_write_value = (uint16_t)(rhs)", out)
        self.assertTrue(out.endswith("_gm_write_value; })"))

    def test_x87_80_emitters_preserve_ten_byte_width_and_single_evaluation(self):
        read = read_x87_80_expr("next_ea()", "memory")
        write = write_x87_80_stmt("next_ea()", "next_value()", "memory")
        for out in (read, write):
            self.assertEqual(out.count("next_ea()"), 1)
            self.assertIn("10u", out)
        self.assertEqual(write.count("next_value()"), 1)
        self.assertIn("fp_ld80(_gm_x87_read_raw)", read)
        self.assertIn("fp_st80(_gm_x87_write_raw", write)

    def test_xmm_blob_store_uses_exact_sixteen_bytes(self):
        access = Access("xmm_ea()", 16, "xmm_t", "memory")
        out = write_blob_stmt(access, "next_xmm()")
        self.assertEqual(out.count("xmm_ea()"), 1)
        self.assertEqual(out.count("next_xmm()"), 1)
        self.assertIn("&_gm_blob_write_value, 16u", out)

    def test_sse_blob_read_is_exact_sixteen_bytes(self):
        out = self.lifter._fmt_mem_blob_read("effective_address()", 16)
        self.assertIn("guest_read_bytes", out)
        self.assertIn("_gm_read_value", out)
        self.assertIn("16u", out)
        self.assertEqual(out.count("effective_address()"), 1)

    def test_sse_byte_span_read_uses_exact_requested_width(self):
        out = self.lifter._fmt_mem_bytes_read(
            "effective_address()", 8, "consume_bytes(_gm_bytes_read_data)"
        )
        self.assertIn("uint8_t _gm_bytes_read_data[8]", out)
        self.assertIn("8u", out)
        self.assertEqual(out.count("effective_address()"), 1)

    def test_sse_fill_is_checked(self):
        out = self.lifter._fmt_mem_fill("effective_address()", "0", "28")
        self.assertIn("guest_fill_bytes", out)
        self.assertIn("28", out)
        self.assertEqual(out.count("effective_address()"), 1)

    def test_generated_expressions_compile(self):
        clang = shutil.which("clang")
        if not clang:
            self.skipTest("clang is unavailable")
        read = read_expr(Access("va", 4, "uint32_t", "memory"))
        write = write_expr(Access("va", 4, "uint32_t", "memory"), "value")
        copy = copy_stmt("memory", "dst", "src", "length")
        fill = fill_stmt("memory", "dst", "byte", "length")
        x87_read = read_x87_80_expr("va", "memory")
        x87_write = write_x87_80_stmt("va", "value", "memory")
        xmm_write = write_blob_stmt(Access("va", 16, "xmm_t", "memory"), "xmm_value")
        xmm_read = read_expr(Access("va", 16, "xmm_t", "memory"))
        byte_read = read_bytes_expr("va", 8, "consume_bytes(_gm_bytes_read_data)", "memory")
        bulk_fill = fill_stmt("memory", "va", "0", "28")
        source = f"""
#include <stdint.h>
#include <stddef.h>
typedef struct guest_memory guest_memory;
typedef struct {{ uint8_t bytes[16]; }} xmm_t;
int guest_read_bytes(guest_memory *, uint64_t, void *, size_t);
int guest_write_bytes(guest_memory *, uint64_t, const void *, size_t);
int guest_copy_bytes(guest_memory *, uint64_t, uint64_t, size_t);
int guest_fill_bytes(guest_memory *, uint64_t, uint8_t, size_t);
__attribute__((noreturn)) void void_guest_memory_fault(uint64_t, size_t, int);
double fp_ld80(const uint8_t *);
void fp_st80(uint8_t *, double);\nvoid consume_bytes(const uint8_t *);
guest_memory *memory;
uint32_t test_read(uint32_t va) {{ return {read}; }}
uint32_t test_write(uint32_t va, uint32_t value) {{ return {write}; }}
double test_x87_read(uint32_t va) {{ return {x87_read}; }}
void test_x87_write(uint32_t va, double value) {{ {x87_write}; }}
void test_xmm_write(uint32_t va, xmm_t xmm_value) {{ {xmm_write}; }}\nxmm_t test_xmm_read(uint32_t va) {{ return {xmm_read}; }}\nvoid test_bytes_read(uint32_t va) {{ (void){byte_read}; }}\nvoid test_fill(uint32_t va) {{ {bulk_fill}; }}
void test_bulk(uint32_t dst, uint32_t src, uint8_t byte, size_t length) {{
    {copy};
    {fill};
}}
"""
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "generated_fixture.c"
            path.write_text(source)
            result = subprocess.run(
                [clang, "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                 "-fsyntax-only", str(path)],
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
