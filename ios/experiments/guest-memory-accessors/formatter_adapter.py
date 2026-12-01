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
