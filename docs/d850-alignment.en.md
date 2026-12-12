# Aligning with D850-QEMU's current progress (2026-12-12)

> [中文](d850-alignment.md) | English

> Purpose: move D750-QEMU's next step away from "cold-calling GUI task entries"
> toward what D850 has already validated: **T-Kernel/console/heap context**.

## 1. Where D850 is now

From D850-QEMU `README.md` / `docs/status.md` / `evidence/assisted-gui.md`:

- M1 complete: real reset `0x1037CBA8`, payload base `0x10020000`, MIDR gate;
- `VA 0xC` fixed by aliasing `0x800E8464` to `[0x8007C3D0]`;
- stock `-smp 2` reaches stage-2 with two concurrent `svc #4`;
- `D850_HEAP_FIXTURE=1` pushes `init_kernel` into `start_system`, but the second
  `0x400141A6 alloc(0x1FF0)` fails in CPU0's allocator bin walk;
- the main blocker is the **real allocator bin/page pool/block split**, not GUI;
- `console=on` prints `TM> Help`, but it fakes device objects and has init-path
  side effects;
- assisted GUI cold-call conclusion: APPMENU is a menu state handler; LCD init
  `0x1033A3F4` is callable, but without T-Kernel task/menu objects/callback
  tables it **does not write the framebuffer**. Cold-calling single functions
  has reached its end.

## 2. D750's corresponding state

| Item | D750 status |
| --- | --- |
| A-core | host-assisted to `0x10025474` SVC/A300 service loop |
| M-core | `a1010` BE8 to idle `0xC04A` |
| T-Kernel entry | ❌ not located/entered |
| heap/allocator | ❌ not located |
| console/log | ❌ none; image has T-Kernel service strings and log command names |
| GUI cold calls | ⚠️ `TFTSERV/TFTBACK/HDMSERV/APPMENU` tried; TFTSERV returns, others lose SP |
| framebuffer | ❌ no firmware writes |

D750's log command-name table is around `0x9132F600`, containing
`help/opthelp/logdump/loglevelallchg/logoutputchg/memdump/logdirect/
logfsave/logtime`; `logdump: UserId:0x%x ...` is at `0x9002EFC9`.
This is a better D850-console analogue than more GUI function fishing.

## 3. Direction change

Pause "cold-calling GUI task entries"; follow D850's priority:

1. **log/console path**  
   Find the parser/printer behind `logdump/logdirect/logfsave/memdump`; call it
   with host context and obtain any original log (UART, RAM buffer or SD file).
   This is D750's analogue of D850 `TM> Help`, without faking device objects.

2. **T-Kernel init/allocator**  
   Use `Heap/Alloc/T-Kernel` strings and the service table to locate D750's
   init_kernel/allocator; follow D850's heap-fixture methodology, but never copy
   Z-model addresses.

3. **Demote GUI cold calls**  
   Only call original rendering again after a T-Kernel task/menu checkpoint is
   available; stop treating `TFTSERV/TFTBACK/APPMENU` as standalone screen entries.

## 4. Acceptance (currently not met)

- ❌ First milestone: the `logdump`/`logdirect` path has **not** run successfully
  and has produced **no readable original log**; there is only the `logdump`
  function location and one failed zero-struct cold call;
- ❌ Second milestone: T-Kernel init/allocator is not located / has not reached
  the next allocation;
- GUI is not the current acceptance item; no T-Kernel context, no GUI claim.

> Do not turn "located the logdump address" into "first milestone complete".
> A readable log, log-file path and output endpoint do not exist yet.

## 5. References

- D850-QEMU `evidence/assisted-gui.md`
- D850-QEMU `docs/status.md` (current status, 2026-12-12)
- D750-QEMU `docs/gui-context.md` §8 (task-entry cold-call results)
- D750-QEMU `evidence/gui-context/summary.json`

## 6. First logdump cold call (2026-12-12)

Statically located the `logdump` function:

- Thumb entry `0x9002EE22`;
- `ADR r1, 0x9002EFC8`, the `logdump: UserId:0x%x Save...` format string;
- calls `0x900754D0` to format, then loops over log slots.

Using GDB/RSP to set `r1=0x97FFE000` (zeroed struct, `[r1]=0x97FFD000`),
`r2=0/1`, `r3=0` and calling it directly yields `halt-suspicious`, SP=0,
LR=`0x9002EE26`, 0 UART, 0 MMIO. `logdump` needs a valid log object/global
state; it is not a standalone log reader.

`tools/probe.py` gained `write_register` (RSP `P` packet), the only code change
this round. Next: find its caller/command parser and the real log buffer pointer
instead of cold-calling with a zero struct.

Evidence: [`evidence/log-command/summary.json`](../evidence/log-command/summary.json).
