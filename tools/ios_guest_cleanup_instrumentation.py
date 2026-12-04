#!/usr/bin/env python3
"""Apply a bounded runtime probe to lifted Sims 2 cleanup function A0933FEA.

This is diagnostic-only instrumentation: it preserves guest instructions and
control flow, adds counters around the existing loop/callback, and records
aggregate timing through the iOS host's iostat reporter.
"""
from __future__ import annotations

import re

TARGET = "sub_A0933FEA"
PROTOTYPES = """/* iOS diagnostic-only counters for guest cleanup 0xA0933FEA. */
extern void s2_cleanup_diag_enter(uint32_t object);
extern void s2_cleanup_diag_progress(uint32_t iterations);
extern void s2_cleanup_diag_callback_begin(uint32_t target);
extern void s2_cleanup_diag_callback_end(uint32_t target);
extern void s2_cleanup_diag_helper_begin(uint32_t target);
extern void s2_cleanup_diag_helper_end(uint32_t target);
extern void s2_cleanup_diag_exit(uint32_t reason, uint32_t iterations);

"""


DIRECT_CALL = re.compile(
    r"(?m)^(?P<indent>[ \t]*)RECOMP_CALL\s*\(\s*sub_A0933FEA\s*\);(?P<tail>[^\r\n]*)$"
)
CALLER_PROTOTYPE = """#include <stdint.h>
extern void s2_cleanup_diag_set_caller(uint32_t caller, uint32_t call_site);
"""


def instrument_direct_callers(source: str) -> tuple[str, list[str]]:
    """Tag only the direct call sites of A0933FEA with static caller/call-site VAs."""
    matches = list(DIRECT_CALL.finditer(source))
    if not matches:
        return source, []

    sites: list[str] = []
    replacements: list[tuple[int, int, str]] = []
    for match in matches:
        comment = re.search(r"/\\*\\s*0x([0-9A-Fa-f]+):", match.group("tail"))
        if comment is None:
            raise ValueError("A0933FEA direct call site has no guest instruction address comment")
        address = comment.group(1).upper()
        if address in sites and source.count(
            f"s2_cleanup_diag_set_caller(RECOMP_CALLER_VA, 0x{address}u);"
        ) == 0:
            # Repeated VAs can legitimately occur in overlapping generated labels.
            pass
        sites.append(address)
        indent = match.group("indent")
        original = match.group(0)
        marker = f"{indent}s2_cleanup_diag_set_caller(RECOMP_CALLER_VA, 0x{address}u);\\n"
        if match.start() > 0 and source[:match.start()].endswith(marker):
            continue
        replacements.append((match.start(), match.end(), marker + original))

    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]

    if "s2_cleanup_diag_set_caller(uint32_t caller, uint32_t call_site);" not in source:
        source = CALLER_PROTOTYPE + "\\n" + source
    return source, sites


def _one_replace(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise ValueError(f"{TARGET}: expected one {label}, found {count}")
    return text.replace(old, new, 1)


def instrument_source(source: str) -> str:
    """Return source with one targeted probe; fail closed if code layout drifts."""
    if "s2_cleanup_diag_enter(ebx);" in source:
        required = (
            "s2_cleanup_diag_progress(_s2_cleanup_loops);",
            "s2_cleanup_diag_callback_begin(_s2_cleanup_callback);",
            "s2_cleanup_diag_callback_end(_s2_cleanup_callback);",
            "s2_cleanup_diag_helper_begin(0xA01B2CB6u);",
            "s2_cleanup_diag_helper_end(0xA01B2CB6u);",
            "s2_cleanup_diag_helper_begin(0xA0824624u);",
            "s2_cleanup_diag_helper_end(0xA0824624u);",
            "s2_cleanup_diag_exit(_s2_cleanup_reason, _s2_cleanup_loops);",
        )
        if not all(item in source for item in required):
            raise ValueError(f"{TARGET}: partial or inconsistent instrumentation found")
        return source

    pattern = re.compile(
        r"(?ms)^void sub_A0933FEA\(void\) \{\n.*?^\}\s*"
    )
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise ValueError(f"{TARGET}: expected one top-level function body, found {len(matches)}")
    function = matches[0].group(0)

    function = _one_replace(
        function,
        "    RECOMP_REGS_LOCALS\n",
        "    uint32_t _s2_cleanup_reason = 0; /* 0=refcount retained, 1=self-reference, 2=cleanup */\n"
        "    uint32_t _s2_cleanup_loops = 0;\n"
        "    RECOMP_REGS_LOCALS\n",
        "guest diagnostic local declarations",
    )
    function = _one_replace(
        function,
        "    ebx = void_guest_load(esp + 0x8, 4u, 0xA0933FEBu); /* 0xA0933FEB: mov ebx, dword ptr [esp + 8] */\n",
        "    ebx = void_guest_load(esp + 0x8, 4u, 0xA0933FEBu); /* 0xA0933FEB: mov ebx, dword ptr [esp + 8] */\n"
        "    s2_cleanup_diag_enter(ebx);\n",
        "object capture",
    )
    function = _one_replace(
        function,
        "    if (/* sub result */ CMP_NE(_flag_a, _flag_b)) goto L_A0934023; /* 0xA0933FF3: jne 0xa0934023 */\n",
        "    if (/* sub result */ CMP_NE(_flag_a, _flag_b)) goto L_A0934023; /* 0xA0933FF3: jne 0xa0934023 */\n"
        "    _s2_cleanup_reason = 1;\n",
        "refcount exit classification",
    )
    function = _one_replace(
        function,
        "    if (CMP_EQ(_flag_a, _flag_b)) goto L_A0934023; /* 0xA0933FF8: je 0xa0934023 */\n",
        "    if (CMP_EQ(_flag_a, _flag_b)) goto L_A0934023; /* 0xA0933FF8: je 0xa0934023 */\n"
        "    _s2_cleanup_reason = 2;\n",
        "self-reference exit classification",
    )
    function = _one_replace(
        function,
        "L_A0934002:\n",
        "L_A0934002:\n"
        "    ++_s2_cleanup_loops;\n"
        "    if ((_s2_cleanup_loops & 0xFFu) == 0)\n"
        "        s2_cleanup_diag_progress(_s2_cleanup_loops);\n",
        "linked-list loop counter",
    )
    function = _one_replace(
        function,
        "    RECOMP_ICALL((uint32_t)void_guest_load(eax + 0x8, 4u, 0xA0934007u)); /* 0xA0934007: call dword ptr [eax + 8] */\n"
        "    RECOMP_FLAGS_IN();\n",
        "    uint32_t _s2_cleanup_callback = (uint32_t)void_guest_load(eax + 0x8, 4u, 0xA0934007u);\n"
        "    s2_cleanup_diag_callback_begin(_s2_cleanup_callback);\n"
        "    RECOMP_ICALL(_s2_cleanup_callback);\n"
        "    RECOMP_FLAGS_IN();\n"
        "    s2_cleanup_diag_callback_end(_s2_cleanup_callback);\n",
        "indirect callback timing",
    )
    function = _one_replace(
        function,
        "    RECOMP_CALL(sub_A01B2CB6); /* 0xA0934012: call 0xa01b2cb6 */\n    RECOMP_FLAGS_IN();\n",
        "    s2_cleanup_diag_helper_begin(0xA01B2CB6u);\n    RECOMP_CALL(sub_A01B2CB6); /* 0xA0934012: call 0xa01b2cb6 */\n    RECOMP_FLAGS_IN();\n    s2_cleanup_diag_helper_end(0xA01B2CB6u);\n",
        "first direct cleanup helper timing",
    )
    function = _one_replace(
        function,
        "    RECOMP_CALL(sub_A0824624); /* 0xA093401A: call 0xa0824624 */\n    RECOMP_FLAGS_IN();\n",
        "    s2_cleanup_diag_helper_begin(0xA0824624u);\n    RECOMP_CALL(sub_A0824624); /* 0xA093401A: call 0xa0824624 */\n    RECOMP_FLAGS_IN();\n    s2_cleanup_diag_helper_end(0xA0824624u);\n",
        "second direct cleanup helper timing",
    )
    function = _one_replace(
        function,
        "    RECOMP_FLAGS_OUT(); esp += 8; { RECOMP_REGS_OUT(); return; } /* 0xA0934024: ret 4 */\n",
        "    s2_cleanup_diag_exit(_s2_cleanup_reason, _s2_cleanup_loops);\n"
        "    RECOMP_FLAGS_OUT(); esp += 8; { RECOMP_REGS_OUT(); return; } /* 0xA0934024: ret 4 */\n",
        "function exit timing",
    )

    instrumented = source[:matches[0].start()] + function + source[matches[0].end():]
    return _one_replace(
        instrumented,
        "void sub_A0933FEA(void) {",
        PROTOTYPES + "void sub_A0933FEA(void) {",
        "diagnostic host prototypes insertion point",
    )


def verify_instrumented(source: str) -> None:
    expected = (
        "s2_cleanup_diag_enter(ebx);",
        "s2_cleanup_diag_progress(_s2_cleanup_loops);",
        "s2_cleanup_diag_callback_begin(_s2_cleanup_callback);",
        "s2_cleanup_diag_callback_end(_s2_cleanup_callback);",
        "s2_cleanup_diag_helper_begin(0xA01B2CB6u);",
        "s2_cleanup_diag_helper_end(0xA01B2CB6u);",
        "s2_cleanup_diag_helper_begin(0xA0824624u);",
        "s2_cleanup_diag_helper_end(0xA0824624u);",
        "s2_cleanup_diag_exit(_s2_cleanup_reason, _s2_cleanup_loops);",
    )
    missing = [item for item in expected if source.count(item) != 1]
    if missing:
        raise ValueError(f"{TARGET}: instrumentation verification failed: {missing}")
