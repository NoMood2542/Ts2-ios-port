# Guest-memory accessor experiment

Status: isolated semantic prototype; not integrated with the Sims 2 lifter or runtime.

Coverage: unaligned and cross-4-KiB accesses, 16-byte SIMD-sized and 10-byte x87-sized ranges, all-pages permission checks before mutation, read-only rejection, overlapping bulk copy, fill, bounds and overflow.

Limitations: this is a byte-array model. It does not prove iOS hardware protection, Darwin signal recovery, actual lifted-code coverage, or performance. The 16-KiB host page is only represented as a grouping context; no mprotect calls are made.

Compile and run:
```sh
clang -std=c11 -Wall -Wextra -Werror -O2 ios/experiments/guest-memory-accessors/guest_accessors.c ios/experiments/guest-memory-accessors/test_guest_accessors.c -o /tmp/test_guest_accessors
/tmp/test_guest_accessors
```
