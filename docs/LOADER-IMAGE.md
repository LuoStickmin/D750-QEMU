# D750 loader firmware (built, container-verified)

Status: **image built and container-verified; QEMU M0 unchanged; camera not
tested.** No camera write or flash was performed.

## 1. Patch

Target module: `b1010_115a.bin` (D750 1.15).

| Item | Value |
| --- | --- |
| hook VA / file | `0x900A9AC8` / `0x89AC8` |
| original 4 B | `ldr r0,[r0,#0x14]; movs r1,#0` |
| patched 4 B | `BL 0x903275EC` |
| code cave | `0x903275EC` (file `0x3075EC`, 47,172 B zero run) |
| loader size | 160 B |
| read buffer | `0x903285EC` (cave + 0x1000) |
| loader SHA-256 | `92ddef29ac4165a0a2c524af8bb2619310f2f38de418203361413c3a2f693076` |
| patched module SHA-256 | `bd8031689879a1c0b1a3dd47ef8ec2104696ac607ec524fdb54e8b6a8c411580` |

Hook: `CardMountComplete` (ID `0x15`) branch. Loader calls the real D750
file-service wrappers:

- open `0x901AB324` (opcode `0x800`)
- read `0x901AB2A0` (opcode `0x100`)
- close `0x901AB23A` (opcode `0x20`)

It then validates `WLM1` / cam `0xD750`, closes, and calls the WLM entry.
If open fails, it returns with `r0=arg, r1=0` to the original `0x900A9ACC`
path.

## 2. Tests

`tools/build_loader.py` builds the patch; `tools/test_loader.py` runs it on
Unicorn with a mock file-service dispatcher:

| Test | Result |
| --- | --- |
| direct loader, success | `0x800 → 0x100 → 0x20`, WLM1/cam D750, ok |
| direct loader, missing file | only `0x800`, returns safely |
| BL hook at `0x900A9AC8`, success | hits return `0x900A9ACC`, r0/r1=0, ok |
| BL hook, missing file | hits return, ok |

QEMU M0 (D750-QEMU `run.py`, strict) stock vs patched:

```text
stock:   strict rd 0xa3401400 @ pc 0x9027ef1c
patched: strict rd 0xa3401400 @ pc 0x9027ef1c
```

M0 never reaches the card-mount hook; this only confirms the patched module
boots the same early path.

## 3. Image

`e4-time-limits/out/D750_0115.fenestra_loader.bin`

| Field | Value |
| --- | --- |
| size | 21,552,187 B |
| SHA-256 | `574a90e2fd6196a37b892d276e959fcc22cf00b2ac33289f7189e08c3c16f672` |
| container | packaging A, 3 modules |
| verify | directory/trailer/module CRCs/package CRC OK; decrypt(repack) bit-identical |
| changed module | `b1010_115a.bin` (same size) |

## 4. Deploy (not performed)

1. Back up the current card and stock `D750_0115.bin`.
2. Copy `D750_0115.fenestra_loader.bin` to the card root; update via SETUP MENU.
3. Copy `core_d750_min.wlm` to `B:\FENESTRA\CORE.WLM` (create `FENESTRA`).
4. Boot; the loader should run at card mount and read the WLM.
5. Keep a recovery path; do not flash if the image hash differs.

## 5. Limits

- File-service dispatcher `0x901AB142` is **mocked** in tests; real FAT/card
  read is still unverified.
- The hook runs at `CardMountComplete`; real timing/context is unverified.
- Code cave page permissions on real D750 are unverified (QEMU/Unicorn only).
- WLM is the minimal 68-byte module; no exports/menu.
- **No camera test; no flash performed.**
