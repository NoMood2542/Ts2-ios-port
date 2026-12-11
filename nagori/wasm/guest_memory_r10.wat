;; Gate 3A R10 — WASM guest memory backend (reconstruction by QwenWork, 2026-12-10)
;; Replaces the unrecoverable LLM-generated guest_memory.wat (SHA-256 a54fcdae...).
;; Contract preserved from the original header + r8_source_audit.json:
;;   - 4 GiB guest window starting at VA 0 (wasm32), initial 0 pages, max 65536
;;   - 4 KiB guest pages with Win32-style protection metadata (software-enforced;
;;     no host mprotect involved, so the 16 KiB Darwin host-page problem does not apply)
;;   - 4096 regions of 1 MiB each; alloc returns region index, free decommits
;;   - checked read/write trap on: overflow, uncommitted page, write to read-only page
;; Page flags (meta memory, 1 byte per 4 KiB page, 1 MiB total):
;;   0 = NOACCESS (reserved/uncommitted), 1 = READONLY, 2 = READWRITE
;; Region table (regions memory, 16 B per entry, 4096 entries):
;;   +0 u32 size_bytes, +4 u32 state (0 free / 1 allocated), +8..15 reserved
(module
  ;; guest VA window — export name "memory" kept for smoke-test compatibility
  (memory $guest 0 65536)
  (export "memory" (memory $guest))
  ;; per-page protection metadata (multi-memory: separate from guest window)
  (memory $meta 16 16)
  (export "meta" (memory $meta))
  ;; region table
  (memory $regions 1 1)
  (export "regions" (memory $regions))

  ;; ---- smoke-compatible primitives (raw, unchecked — match r7_1_smoke.py) ----
  (func (export "pages") (result i32) (memory.size $guest))
  (func (export "grow_one") (result i32) (memory.grow $guest (i32.const 1)))
  (func (export "write0") (param $v i32)
    (i32.store $guest (i32.const 0) (local.get $v)))
  (func (export "read0") (result i32)
    (i32.load $guest (i32.const 0)))

  ;; ---- internal: validate [va, va+len) for write ($wr=1) or read ($wr=0) ----
  ;; traps (unreachable) on u32 overflow, NOACCESS page, or write to READONLY page
  (func $check (param $va i32) (param $len i32) (param $wr i32)
    (local $p i32) (local $end i32) (local $f i32)
    (if (i32.eqz (local.get $len)) (then (return)))
    (local.set $end (i32.add (local.get $va) (i32.sub (local.get $len) (i32.const 1))))
    ;; overflow: end wrapped below va
    (if (i32.lt_u (local.get $end) (local.get $va)) (then (unreachable)))
    (local.set $p (i32.shr_u (local.get $va) (i32.const 12)))
    (local.set $end (i32.shr_u (local.get $end) (i32.const 12)))
    (block $done
      (loop $next
        (local.set $f (i32.load8_u $meta (local.get $p)))
        (if (i32.eqz (local.get $f)) (then (unreachable)))
        (if (local.get $wr)
          (then (if (i32.ne (local.get $f) (i32.const 2)) (then (unreachable)))))
        (br_if $done (i32.ge_u (local.get $p) (local.get $end)))
        (local.set $p (i32.add (local.get $p) (i32.const 1)))
        (br $next))))

  ;; ---- checked guest access ----
  (func (export "read_guest_memory") (param $va i32) (result i32)
    (call $check (local.get $va) (i32.const 4) (i32.const 0))
    (i32.load $guest (local.get $va)))
  (func (export "write_guest_memory") (param $va i32) (param $v i32)
    (call $check (local.get $va) (i32.const 4) (i32.const 1))
    (i32.store $guest (local.get $va) (local.get $v)))

  ;; ---- region allocator ----
  ;; alloc_guest_memory(size_bytes) -> region index [0,4095], or -1 on failure.
  ;; Commits ceil(size/4096) pages READWRITE, grows the guest window as needed.
  (func (export "alloc_guest_memory") (param $size i32) (result i32)
    (local $idx i32) (local $np i32) (local $base i32) (local $pend i32)
    (local $need i32) (local $cur i32) (local $g i32) (local $p i32) (local $ra i32)
    (if (i32.eqz (local.get $size)) (then (return (i32.const -1))))
    (if (i32.gt_u (local.get $size) (i32.const 1048576)) (then (return (i32.const -1))))
    ;; linear scan for a free region
    (local.set $idx (i32.const 0))
    (block $found
      (loop $scan
        (br_if $found
          (i32.eqz (i32.load $regions
            (i32.add (i32.shl (local.get $idx) (i32.const 4)) (i32.const 4)))))
        (local.set $idx (i32.add (local.get $idx) (i32.const 1)))
        (br_if $scan (i32.lt_u (local.get $idx) (i32.const 4096))))
      (return (i32.const -1)))
    ;; pages needed, region base VA
    (local.set $np (i32.shr_u (i32.add (local.get $size) (i32.const 4095)) (i32.const 12)))
    (local.set $base (i32.shl (local.get $idx) (i32.const 20)))
    ;; grow guest window to cover committed end (64 KiB pages; no u32 wrap:
    ;; need = idx*16 + ceil(np/16), max 65536)
    (local.set $need
      (i32.add (i32.shl (local.get $idx) (i32.const 4))
        (i32.shr_u (i32.add (local.get $np) (i32.const 15)) (i32.const 4))))
    (local.set $cur (memory.size $guest))
    (if (i32.gt_u (local.get $need) (local.get $cur))
      (then
        (local.set $g (memory.grow $guest (i32.sub (local.get $need) (local.get $cur))))
        (if (i32.eq (local.get $g) (i32.const -1)) (then (return (i32.const -1))))))
    ;; commit pages READWRITE
    (local.set $p (i32.shl (local.get $idx) (i32.const 8)))
    (local.set $pend (i32.add (local.get $p) (local.get $np)))
    (block $done
      (loop $commit
        (i32.store8 $meta (local.get $p) (i32.const 2))
        (local.set $p (i32.add (local.get $p) (i32.const 1)))
        (br_if $commit (i32.lt_u (local.get $p) (local.get $pend)))))
    ;; record region
    (local.set $ra (i32.shl (local.get $idx) (i32.const 4)))
    (i32.store $regions (local.get $ra) (local.get $size))
    (i32.store $regions (i32.add (local.get $ra) (i32.const 4)) (i32.const 1))
    (local.get $idx))

  ;; free_guest_memory(idx) -> 0 ok, -1 invalid/already-free.
  ;; Decommits metadata (NOACCESS). WASM linear memory cannot shrink; the
  ;; window stays grown — protection, not address-space size, is the contract.
  (func (export "free_guest_memory") (param $idx i32) (result i32)
    (local $size i32) (local $np i32) (local $p i32) (local $pend i32) (local $ra i32)
    (if (i32.ge_u (local.get $idx) (i32.const 4096)) (then (return (i32.const -1))))
    (local.set $ra (i32.shl (local.get $idx) (i32.const 4)))
    (if (i32.eqz (i32.load $regions (i32.add (local.get $ra) (i32.const 4))))
      (then (return (i32.const -1))))
    (local.set $size (i32.load $regions (local.get $ra)))
    (local.set $np (i32.shr_u (i32.add (local.get $size) (i32.const 4095)) (i32.const 12)))
    (local.set $p (i32.shl (local.get $idx) (i32.const 8)))
    (local.set $pend (i32.add (local.get $p) (local.get $np)))
    (block $done
      (loop $clear
        (i32.store8 $meta (local.get $p) (i32.const 0))
        (local.set $p (i32.add (local.get $p) (i32.const 1)))
        (br_if $clear (i32.lt_u (local.get $p) (local.get $pend)))))
    (i32.store $regions (local.get $ra) (i32.const 0))
    (i32.store $regions (i32.add (local.get $ra) (i32.const 4)) (i32.const 0))
    (i32.const 0))

  ;; ---- protection control (4 KiB page granularity, va rounded down) ----
  ;; return 1 on success, 0 if the page is not committed
  (func (export "set_readonly") (param $va i32) (result i32)
    (local $p i32)
    (local.set $p (i32.shr_u (local.get $va) (i32.const 12)))
    (if (i32.eqz (i32.load8_u $meta (local.get $p))) (then (return (i32.const 0))))
    (i32.store8 $meta (local.get $p) (i32.const 1))
    (i32.const 1))
  (func (export "set_writable") (param $va i32) (result i32)
    (local $p i32)
    (local.set $p (i32.shr_u (local.get $va) (i32.const 12)))
    (if (i32.eqz (i32.load8_u $meta (local.get $p))) (then (return (i32.const 0))))
    (i32.store8 $meta (local.get $p) (i32.const 2))
    (i32.const 1))

  ;; ---- validity helpers (documented contract) ----
  ;; check_address: 0 <= va < 0x100000000 — every u32 is inside the 4 GiB window
  (func (export "check_address") (param $va i32) (result i32) (i32.const 1))
  ;; check_region: index in [0,4095]
  (func (export "check_region") (param $idx i32) (result i32)
    (i32.lt_u (local.get $idx) (i32.const 4096)))

  ;; ---- introspection (for tests/host) ----
  (func (export "page_flag") (param $va i32) (result i32)
    (i32.load8_u $meta (i32.shr_u (local.get $va) (i32.const 12))))
  (func (export "region_state") (param $idx i32) (result i32)
    (if (i32.ge_u (local.get $idx) (i32.const 4096)) (then (return (i32.const -1))))
    (i32.load $regions (i32.add (i32.shl (local.get $idx) (i32.const 4)) (i32.const 4))))
  (func (export "region_size") (param $idx i32) (result i32)
    (if (i32.ge_u (local.get $idx) (i32.const 4096)) (then (return (i32.const -1))))
    (i32.load $regions (i32.shl (local.get $idx) (i32.const 4))))
)