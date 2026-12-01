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
    original_fpu_src = lifter_class._fmt_fpu_src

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

    def checked_blob_read(self, mem, size):
        if size <= 0 or size > 16:
            raise ValueError(f"unsupported checked blob read width: {size}")
        address = self._fmt_mem_addr(mem)
        return (
            f"({{ xmm_t _gm_blob_value; "
            f"recomp_guest_read_bytes((uint32_t)({address}), &_gm_blob_value, {size}u); "
            f"_gm_blob_value; }})"
        )

    def checked_blob_write(self, mem, size, value):
        if size <= 0 or size > 16:
            raise ValueError(f"unsupported checked blob write width: {size}")
        address = self._fmt_mem_addr(mem)
        return (
            f"recomp_guest_write_bytes((uint32_t)({address}), "
            f"&({value}), {size}u)"
        )

    def checked_bytes_read(self, mem, size, consumer):
        if size <= 0 or size > 16:
            raise ValueError(f"unsupported checked byte read width: {size}")
        address = self._fmt_mem_addr(mem)
        return (
            f"({{ uint8_t _gm_bytes_read_data[16] = {{0}}; "
            f"recomp_guest_read_bytes((uint32_t)({address}), _gm_bytes_read_data, {size}u); "
            f"{consumer}; }}); "
        )

    def checked_bytes_write(self, mem, size, producer):
        if size <= 0 or size > 16:
            raise ValueError(f"unsupported checked byte write width: {size}")
        address = self._fmt_mem_addr(mem)
        return (
            f"{{ uint8_t _gm_bytes_write_data[16] = {{0}}; "
            f"{producer}; "
            f"recomp_guest_write_bytes((uint32_t)({address}), "
            f"_gm_bytes_write_data, {size}u); }}"
        )

    def checked_float_read(self, mem, size):
        address = self._fmt_mem_addr(mem)
        if size == 4:
            return (
                f"({{ float _gm_float_value; "
                f"recomp_guest_read_bytes((uint32_t)({address}), "
                "&_gm_float_value, sizeof _gm_float_value); "
                "(double)_gm_float_value; })"
            )
        if size == 8:
            return (
                f"({{ double _gm_float_value; "
                f"recomp_guest_read_bytes((uint32_t)({address}), "
                "&_gm_float_value, sizeof _gm_float_value); "
                "_gm_float_value; })"
            )
        raise ValueError(f"unsupported checked floating read width: {size}")

    def checked_fpu_src(self, ops):
        if not ops:
            return "_st[1]"
        op = ops[0] if len(ops) == 1 else ops[1]
        if getattr(op, "type", None) == 3:
            if op.size in (4, 8):
                return self._fmt_mem_float_read(op.mem, op.size)
            if op.size in (1, 2):
                return f"(double)RECOMP_GUEST_READ{op.size * 8}({self._fmt_mem_addr(op.mem)})"
            raise ValueError(f"unsupported checked FPU source width: {op.size}")
        return original_fpu_src(self, ops)

    def checked_bytes_write(self, mem, size, producer):
        if size <= 0 or size > 16:
            raise ValueError(f"unsupported checked byte write width: {size}")
        address = self._fmt_mem_addr(mem)
        return (
            f"({{ uint8_t _gm_bytes_write_data[16] = {{0}}; "
            f"{producer}; "
            f"recomp_guest_write_bytes((uint32_t)({address}), _gm_bytes_write_data, {size}u); }});"
        )

    def checked_fill_at(self, address, byte_value, size):
        size = int(size)
        if size < 0 or size > 0xFFFFFFFF:
            raise ValueError(f"unsupported checked fill width: {size}")
        return (
            f"recomp_guest_fill_bytes((uint32_t)({address}), "
            f"(uint8_t)({byte_value}), {size}u)"
        )

    def checked_write_at(self, address, size, value):
        if size not in (1, 2, 4, 8):
            raise ValueError(f"unsupported checked scalar write width: {size}")
        return f"RECOMP_GUEST_WRITE{size * 8}((uint32_t)({address}), {value});"

    lifter_class._fmt_mem_read = checked_read
    lifter_class._fmt_mem_blob_read = checked_blob_read
    lifter_class._fmt_mem_blob_write = checked_blob_write
    lifter_class._fmt_mem_bytes_read = checked_bytes_read
    lifter_class._fmt_mem_bytes_write = checked_bytes_write
    lifter_class._fmt_mem_bytes_write = checked_bytes_write
    lifter_class._fmt_mem_float_read = checked_float_read
    lifter_class._fmt_fpu_src = checked_fpu_src
    lifter_class._fmt_mem_fill_at = checked_fill_at
    lifter_class._fmt_mem_write_at = checked_write_at
    lifter_class._fmt_mem_write = checked_write
    lifter_class._mm_read = checked_mm_read
    lifter_class._mm_write = checked_mm_write
    return {
        "original_read": original_read,
        "original_write": original_write,
        "original_mm_read": original_mm_read,
        "original_mm_write": original_mm_write,
    }
