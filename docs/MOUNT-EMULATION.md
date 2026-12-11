# D750 CORE.WLM mount emulation

Status: **mock-dispatcher mount passed**; not a camera test, not a QEMU M0 run
of a loader.

## 1. What this validates

`tools/mount_emulate.py` executes the **real D750 wrappers** from
`b1010_115a.bin`:

| service | address | opcode |
| --- | --- | ---: |
| open | `0x901AB324` | `0x800` |
| read | `0x901AB2A0` | `0x100` |
| close | `0x901AB23A` | `0x20` |
| dispatcher (mocked) | `0x901AB142` | — |
| memset helper (skipped) | `0x901B0588` | — |

The service dispatcher is mocked: open returns handle `0x42`, read copies a
WLM1 image, close returns 0.

Test image: `D7200-FENESTRA/build/core_d750_min.wlm` (68 B, cam `0xD750`,
entry `0x40`, SHA-256
`0F97981CF45AC35391A39C1ADF52B08B113AD1C144693834BE9DDA753E908F5F`).

## 2. Result

`evidence/mount_emulate.json`:

| field | value |
| --- | --- |
| ops | `0x800 → 0x100 → 0x20` |
| open / read / close | `0x42` / `0` / `0` |
| WLM magic / cam / entry | `WLM1` / `0xD750` / `0x40` |
| entry return | `0` |
| missing-file open | `0xFFFFFFFF` |
| ok | **true** |

So open → read → validate → close → entry works through the real D750 wrappers
with a mocked file service, and the missing-file path returns negative.

## 3. Relation to D750-QEMU

- D750-QEMU's QEMU M0/M1 validates the firmware module's load/entry path.
- This emulation validates the **WLM mount sequence** at the file-service
  wrapper level; it does not run a loader inside QEMU.
- A real QEMU test of the loader would need a card/FAT model and a hooked
  loader; not present.

## 4. Reproduce

```powershell
python tools\mount_emulate.py `
  --payload b1010_115a.bin `
  --wlm ..\D7200-FENESTRA\build\core_d750_min.wlm `
  --entry-thumb `
  --out evidence\mount_emulate.json
```

No firmware was modified; no camera write.

## 5. Limits

- Dispatcher `0x901AB142` is mocked; real FAT/`B:\` not tested.
- No card-mount hook installed; `CardMountComplete` path for D750 not mapped yet.
- Minimal WLM has no exports table; it only proves load/entry.
- Camera test remains out of scope.
