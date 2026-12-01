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
    ("val = self._fmt_mem_read(ops[0].mem, 4)", "val = self._fmt_mem_float_read(ops[0].mem, 4)"),
    ('lines.append(f"fp_push(*(float*)&{val}); {comment}")',
     'lines.append(f"fp_push({val}); {comment}")'),
    ('lines.append(f"fp_push(*(double*)ADDR({addr})); {comment}")',
     'lines.append(f"fp_push({self._fmt_mem_float_read(ops[0].mem, 8)}); {comment}")'),
    ('lines.append(f"fp_push(fp_ld80((const uint8_t*)ADDR({addr}))); {comment}")',
     'lines.append(self._fmt_mem_bytes_read(ops[0].mem, 10, "fp_push(fp_ld80(_gm_bytes_read_data))") + f" {comment}")'),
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
        'lines.append(f"{{ float _v = (float)fp_pop(); recomp_guest_write_bytes((uint32_t)({addr}), &_v, sizeof _v); }} {comment}")',
    ),
    (
        'lines.append(f"{{ double _v = fp_pop(); *(double*)ADDR({addr}) = _v; }} {comment}")',
        'lines.append(f"{{ double _v = fp_pop(); recomp_guest_write_bytes((uint32_t)({addr}), &_v, sizeof _v); }} {comment}")',
    ),
    (
        'lines.append(f"fp_st80((uint8_t*)ADDR({addr}), fp_pop()); {comment}")',
        'lines.append(self._fmt_mem_bytes_write(ops[0].mem, 10, "fp_st80(_gm_bytes_write_data, fp_pop())") + f" {comment}")',
    ),
    (
        'lines.append(f"{{ float _v = (float)_st[0]; *(float*)ADDR({addr}) = _v; }} {comment}")',
        'lines.append(f"{{ float _v = (float)_st[0]; recomp_guest_write_bytes((uint32_t)({addr}), &_v, sizeof _v); }} {comment}")',
    ),
    (
        'lines.append(f"*(double*)ADDR({addr}) = _st[0]; {comment}")',
        'lines.append(f"{{ double _v = _st[0]; recomp_guest_write_bytes((uint32_t)({addr}), &_v, sizeof _v); }} {comment}")',
    ),
    (
        'lines.append(f"MEM16({addr}) = (int16_t)fp_to_int({src}); {comment}")',
        '''value = f"(int16_t)fp_to_int({src})"
                        lines.append(f"{self._fmt_mem_write(ops[0].mem, 2, value)}; {comment}")''',
    ),
    (
        'lines.append(f"MEM32({addr}) = (uint32_t)(int32_t)fp_to_int({src}); {comment}")',
        '''value = f"(uint32_t)(int32_t)fp_to_int({src})"
                        lines.append(f"{self._fmt_mem_write(ops[0].mem, 4, value)}; {comment}")''',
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
        '''value = f"(uint16_t){sw}"
                        lines.append(f"{self._fmt_mem_write(ops[0].mem, 2, value)}; {comment}")''',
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
        'lines.append(f"{self._fmt_write(ops[0], f\'MEM32({addr})\')}; "',
        'lines.append(f"{self._fmt_write(ops[0], self._fmt_mem_read(ops[1].mem, 4))}; "',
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
    (
        'return f"(double)*(float*)ADDR({addr})"',
        'return f"({{ float _v; recomp_guest_read_bytes((uint32_t)({addr}), &_v, sizeof _v); (double)_v; }})"',
    ),
    (
        'return f"*(double*)ADDR({addr})"',
        'return f"({{ double _v; recomp_guest_read_bytes((uint32_t)({addr}), &_v, sizeof _v); _v; }})"',
    ),
    (
        'return f"(double)MEM32({addr})"',
        'return f"(double)RECOMP_GUEST_READ32({addr})"',
    ),
    ('expr = f"MEM32(0x{site:08X}u)"',
     'expr = f"RECOMP_GUEST_READ32(0x{site:08X}u)"'),
    ('lines.append(f"PUSH32(esp, _seg_cs); RECOMP_ICALL(MEM32({addr})); {comment}")',
     'lines.append(f"PUSH32(esp, _seg_cs); RECOMP_ICALL(RECOMP_GUEST_READ32({addr})); {comment}")'),
    ('lines.append(f"RECOMP_ICALL(MEM32({addr})); {comment}")',
     'lines.append(f"RECOMP_ICALL(RECOMP_GUEST_READ32({addr})); {comment}")'),
    ('lines.append(f"if (MEM32(esp) != RECOMP_RETADDR) {{ uint32_t _rt = MEM32(esp); esp += 4;"',
     'lines.append(f"if (RECOMP_GUEST_READ32(esp) != RECOMP_RETADDR) {{ uint32_t _rt = RECOMP_GUEST_READ32(esp); esp += 4;"'),
)


EXTRA_REPLACEMENTS = ()


LIFTLIB_REPLACEMENTS = (
    ('return ["{ uint32_t _rt = MEM32(esp);",',
     'return ["{ uint32_t _rt = RECOMP_GUEST_READ32(esp);",'),
    ('f"  RECOMP_ITAIL(MEM32(0x{slot:08X}u));"',
     'f"  RECOMP_ITAIL(RECOMP_GUEST_READ32(0x{slot:08X}u));"'),
    ('f"{{ uint32_t _rt = MEM32(esp); esp += {4 + cleanup}; RECOMP_FLAGS_OUT(); "',
     'f"{{ uint32_t _rt = RECOMP_GUEST_READ32(esp); esp += {4 + cleanup}; RECOMP_FLAGS_OUT(); "'),
    ('f"while (ecx) {{ MEM{size * 8}(edi) = MEM{size * 8}(esi); "',
     'f"while (ecx) {{ RECOMP_GUEST_WRITE{size * 8}(edi, RECOMP_GUEST_READ{size * 8}(esi)); "'),
    ('value = f"xmm_ld({self._fmt_mem_addr(source.mem)})"',
     'value = self._fmt_mem_blob_read(source.mem, 16)'),
)


LIFT32_SSE_REPLACEMENTS = (
    ('never visits the x87. Memory goes through MEM32/MEM64 and xmm_ld/xmm_st.',
     'never visits the x87. Memory accesses use the checked guest-memory adapter.'),
    ('return f"_xmm[{i}]" if i is not None else f"xmm_ld({addr(op)})"',
     'return f"_xmm[{i}]" if i is not None else L._fmt_mem_blob_read(op.mem, 16)'),
    ('return f"sse_f32(MEM32({a}))"', 'return f"sse_f32(L._fmt_mem_read(op.mem, 4))'),
    ('return f"sse_f64(MEM64({a}))"', 'return f"sse_f64(L._fmt_mem_read(op.mem, 8))'),
    ('return f"MEM{size * 8}({a})"', 'return L._fmt_mem_read(op.mem, size)'),
    ('return one(f"g_mxcsr = MEM32({addr(d)});")',
     'return one(f"g_mxcsr = {L._fmt_mem_read(d.mem, 4)};")'),
    ('return one(f"MEM32({addr(d)}) = g_mxcsr;")',
     'return one(f"{L._fmt_mem_write(d.mem, 4, \'g_mxcsr\')};")'),
    ('''        k = 'u32' if m == 'movss' else 'u64'
        mem = 'MEM32' if m == 'movss' else 'MEM64'
        if di is not None and _xi(s) is not None:
            return one(f"_xmm[{di}].{k}[0] = _xmm[{_xi(s)}].{k}[0];")
        if di is not None:
            return one(f"_xmm[{di}].u64[0] = {mem}({addr(s)}); _xmm[{di}].u64[1] = 0;")
        return one(f"{mem}({addr(d)}) = _xmm[{_xi(s)}].{k}[0];")''',
     '''        k = 'u32' if m == 'movss' else 'u64'
        width = 4 if m == 'movss' else 8
        if di is not None and _xi(s) is not None:
            return one(f"_xmm[{di}].{k}[0] = _xmm[{_xi(s)}].{k}[0];")
        if di is not None:
            return one(f"_xmm[{di}].u64[0] = {L._fmt_mem_read(s.mem, width)}; _xmm[{di}].u64[1] = 0;")
        value = f"_xmm[{_xi(s)}].{k}[0]"
        return one(f"{L._fmt_mem_write(d.mem, width, value)};")'''),
    ('return one(f"xmm_st({addr(d)}, _xmm[{_xi(s)}]);")',
     '''value = f"_xmm[{_xi(s)}]"
        return one(f"{L._fmt_mem_blob_write(d.mem, 16, value)};")'''),
    ('return one(f"_xmm[{di}].u64[{h}] = MEM64({addr(s)});")',
     'return one(f"_xmm[{di}].u64[{h}] = {L._fmt_mem_read(s.mem, 8)};")'),
    ('return one(f"MEM64({addr(d)}) = _xmm[{_xi(s)}].u64[{h}];")',
     '''value = f"_xmm[{_xi(s)}].u64[{h}]"
        return one(f"{L._fmt_mem_write(d.mem, 8, value)};")'''),
)


def patch_lift32_sse_source(source: str) -> str:
    result = source
    for old, new in LIFT32_SSE_REPLACEMENTS:
        count = result.count(old)
        if count != 1:
            raise ValueError(
                f"expected exactly one lift32_sse memory anchor, found {count}: {old[:100]!r}"
            )
        result = result.replace(old, new, 1)
    for token in ("MEM8(", "MEM16(", "MEM32(", "MEM64(", "xmm_ld(", "xmm_st("):
        if token in result:
            raise ValueError(f"unpatched lift32_sse memory path remains: {token}")
    return result


def patch_liftlib_source(source: str) -> str:
    result = source
    for old, new in LIFTLIB_REPLACEMENTS:
        count = result.count(old)
        if count != 1:
            raise ValueError(
                f"expected exactly one liftlib memory patch anchor, found {count}: {old[:100]!r}"
            )
        result = result.replace(old, new, 1)
    return result


def patch_bitops_source(source: str) -> str:
    result = source
    bt_start = "        elif m in ('bt', 'bts', 'btr', 'btc'):" + chr(10)
    bt_end = "        # --- Setcc ---" + chr(10)
    if result.count(bt_start) != 1 or result.count(bt_end) != 1:
        raise ValueError(f"pinned lifter BT/BTS/BTR/BTC block anchors changed: start={result.count(bt_start)} end={result.count(bt_end)}")
    start = result.index(bt_start)
    end = result.index(bt_end, start)
    checked_bt_block = """        elif m in ('bt', 'bts', 'btr', 'btc'):
            if len(ops) == 2:
                if ops[0].type == X86_OP_MEM:
                    if ops[1].type == X86_OP_REG:
                        off = self._fmt_read(ops[1])
                        base = self._fmt_mem_addr(ops[0].mem)
                        addr = f"(({base}) + (uint32_t)(((int32_t)({off}) >> 5) * 4))"
                    else:
                        addr = self._fmt_mem_addr(ops[0].mem)
                    idx = f"(({self._fmt_read(ops[1])}) & 31)"
                    if m == 'bt':
                        a = f"RECOMP_GUEST_READ32({addr})"
                        lines.append(self._flag_capture(a, idx))
                    else:
                        operation = {'bts': 1, 'btr': 2, 'btc': 3}[m]
                        lines.append(
                            f"{{ uint32_t _bt_old = recomp_guest_bitop32("
                            f"(uint32_t)({addr}), (uint32_t)({idx}), {operation}u); "
                            f"{self._flag_capture('_bt_old', idx)} }}"
                        )
                else:
                    a = self._fmt_read(ops[0])
                    idx = f"(({self._fmt_read(ops[1])}) & 31)"
                    lines.append(self._flag_capture(a, idx))
                    if m != 'bt':
                        operation = {'bts': '|', 'btr': '& ~', 'btc': '^'}[m]
                        expr = f"_flag_a {operation} (1u << _flag_b)"
                        lines.append(f"{self._fmt_write(ops[0], expr)}; {comment}")
                self._flag_state = ('bt', "_flag_a, _flag_b")

"""
    return result[:start] + checked_bt_block + result[end:]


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
    result = patch_bitops_source(result)
    for token in ("memmove((void*)ADDR(", "memset((void*)ADDR(",
                  "MEMSET16((void*)ADDR(", "MEMSET32((void*)ADDR("):
        if token in result:
            raise ValueError(f"unpatched string/bulk memory path remains: {token}")
    return result
