"""Experimental C emitters for checked guest-memory accesses.

This module is deliberately not wired into the upstream lifter. It explores
statement/expression forms needed to replace direct MEM* lvalues without
silently changing x86 access width or evaluation order.
"""

from dataclasses import dataclass

WIDTHS = {
    1: "uint8_t",
    2: "uint16_t",
    4: "uint32_t",
    8: "uint64_t",
    10: "guest_u80",
    16: "guest_u128",
}


@dataclass(frozen=True)
class Access:
    address: str
    width: int
    c_type: str
    memory: str = "g_guest_memory"

    def __post_init__(self):
        if self.width not in WIDTHS:
            raise ValueError(f"unsupported guest access width: {self.width}")
        if not self.address.strip() or not self.memory.strip():
            raise ValueError("address and memory expressions must be non-empty")
        if not self.c_type.strip():
            raise ValueError("C value type must be non-empty")


def _check_temp(temp: str) -> None:
    if not temp.isidentifier():
        raise ValueError("temporary must be a C identifier")


def read_expr(access: Access, temp: str = "_gm_read") -> str:
    """Emit a GNU/Clang statement-expression read with one address evaluation.

    void_guest_memory_fault is required to be non-returning. The unreachable
    marker makes the failure contract explicit to the compiler as well.
    """
    _check_temp(temp)
    return (
        f"({{ uint32_t {temp}_va = (uint32_t)({access.address}); "
        f"{access.c_type} {temp}_value; "
        f"if (!guest_read_bytes({access.memory}, {temp}_va, "
        f"&{temp}_value, {access.width}u)) {{ "
        f"void_guest_memory_fault({temp}_va, {access.width}u, 0); "
        f"__builtin_unreachable(); }} "
        f"{temp}_value; }})"
    )


def write_expr(access: Access, value: str, temp: str = "_gm_write") -> str:
    """Emit an assignment-compatible checked write expression.

    The address and RHS are evaluated once; the expression yields the value
    stored, as a C assignment expression does.
    """
    _check_temp(temp)
    if not value.strip():
        raise ValueError("value expression must be non-empty")
    return (
        f"({{ uint32_t {temp}_va = (uint32_t)({access.address}); "
        f"{access.c_type} {temp}_value = ({access.c_type})({value}); "
        f"if (!guest_write_bytes({access.memory}, {temp}_va, "
        f"&{temp}_value, {access.width}u)) {{ "
        f"void_guest_memory_fault({temp}_va, {access.width}u, 1); "
        f"__builtin_unreachable(); }} "
        f"{temp}_value; }})"
    )


def write_stmt(access: Access, value: str, temp: str = "_gm_write") -> str:
    """Statement form retained for instruction paths that require a statement."""
    return f"(void){write_expr(access, value, temp)};"


def copy_stmt(memory: str, destination: str, source: str, length: str,
              temp: str = "_gm_copy") -> str:
    """Emit a checked bulk copy; runtime must define overlap semantics."""
    _check_temp(temp)
    if not all(x.strip() for x in (memory, destination, source, length)):
        raise ValueError("copy arguments must be non-empty")
    return (
        f"do {{ uint32_t {temp}_dst = (uint32_t)({destination}); "
        f"uint32_t {temp}_src = (uint32_t)({source}); "
        f"size_t {temp}_len = (size_t)({length}); "
        f"if (!guest_copy_bytes({memory}, {temp}_dst, {temp}_src, {temp}_len)) {{ "
        f"void_guest_memory_fault({temp}_dst, {temp}_len, 1); "
        f"__builtin_unreachable(); }} }} while (0)"
    )


def fill_stmt(memory: str, destination: str, byte_value: str, length: str,
              temp: str = "_gm_fill") -> str:
    """Emit a checked bulk fill with single-evaluation arguments."""
    _check_temp(temp)
    if not all(x.strip() for x in (memory, destination, byte_value, length)):
        raise ValueError("fill arguments must be non-empty")
    return (
        f"do {{ uint32_t {temp}_dst = (uint32_t)({destination}); "
        f"uint8_t {temp}_byte = (uint8_t)({byte_value}); "
        f"size_t {temp}_len = (size_t)({length}); "
        f"if (!guest_fill_bytes({memory}, {temp}_dst, {temp}_byte, {temp}_len)) {{ "
        f"void_guest_memory_fault({temp}_dst, {temp}_len, 1); "
        f"__builtin_unreachable(); }} }} while (0)"
    )
def read_x87_80_expr(address: str, memory: str = "g_guest_memory",
                     temp: str = "_gm_x87_read") -> str:
    """Emit a checked 10-byte x87 extended load converted by fp_ld80()."""
    _check_temp(temp)
    if not address.strip() or not memory.strip():
        raise ValueError("address and memory expressions must be non-empty")
    return (
        f"({{ uint32_t {temp}_va = (uint32_t)({address}); "
        f"uint8_t {temp}_raw[10]; "
        f"if (!guest_read_bytes({memory}, {temp}_va, {temp}_raw, 10u)) {{ "
        f"void_guest_memory_fault({temp}_va, 10u, 0); __builtin_unreachable(); }} "
        f"fp_ld80({temp}_raw); }})"
    )


def write_x87_80_stmt(address: str, value: str,
                      memory: str = "g_guest_memory",
                      temp: str = "_gm_x87_write") -> str:
    """Emit an x87 80-bit conversion into a local buffer and checked 10-byte store."""
    _check_temp(temp)
    if not address.strip() or not value.strip() or not memory.strip():
        raise ValueError("address, value and memory expressions must be non-empty")
    return (
        f"do {{ uint32_t {temp}_va = (uint32_t)({address}); "
        f"double {temp}_value = (double)({value}); "
        f"uint8_t {temp}_raw[10]; fp_st80({temp}_raw, {temp}_value); "
        f"if (!guest_write_bytes({memory}, {temp}_va, {temp}_raw, 10u)) {{ "
        f"void_guest_memory_fault({temp}_va, 10u, 1); __builtin_unreachable(); }} "
        f"}} while (0)"
    )
def write_blob_stmt(access: Access, value: str,
                    temp: str = "_gm_blob_write") -> str:
    """Emit a checked store for an aggregate value such as the 16-byte xmm_t."""
    _check_temp(temp)
    if not value.strip():
        raise ValueError("value expression must be non-empty")
    return (
        f"do {{ uint32_t {temp}_va = (uint32_t)({access.address}); "
        f"{access.c_type} {temp}_value = ({value}); "
        f"if (!guest_write_bytes({access.memory}, {temp}_va, "
        f"&{temp}_value, {access.width}u)) {{ "
        f"void_guest_memory_fault({temp}_va, {access.width}u, 1); "
        f"__builtin_unreachable(); }} }} while (0)"
    )
def read_bytes_expr(address: str, width: int, consumer: str,
                   memory: str = "g_guest_memory",
                   temp: str = "_gm_bytes_read") -> str:
    """Read a fixed-size guest byte span, then evaluate a consumer expression.

    Intended for SSE conversion helpers that consume a byte pointer. Width is
    explicit and bounded; this does not silently turn a short read into 16B.
    """
    _check_temp(temp)
    if width not in (1, 2, 4, 8, 10, 16):
        raise ValueError(f"unsupported guest byte-span width: {width}")
    if not address.strip() or not memory.strip() or not consumer.strip():
        raise ValueError("address, memory and consumer must be non-empty")
    return (
        f"({{ uint32_t {temp}_va = (uint32_t)({address}); "
        f"uint8_t {temp}_data[{width}]; "
        f"if (!guest_read_bytes({memory}, {temp}_va, {temp}_data, {width}u)) {{ "
        f"void_guest_memory_fault({temp}_va, {width}u, 0); __builtin_unreachable(); }} "
        f"({consumer}); }})"
    )
