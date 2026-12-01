"""Guarded source adapter for the pinned tools/sse_ext.py memory paths.

This edits only an ephemeral copy in CI. It never modifies the upstream repo.
"""

from pathlib import Path

REPLACEMENTS = (
    (
        'return f"_xmm[{i}]" if i is not None else f"xmm_ld({addr(op)})"',
        'return f"_xmm[{i}]" if i is not None else L._fmt_mem_blob_read(op.mem, 16)',
    ),
    (
        '''return one(f"{{ uint8_t _b[16]; memcpy(_b, (const void *)ADDR({addr(s)}), {width}); "
                       f"_xmm[{di}] = xmm_{m[:6]}(_b, {frm}, {to}); }}")''',
        '''return one(L._fmt_mem_bytes_read(
                s.mem, width,
                f"_xmm[{di}] = xmm_{m[:6]}(_gm_bytes_read_data, {frm}, {to})"
            ))''',
    ),

    (
        'return one(f"_fpu_cw = MEM16({addr(d)});")',
        'return one(f"_fpu_cw = {L._fmt_mem_read(d.mem, 2)};")',
    ),
    (
        '''return one(f"{{ uint32_t _e = {a}; memset((void *)ADDR(_e), 0, 28); MEM16(_e) = _fpu_cw; "
                   f"MEM16(_e + 4) = (uint16_t)((_fp_top & 7) << 11); MEM16(_e + 8) = 0xFFFFu; }}")''',
        '''return one(f"{{ uint32_t _e = {addr(d)}; "
                   f"{L._fmt_mem_fill_at('_e', '0', '28')}; "
                   f"{L._fmt_mem_write_at('_e', 2, '_fpu_cw')} "
                   f"{L._fmt_mem_write_at('(_e + 4u)', 2, '(uint16_t)((_fp_top & 7) << 11)')} "
                   f"{L._fmt_mem_write_at('(_e + 8u)', 2, '0xFFFFu')} }}")''',
    ),
    (
        'return one(f"MEM{bits}({addr(d)}) = (uint{bits}_t)sx_fisttp(fp_pop(), {bits});")',
        'return one(f"{L._fmt_mem_write(d.mem, bits // 8, \'(uint\' + str(bits) + \'_t)sx_fisttp(fp_pop(), \' + str(bits) + \')\')};")',
    ),
    (
        'return one(f"{{ uint64_t _v = MEM64({addr(s)}); _xmm[{di}].u64[0] = _v; _xmm[{di}].u64[1] = _v; }}")',
        'return one(f"{{ uint64_t _v = {L._fmt_mem_read(s.mem, 8)}; _xmm[{di}].u64[0] = _v; _xmm[{di}].u64[1] = _v; }}")',
    ),
    (
        'return one(f"MEM8({addr(d)}) = (uint8_t){value};")',
        'return one(f"{L._fmt_mem_write(d.mem, 1, \'(uint8_t)\' + value)};")',
    ),
    (
        'src = f"MEM8({addr(s)})" if (s.type == X86_OP_MEM and m == \'pinsrb\') else L._fmt_read(s)',
        'src = L._fmt_mem_read(s.mem, 1) if (s.type == X86_OP_MEM and m == \'pinsrb\') else L._fmt_read(s)',
    ),
    (
        'src = f"MEM16({addr(s)})" if s.type == X86_OP_MEM else L._fmt_read(s)',
        'src = L._fmt_mem_read(s.mem, 2) if s.type == X86_OP_MEM else L._fmt_read(s)',
    ),
)


def patch_sse_source(source: str) -> str:
    """Apply exact one-time replacements; fail closed if upstream drifted."""
    result = source
    for old, new in REPLACEMENTS:
        count = result.count(old)
        if count != 1:
            raise ValueError(
                f"expected exactly one SSE patch anchor, found {count}: {old[:90]!r}"
            )
        result = result.replace(old, new, 1)
    if "xmm_ld({addr(op)})" in result:
        raise ValueError("raw xmm_ld memory operand path remains")
    if "memcpy(_b, (const void *)ADDR(" in result:
        raise ValueError("raw PMOV memory copy path remains")
    for token in ("MEM8(", "MEM16(", "MEM32(", "MEM64(", "memset((void *)ADDR("):
        if token in result:
            raise ValueError(f"unadapted direct guest-memory path remains: {token}")
    return result


def patch_file(source_path: Path, output_path: Path) -> None:
    original = source_path.read_text(encoding="utf-8")
    patched = patch_sse_source(original)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(patched, encoding="utf-8")
