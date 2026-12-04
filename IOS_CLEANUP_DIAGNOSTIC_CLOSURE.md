# iOS Cleanup Runtime Diagnostic — Closure Record

Date: 2026-12-04
Branch: `work/ios-audit-closure`
Verified head at closure record creation: `2b9a7390f379e462eca3560898509a2c03bbed87`

## Implemented

- Replaced the single global active-cleanup snapshot with 16 atomically claimed per-thread slots.
- Added per-slot sequence validation so the reporter skips a slot if it changes while being read.
- Added an explicit active-slot overflow counter.
- Reset the per-thread slot index after the outermost cleanup exits, including the no-slot sentinel.
- Added regression coverage for simultaneous active cleanup snapshots from two threads.
- Retained attribution-table overflow accounting and corrected the test to exercise the overflow path from inside a cleanup scope.

## Verification evidence

GitHub Actions run: [47312660715](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47312660715)

- Clang compile with `-std=gnu11 -O2 -Wall -Wextra -Werror -pthread`: PASS
- Cleanup diagnostic regression executable: PASS
- Output: `PASS: cleanup diagnostic aggregates, per-thread active snapshots, and attribution overflow reporting`

The two earlier CI failures were test-harness defects:
1. The first boundary case added only 127 new VAs when the table had one retained VA, so it did not exceed capacity.
2. The next case invoked callback instrumentation outside a cleanup frame, so callback VAs were correctly ignored. It also overfilled by two entries after accounting for two retained VAs.
Both were corrected; the final run above passes.

## Not claimed / still unverified

- This regression run is a focused host-side C test. It is not a full iOS engine build.
- Codemagic full-engine build status and IPA artifact have not been inspected in this session.
- No fresh iPhone runtime validation has been performed for this branch.
- The diagnostic does not resolve the separate guest-memory raw-pointer / 16 KiB page compatibility audit.
- Callback/helper timings remain inclusive and must not be summed as exclusive CPU time.
- Indirect guest function-pointer dispatch is not fully covered by direct caller tagging.

## Merge policy

Keep this branch isolated. Do not merge into `main` or the Build 34 baseline until the Codemagic full-engine build, artifact inspection, and device smoke test are separately verified.
