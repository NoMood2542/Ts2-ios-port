"""Adapter preserving the pinned lifter's _fmt_mem_read/_fmt_mem_write contract.

The upstream formatter expects an rvalue expression for reads and an
assignment expression for writes. The checked write therefore uses a
Clang/GNU statement-expression and yields the stored value, matching C
assignment-expression behavior closely enough for this isolated experiment.
"""

from ios_memory_codegen import (Access, read_expr, write_expr, write_blob_stmt, write_stmt,
                                read_bytes_expr, fill_stmt)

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

    def _fmt_mem_blob_read(self, mem, size: int, c_type: str = "xmm_t") -> str:
        """Checked aggregate read, e.g. the full 16-byte XMM memory operand."""
        if size not in (10, 16):
            raise ValueError(f"unsupported aggregate operand width: {size}")
        return read_expr(
            Access(self._fmt_mem_addr(mem), size, c_type, self.guest_memory_expr)
        )

    def _fmt_mem_blob_write(self, mem, size: int, c_type: str, value: str) -> str:
        """Checked aggregate write with a statement form suitable for SSE emitters."""
        if size not in (10, 16):
            raise ValueError(f"unsupported aggregate operand width: {size}")
        return write_blob_stmt(
            Access(self._fmt_mem_addr(mem), size, c_type, self.guest_memory_expr),
            value,
        )

    def _fmt_mem_bytes_read(self, mem, size: int, consumer: str) -> str:
        """Checked fixed-size byte read for SSE helpers that consume uint8_t *."""
        return read_bytes_expr(
            self._fmt_mem_addr(mem), size, consumer, self.guest_memory_expr
        )

    def _fmt_mem_fill(self, mem, byte_value: str, size: str) -> str:
        """Checked guest-memory fill; mem is a decoded memory operand."""
        return fill_stmt(
            self.guest_memory_expr, self._fmt_mem_addr(mem), byte_value, size
        )

    def _fmt_mem_read_at(self, address: str, size: int) -> str:
        if size not in _C_TYPES:
            raise ValueError(f"unsupported scalar operand width: {size}")
        return read_expr(
            Access(address, size, _C_TYPES[size], self.guest_memory_expr)
        )

    def _fmt_mem_write_at(self, address: str, size: int, value: str) -> str:
        if size not in _C_TYPES:
            raise ValueError(f"unsupported scalar operand width: {size}")
        return write_stmt(
            Access(address, size, _C_TYPES[size], self.guest_memory_expr), value
        )

    def _fmt_mem_fill_at(self, address: str, byte_value: str, size: str) -> str:
        return fill_stmt(self.guest_memory_expr, address, byte_value, size)
