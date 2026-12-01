"""Guarded checked-memory rewrites for the pinned pcrecomp x86 lifter."""

REPLACEMENTS = (
    (
        'lines.append(f"POP32(esp, {self._fmt_read(ops[0])}); {comment}")',
        'lines.append(f"{self._fmt_write(ops[0], \'POP32_VAL(esp)\')}; {comment}")',
    ),
    (
        'f" if (_df > 0) {{ memmove((void*)ADDR(edi),"',
        'f" if (_df > 0) {{ recomp_guest_copy_bytes(edi, esi, _b);"',
    ),
    (
        'f" (void*)ADDR(esi), _b); esi += _b; edi += _b; }}"',
        'f" esi += _b; edi += _b; }}"',
    ),
    (
        'f" else {{ memmove((void*)ADDR(edi - _b + {esz}u),"',
        'f" else {{ recomp_guest_copy_bytes(edi - _b + {esz}u, esi - _b + {esz}u, _b);"',
    ),
    (
        'f" (void*)ADDR(esi - _b + {esz}u), _b);"',
        'f""',
    ),
    (
        '''fill = {1: "memset((void*)ADDR(%s), LO8(eax), _n)",
                            2: "MEMSET16((void*)ADDR(%s), (uint16_t)LO16(eax), _n)",
                            4: "MEMSET32((void*)ADDR(%s), eax, _n)"}[esz]''',
        '''fill = {1: "recomp_guest_fill_repeat((uint32_t)(%s), LO8(eax), 1u, _n)",
                            2: "recomp_guest_fill_repeat((uint32_t)(%s), LO16(eax), 2u, _n)",
                            4: "recomp_guest_fill_repeat((uint32_t)(%s), eax, 4u, _n)"}[esz]''',
    ),
    ("MEM8(edi) = MEM8(esi);", "RECOMP_GUEST_WRITE8(edi, RECOMP_GUEST_READ8(esi));"),
    ("MEM16(edi) = MEM16(esi);", "RECOMP_GUEST_WRITE16(edi, RECOMP_GUEST_READ16(esi));"),
    ("MEM32(edi) = MEM32(esi);", "RECOMP_GUEST_WRITE32(edi, RECOMP_GUEST_READ32(esi));"),
    ("MEM8(edi) = LO8(eax);", "RECOMP_GUEST_WRITE8(edi, LO8(eax));"),
    ("MEM16(edi) = (uint16_t)LO16(eax);", "RECOMP_GUEST_WRITE16(edi, (uint16_t)LO16(eax));"),
    ("MEM32(edi) = eax;", "RECOMP_GUEST_WRITE32(edi, eax);"),
    ("SET_LO8(eax, MEM8(esi));", "SET_LO8(eax, RECOMP_GUEST_READ8(esi));"),
    ("SET_LO16(eax, MEM16(esi));", "SET_LO16(eax, RECOMP_GUEST_READ16(esi));"),
    ("eax = MEM32(esi);", "eax = RECOMP_GUEST_READ32(esi);"),
    ("mem = {1: 'MEM8', 2: 'MEM16', 4: 'MEM32'}[size]",
     "mem = {1: 'RECOMP_GUEST_READ8', 2: 'RECOMP_GUEST_READ16', 4: 'RECOMP_GUEST_READ32'}[size]"),
    ("_flag_b = MEM32(edi);", "_flag_b = RECOMP_GUEST_READ32(edi);"),
)


def patch_lifter_source(source: str) -> str:
    result = source
    for old, new in REPLACEMENTS:
        count = result.count(old)
        if count != 1:
            raise ValueError(
                f"expected exactly one lifter memory patch anchor, found {count}: {old[:100]!r}"
            )
        result = result.replace(old, new, 1)
    for token in ("memmove((void*)ADDR(", "memset((void*)ADDR(",
                  "MEMSET16((void*)ADDR(", "MEMSET32((void*)ADDR("):
        if token in result:
            raise ValueError(f"unpatched string/bulk memory path remains: {token}")
    return result
