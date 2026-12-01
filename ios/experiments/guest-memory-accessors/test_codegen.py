import unittest

from ios_memory_codegen import Access, copy_stmt, fill_stmt, read_expr, write_stmt


class CodegenTests(unittest.TestCase):
    def test_scalar_reads_preserve_exact_width(self):
        for width, c_type in ((1, "uint8_t"), (2, "uint16_t"),
                              (4, "uint32_t"), (8, "uint64_t")):
            with self.subTest(width=width):
                out = read_expr(Access("effective_address()", width, c_type))
                self.assertIn(f"&_gm_read_value, {width}u", out)
                self.assertEqual(out.count("effective_address()"), 1)

    def test_simd_and_x87_widths_are_not_truncated(self):
        simd = read_expr(Access("ea", 16, "guest_u128"))
        x87 = write_stmt(Access("ea", 10, "guest_u80"), "source_value()")
        self.assertIn("&_gm_read_value, 16u", simd)
        self.assertIn("&_gm_write_value, 10u", x87)
        self.assertEqual(x87.count("source_value()"), 1)

    def test_store_evaluates_address_and_value_once(self):
        out = write_stmt(Access("next_ea()", 4, "uint32_t"), "next_value()")
        self.assertEqual(out.count("next_ea()"), 1)
        self.assertEqual(out.count("next_value()"), 1)
        self.assertIn("guest_write_bytes", out)

    def test_bulk_paths_keep_length_expression_once(self):
        cp = copy_stmt("g_guest_memory", "dst()", "src()", "count()")
        fill = fill_stmt("g_guest_memory", "dst()", "colour()", "count()")
        for out in (cp, fill):
            self.assertIn("guest_", out)
            self.assertEqual(out.count("count()"), 1)
            self.assertIn("size_t _gm_", out)

    def test_rejects_unknown_width_and_bad_temp(self):
        with self.assertRaises(ValueError):
            Access("ea", 3, "uint32_t")
        with self.assertRaises(ValueError):
            read_expr(Access("ea", 4, "uint32_t"), "not a C identifier")


if __name__ == "__main__":
    unittest.main()
