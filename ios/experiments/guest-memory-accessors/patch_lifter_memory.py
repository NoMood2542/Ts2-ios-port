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
    (
        '''                        val = self._fmt_mem_read(ops[0].mem, 4)
                        lines.append(f"fp_push(*(float*)&{val}); {comment}")
                    elif ops[0].size == 8:
                        addr = self._fmt_mem_addr(ops[0].mem)
                        lines.append(f"fp_push(*(double*)ADDR({addr})); {comment}")
                    else:
                        addr = self._fmt_mem_addr(ops[0].mem)
                        lines.append(f"fp_push(fp_ld80((const uint8_t*)ADDR({addr}))); {comment}")''',
        '''addr = self._fmt_mem_addr(ops[0].mem)
                        if ops[0].size == 4:
                            lines.append(f"{{ uint32_t _bits = {self._fmt_mem_read(ops[0].mem, 4)}; float _v; memcpy(&_v, &_bits, 4u); fp_push(_v); }} {comment}")
                        elif ops[0].size == 8:
                            lines.append(f"{{ uint64_t _bits = {self._fmt_mem_read(ops[0].mem, 8)}; double _v; memcpy(&_v, &_bits, 8u); fp_push(_v); }} {comment}")
                        else:
                            lines.append(self._fmt_mem_bytes_read(
                                ops[0].mem, 10,
                                "fp_push(fp_ld80(_gm_bytes_read_data))"
                            ) + f" {comment}")''',
    ),
    (
        'lines.append(f"fp_push((double)(int16_t)MEM16({addr})); {comment}")',
        'lines.append(f"fp_push((double)(int16_t){self._fmt_mem_read(ops[0].mem, 2)}); {comment}")',
    ),
    (
        'lines.append(f"fp_push((double)(int32_t)MEM32({addr})); {comment}")',
        'lines.append(f"fp_push((double)(int32_t){self._fmt_mem_read(ops[0].mem, 4)}); {comment}")',
    ),
    (
        'lines.append(f"fp_push_i64((int64_t)MEM64({addr})); {comment}")',
        'lines.append(f"fp_push_i64((int64_t){self._fmt_mem_read(ops[0].mem, 8)}); {comment}")',
    ),
    (
        'lines.append(f"{{ float _v = (float)fp_pop(); *(float*)ADDR({addr}) = _v; }} {comment}")',
        'lines.append(f"{{ float _v = (float)fp_pop(); uint32_t _bits; memcpy(&_bits, &_v, 4u); {self._fmt_mem_write(ops[0].mem, 4, \'_bits\')}; }} {comment}")',
    ),
    (
        'lines.append(f"{{ double _v = fp_pop(); *(double*)ADDR({addr}) = _v; }} {comment}")',
        'lines.append(f"{{ double _v = fp_pop(); uint64_t _bits; memcpy(&_bits, &_v, 8u); {self._fmt_mem_write(ops[0].mem, 8, \'_bits\')}; }} {comment}")',
    ),
    (
        'lines.append(f"fp_st80((uint8_t*)ADDR({addr}), fp_pop()); {comment}")',
        'lines.append(self._fmt_mem_bytes_write(ops[0].mem, 10, "fp_st80(_gm_bytes_write_data, fp_pop())") + f" {comment}")',
    ),
    (
        'lines.append(f"{{ float _v = (float)_st[0]; *(float*)ADDR({addr}) = _v; }} {comment}")',
        'lines.append(f"{{ float _v = (float)_st[0]; uint32_t _bits; memcpy(&_bits, &_v, 4u); {self._fmt_mem_write(ops[0].mem, 4, \'_bits\')}; }} {comment}")',
    ),
    (
        'lines.append(f"*(double*)ADDR({addr}) = _st[0]; {comment}")',
        'lines.append(f"{{ double _v = _st[0]; uint64_t _bits; memcpy(&_bits, &_v, 8u); {self._fmt_mem_write(ops[0].mem, 8, \'_bits\')}; }} {comment}")',
    ),
    (
        'lines.append(f"MEM16({addr}) = (int16_t)fp_to_int({src}); {comment}")',
        'lines.append(f"{self._fmt_mem_write(ops[0].mem, 2, f\'(int16_t)fp_to_int({src})\')}; {comment}")',
    ),
    (
        'lines.append(f"MEM32({addr}) = (uint32_t)(int32_t)fp_to_int({src}); {comment}")',
        'lines.append(f"{self._fmt_mem_write(ops[0].mem, 4, f\'(uint32_t)(int32_t)fp_to_int({src})\')}; {comment}")',
    ),
    (
        'f"MEM64({addr}) = (uint64_t)_q; }} {comment}")',
        'f"{self._fmt_mem_write(ops[0].mem, 8, \'(uint64_t)_q\')}; }} {comment}")',
    ),
    (
        'src = (f"(double)(int16_t)MEM16({addr})" if ops[0].size == 2\n'
        '                       else f"(double)(int32_t)MEM32({addr})")',
        'src = (f"(double)(int16_t){self._fmt_mem_read(ops[0].mem, 2)}" if ops[0].size == 2\n'
        '                       else f"(double)(int32_t){self._fmt_mem_read(ops[0].mem, 4)}")',
    ),
    (
        'lines.append(f"MEM16({addr}) = (uint16_t){sw}; {comment}")',
        'lines.append(f"{self._fmt_mem_write(ops[0].mem, 2, f\'(uint16_t){sw}\')}; {comment}")',
    ),
    (
        'lines.append(f"SET_LO8(eax, MEM8(ebx + LO8(eax))); {comment}")',
        'lines.append(f"SET_LO8(eax, RECOMP_GUEST_READ8(ebx + LO8(eax))); {comment}")',
    ),
    (
        'lines.extend(self._computed_jump(\n                        f"MEM32({self._fmt_mem_addr(ops[0].mem)})", comment))',
        'lines.extend(self._computed_jump(\n                        self._fmt_mem_read(ops[0].mem, 4), comment))',
    ),
    (
        'lines.append(f"recomp_set_seg({DOS_SEG_IDX[seg]}, MEM16({addr} + 4)); "',
        'lines.append(f"recomp_set_seg({DOS_SEG_IDX[seg]}, {self._fmt_mem_read(ops[1].mem, 2)}); "',
    ),
    (
        'f"{self._fmt_write(ops[0], f\'MEM32({addr})\')}; {comment}")',
        'f"{self._fmt_write(ops[0], self._fmt_mem_read(ops[1].mem, 4))}; {comment}")',
    ),
    (
        'f"_seg_{m[1:]} = MEM16({addr} + 4); {comment}")',
        'f"_seg_{m[1:]} = {self._fmt_mem_read(ops[1].mem, 2)}; {comment}")',
    ),
    (
        'lines.append(f"MEM16({addr}) = _fpu_cw; {comment}")',
        'lines.append(f"{self._fmt_mem_write(ops[0].mem, 2, \'_fpu_cw\')}; {comment}")',
    ),
    (
        'lines.append(f"_fpu_cw = MEM16({addr}); {comment}")',
        'lines.append(f"_fpu_cw = {self._fmt_mem_read(ops[0].mem, 2)}; {comment}")',
    ),
)


EXTRA_REPLACEMENTS = (
    ('expr = f"MEM32(0x{site:08X}u)"', 'expr = f"RECOMP_GUEST_READ32(0x{site:08X}u)"'),
    ('a = f"MEM32({addr})"', 'a = f"RECOMP_GUEST_READ32({addr})"'),
    ('write = lambda v: f"MEM32({addr}) = {v}"',
     'write = lambda v: f"RECOMP_GUEST_WRITE32({addr}, {v})"'),
    ('lines.append(f"RECOMP_ICALL(MEM32({addr})); {comment}")',
     'lines.append(f"RECOMP_ICALL(RECOMP_GUEST_READ32({addr})); {comment}")'),
    ('lines.append(f"PUSH32(esp, _seg_cs); RECOMP_ICALL(MEM32({addr})); {comment}")',
     'lines.append(f"PUSH32(esp, _seg_cs); RECOMP_ICALL(RECOMP_GUEST_READ32({addr})); {comment}")'),
    ('if (MEM32(esp) != RECOMP_RETADDR) {{ uint32_t _rt = MEM32(esp); esp += 4;',
     'if (RECOMP_GUEST_READ32(esp) != RECOMP_RETADDR) {{ uint32_t _rt = RECOMP_GUEST_READ32(esp); esp += 4;'),
    ('f"MEM32({self._fmt_mem_addr(ops[0].mem)})"',
     'f"RECOMP_GUEST_READ32({self._fmt_mem_addr(ops[0].mem)})"'),
    ('''val = self._fmt_mem_read(ops[0].mem, 4)
                        lines.append(f"fp_push(*(float*)&{val}); {comment}")''',
     '''addr = self._fmt_mem_addr(ops[0].mem)
                        lines.append(f"{{ float _v; recomp_guest_read_bytes((uint32_t)({addr}), &_v, sizeof _v); fp_push(_v); }} {comment}")'''),
    ('lines.append(f"fp_push(*(double*)ADDR({addr})); {comment}")',
     'lines.append(f"{{ double _v; recomp_guest_read_bytes((uint32_t)({addr}), &_v, sizeof _v); fp_push(_v); }} {comment}")'),
    ('lines.append(f"fp_push(fp_ld80((const uint8_t*)ADDR({addr}))); {comment}")',
     'lines.append(f"{{ uint8_t _v[10]; recomp_guest_read_bytes((uint32_t)({addr}), _v, sizeof _v); fp_push(fp_ld80(_v)); }} {comment}")'),
    ('lines.append(f"fp_push((double)(int16_t)MEM16({addr})); {comment}")',
     'lines.append(f"fp_push((double)(int16_t)RECOMP_GUEST_READ16({addr})); {comment}")'),
    ('lines.append(f"fp_push((double)(int32_t)MEM32({addr})); {comment}")',
     'lines.append(f"fp_push((double)(int32_t)RECOMP_GUEST_READ32({addr})); {comment}")'),
    ('lines.append(f"fp_push_i64((int64_t)MEM64({addr})); {comment}")',
     'lines.append(f"fp_push_i64((int64_t)RECOMP_GUEST_READ64({addr})); {comment}")'),
    ('lines.append(f"{{ float _v = (float)fp_pop(); *(float*)ADDR({addr}) = _v; }} {comment}")',
     'lines.append(f"{{ float _v = (float)fp_pop(); recomp_guest_write_bytes((uint32_t)({addr}), &_v, sizeof _v); }} {comment}")'),
    ('lines.append(f"{{ double _v = fp_pop(); *(double*)ADDR({addr}) = _v; }} {comment}")',
     'lines.append(f"{{ double _v = fp_pop(); recomp_guest_write_bytes((uint32_t)({addr}), &_v, sizeof _v); }} {comment}")'),
    ('lines.append(f"fp_st80((uint8_t*)ADDR({addr}), fp_pop()); {comment}")',
     'lines.append(f"{{ uint8_t _v[10]; fp_st80(_v, fp_pop()); recomp_guest_write_bytes((uint32_t)({addr}), _v, sizeof _v); }} {comment}")'),
    ('lines.append(f"{{ float _v = (float)_st[0]; *(float*)ADDR({addr}) = _v; }} {comment}")',
     'lines.append(f"{{ float _v = (float)_st[0]; recomp_guest_write_bytes((uint32_t)({addr}), &_v, sizeof _v); }} {comment}")'),
    ('lines.append(f"*(double*)ADDR({addr}) = _st[0]; {comment}")',
     'lines.append(f"{{ double _v = _st[0]; recomp_guest_write_bytes((uint32_t)({addr}), &_v, sizeof _v); }} {comment}")'),
    ('lines.append(f"MEM16({addr}) = (int16_t)fp_to_int({src}); {comment}")',
     'lines.append(f"RECOMP_GUEST_WRITE16({addr}, (int16_t)fp_to_int({src})); {comment}")'),
    ('lines.append(f"MEM32({addr}) = (uint32_t)(int32_t)fp_to_int({src}); {comment}")',
     'lines.append(f"RECOMP_GUEST_WRITE32({addr}, (uint32_t)(int32_t)fp_to_int({src})); {comment}")'),
    ('f"MEM64({addr}) = (uint64_t)_q; }} {comment}"',
     'f"(void)RECOMP_GUEST_WRITE64({addr}, (uint64_t)_q); }} {comment}"'),
    ('src = (f"(double)(int16_t)MEM16({addr})" if ops[0].size == 2',
     'src = (f"(double)(int16_t)RECOMP_GUEST_READ16({addr})" if ops[0].size == 2'),
    ('else f"(double)(int32_t)MEM32({addr})")',
     'else f"(double)(int32_t)RECOMP_GUEST_READ32({addr})")'),
    ('lines.append(f"MEM16({addr}) = (uint16_t){sw}; {comment}")',
     'lines.append(f"RECOMP_GUEST_WRITE16({addr}, (uint16_t){sw}); {comment}")'),
    ('lines.append(f"SET_LO8(eax, MEM8(ebx + LO8(eax))); {comment}")',
     'lines.append(f"SET_LO8(eax, RECOMP_GUEST_READ8(ebx + LO8(eax))); {comment}")'),
    ('f"recomp_set_seg({DOS_SEG_IDX[seg]}, MEM16({addr} + 4)); "',
     'f"recomp_set_seg({DOS_SEG_IDX[seg]}, RECOMP_GUEST_READ16({addr} + 4)); "'),
    ('''f"{self._fmt_write(ops[0], f'MEM32({addr})')}; {comment}"''',
     '''f"{self._fmt_write(ops[0], f'RECOMP_GUEST_READ32({addr})')}; {comment}"'''),
    ('''f"{self._fmt_write(ops[0], f'MEM32({addr})')}; "''',
     '''f"{self._fmt_write(ops[0], f'RECOMP_GUEST_READ32({addr})')}; "'''),
    ('f"_seg_{m[1:]} = MEM16({addr} + 4); {comment}"',
     'f"_seg_{m[1:]} = RECOMP_GUEST_READ16({addr} + 4); {comment}"'),
    ('lines.append(f"MEM16({addr}) = _fpu_cw; {comment}")',
     'lines.append(f"RECOMP_GUEST_WRITE16({addr}, _fpu_cw); {comment}")'),
    ('lines.append(f"_fpu_cw = MEM16({addr}); {comment}")',
     'lines.append(f"_fpu_cw = RECOMP_GUEST_READ16({addr}); {comment}")'),
    ('return f"(double)*(float*)ADDR({addr})"',
     'return f"({{ float _v; recomp_guest_read_bytes((uint32_t)({addr}), &_v, sizeof _v); (double)_v; }})"'),
    ('return f"*(double*)ADDR({addr})"',
     'return f"({{ double _v; recomp_guest_read_bytes((uint32_t)({addr}), &_v, sizeof _v); _v; }})"'),
    ('return f"(double)MEM32({addr})"',
     'return f"(double)RECOMP_GUEST_READ32({addr})"'),
)


def patch_lifter_source(source: str) -> str:
    result = source
    for old, new in EXTRA_REPLACEMENTS:
        count = result.count(old)
        if count != 1:
            raise ValueError(
                f"expected exactly one extended lifter memory anchor, found {count}: {old[:100]!r}"
            )
        result = result.replace(old, new, 1)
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
