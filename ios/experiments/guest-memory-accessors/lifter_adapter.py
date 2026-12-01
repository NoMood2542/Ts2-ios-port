"""Experimental adapter for the pinned pcrecomp Lifter memory formatters.

This deliberately emits an explicit checked-access ABI. It is not production
runtime integration: the corresponding C ABI must be implemented and tested
against the actual guest-memory runtime before use in a game build.
"""

def install_checked_memory_adapter(lifter_class):
    required = ("_fmt_mem_addr", "_fmt_mem_read", "_fmt_mem_write",
                "_mm_read", "_mm_write")
    missing = [name for name in required if not hasattr(lifter_class, name)]
    if missing:
        raise TypeError("pinned Lifter contract changed; missing: " + ", ".join(missing))

    original_read = lifter_class._fmt_mem_read
    original_write = lifter_class._fmt_mem_write
    original_mm_read = lifter_class._mm_read
    original_mm_write = lifter_class._mm_write

    def checked_read(self, mem, size):
        address = self._fmt_mem_addr(mem)
        if size not in (1, 2, 4, 8):
            raise ValueError(f"unsupported checked scalar read width: {size}")
        return f"RECOMP_GUEST_READ{size * 8}({address})"

    def checked_write(self, mem, size, value):
        address = self._fmt_mem_addr(mem)
        if size not in (1, 2, 4, 8):
            raise ValueError(f"unsupported checked scalar write width: {size}")
        return f"RECOMP_GUEST_WRITE{size * 8}({address}, {value})"

    def checked_mm_read(self, op):
        if getattr(op, "type", None) == 3:  # X86_OP_MEM
            return checked_read(self, op.mem, 8)
        return original_mm_read(self, op)

    def checked_mm_write(self, op, value):
        if getattr(op, "type", None) == 3:  # X86_OP_MEM
            return checked_write(self, op.mem, 8, value)
        return original_mm_write(self, op, value)

    lifter_class._fmt_mem_read = checked_read
    lifter_class._fmt_mem_write = checked_write
    lifter_class._mm_read = checked_mm_read
    lifter_class._mm_write = checked_mm_write
    return {
        "original_read": original_read,
        "original_write": original_write,
        "original_mm_read": original_mm_read,
        "original_mm_write": original_mm_write,
    }
