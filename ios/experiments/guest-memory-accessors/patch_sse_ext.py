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
    return result


def patch_file(source_path: Path, output_path: Path) -> None:
    original = source_path.read_text(encoding="utf-8")
    patched = patch_sse_source(original)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(patched, encoding="utf-8")
