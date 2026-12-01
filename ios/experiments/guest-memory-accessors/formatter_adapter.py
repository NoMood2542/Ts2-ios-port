"""Adapter preserving the pinned lifter's _fmt_mem_read/_fmt_mem_write contract.

The upstream formatter expects an rvalue expression for reads and an
assignment expression for writes. The checked write therefore uses a
Clang/GNU statement-expression and yields the stored value, matching C
assignment-expression behavior closely enough for this isolated experiment.
"""

from ios_memory_codegen import Access, read_expr, write_expr

_C_TYPES = {
    1: "uint8_t",
    2: "uint16_t",
    4: "uint32_t",
    8: "uint64_t",
}


class CheckedMemoryFormatter:
    """Mixin for a lifter that already implements _fmt_mem_addr()."""

    guest_memory_expr = "g_guest_memory"

    def _fmt_mem_read(self, mem, size: int) -> str:
        if size not in _C_TYPES:
            raise ValueError(
                f"checked formatter refuses unsupported operand width: {size}"
            )
        address = self._fmt_mem_addr(mem)
        return read_expr(
            Access(address, size, _C_TYPES[size], self.guest_memory_expr)
        )

    def _fmt_mem_write(self, mem, size: int, value: str) -> str:
        if size not in _C_TYPES:
            raise ValueError(
                f"checked formatter refuses unsupported operand width: {size}"
            )
        address = self._fmt_mem_addr(mem)
        return write_expr(
            Access(address, size, _C_TYPES[size], self.guest_memory_expr),
            value,
        )
    # The pinned vendor has separate MMX helpers that bypass _fmt_mem_read
    # and _fmt_mem_write. These overrides route their memory operands back
    # through the checked formatter while retaining register behavior.
    operand_reg_type = 1
    operand_mem_type = 3
    mmx_register_map = {}

    def _mm_read(self, op) -> str:
        if op.type == self.operand_reg_type and op.reg in self.mmx_register_map:
            return f"_mm[{self.mmx_register_map[op.reg]}]"
        if op.type == self.operand_mem_type:
            return self._fmt_mem_read(op.mem, 8)
        return f"(uint64_t)({self._fmt_read(op)})"

    def _mm_write(self, op, value: str) -> str:
        if op.type == self.operand_reg_type and op.reg in self.mmx_register_map:
            return f"_mm[{self.mmx_register_map[op.reg]}] = {value}"
        if op.type == self.operand_mem_type:
            return self._fmt_mem_write(op.mem, 8, value)
        return self._fmt_write(op, f"(uint32_t)({value})")
