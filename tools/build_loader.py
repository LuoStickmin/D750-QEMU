#!/usr/bin/env python3
"""Build a D750 loader stub and patch b1010_115a.bin at the card-mount branch.

Hook: 0x900A9AC8 (CardMountComplete 0x15) -> BL cave (0x903275EC).
Cave: 0x903275EC (47 KB zero run), buffer at 0x903285EC.
This script only builds a local test module; it does not flash or repack.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

BASE = 0x90020000
CAVE = 0x903275EC
BUFFER = 0x903285EC
PATCH_VA = 0x900A9AC8
OPEN = 0x901AB324
READ = 0x901AB2A0
CLOSE = 0x901AB23A
MAGIC = 0x314D4C57  # "WLM1" little-endian
CAM = 0xD750

FAIL = 78
CLOSE_LABEL = 72
LIT = 0x70
PATH_OFF = 0x88


def enc_bl(addr: int, target: int) -> bytes:
    imm = target - (addr + 4)
    assert imm % 2 == 0 and -(1 << 24) <= imm < (1 << 24), hex(imm)
    s = (imm >> 24) & 1
    i1 = (imm >> 23) & 1
    i2 = (imm >> 22) & 1
    imm10 = (imm >> 12) & 0x3FF
    imm11 = (imm >> 1) & 0x7FF
    j1 = 0 if (i1 ^ s) else 1
    j2 = 0 if (i2 ^ s) else 1
    hw1 = 0xF000 | (s << 10) | imm10
    hw2 = 0xD000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def build() -> tuple[bytes, bytes]:
    code = bytearray(0xA0)
    def h(off: int, val: int) -> None:
        struct.pack_into("<H", code, off, val)

    h(0, 0xB5F0)                 # push {r4-r7, lr}
    h(2, 0x4607)                 # mov r7, r0
    h(4, 0xA000 | ((PATH_OFF - 8) // 4))  # adr r0, path
    h(6, 0x2102)                 # movs r1, #2
    h(8, 0x4B00)                 # ldr r3, =open   (imm patched below)
    h(10, 0x4798)                # blx r3
    h(12, 0x2800)                # cmp r0, #0
    h(14, 0xDB00)                # blt fail        (off patched)
    h(16, 0x4604)                # mov r4, r0
    h(18, 0x4620)                # mov r0, r4
    h(20, 0x4900)                # ldr r1, =buffer (imm patched)
    h(22, 0x2280)                # movs r2, #0x80
    h(24, 0x2300)                # movs r3, #0
    h(26, 0x4D00)                # ldr r5, =read
    h(28, 0x47A8)                # blx r5
    h(30, 0x2800)                # cmp r0, #0
    h(32, 0xD100)                # bne close
    h(34, 0x4800)                # ldr r0, =buffer
    h(36, 0x6801)                # ldr r1, [r0]
    h(38, 0x4A00)                # ldr r2, =magic
    h(40, 0x4291)                # cmp r1, r2
    h(42, 0xD100)                # bne close
    h(44, 0x6A81)                # ldr r1, [r0, #0x28]
    h(46, 0x4A00)                # ldr r2, =cam
    h(48, 0x4291)                # cmp r1, r2
    h(50, 0xD100)                # bne close
    h(52, 0x6B06)                # ldr r6, [r0, #0x30]
    h(54, 0x4406)                # add r6, r0
    h(56, 0x1C76)                # adds r6, #1
    h(58, 0x4620)                # mov r0, r4
    h(60, 0x4D00)                # ldr r5, =close
    h(62, 0x47A8)                # blx r5
    h(64, 0x2000)                # movs r0, #0
    h(66, 0x2100)                # movs r1, #0
    h(68, 0x47B0)                # blx r6
    h(70, 0xE000)                # b fail
    h(CLOSE_LABEL, 0x4620)       # mov r0, r4
    h(CLOSE_LABEL + 2, 0x4D00)   # ldr r5, =close
    h(CLOSE_LABEL + 4, 0x47A8)   # blx r5
    h(FAIL, 0x6978)              # ldr r0, [r7, #0x14]
    h(FAIL + 2, 0x2100)          # movs r1, #0
    h(FAIL + 4, 0xBDF0)          # pop {r4-r7, pc}

    # literals
    vals = [OPEN | 1, READ | 1, CLOSE | 1, BUFFER, MAGIC, CAM]
    for i, v in enumerate(vals):
        struct.pack_into("<I", code, LIT + 4 * i, v)
    path = b"B:\\FENESTRA\\CORE.WLM\x00"
    code[PATH_OFF:PATH_OFF + len(path)] = path

    # literal LDR fixups
    def ldr(off: int, base: int, lit: int) -> None:
        pc = (off + 4) & ~3
        imm = (lit - pc) // 4
        assert 0 <= imm < 256, (hex(off), hex(lit), imm)
        h(off, base | imm)

    ldr(8, 0x4B00, LIT + 0)
    ldr(20, 0x4900, LIT + 12)
    ldr(26, 0x4D00, LIT + 4)
    ldr(34, 0x4800, LIT + 12)
    ldr(38, 0x4A00, LIT + 16)
    ldr(46, 0x4A00, LIT + 20)
    ldr(60, 0x4D00, LIT + 8)
    ldr(CLOSE_LABEL + 2, 0x4D00, LIT + 8)

    # branches
    def cond(off: int, cond: int, target: int) -> None:
        imm = (target - (off + 4)) // 2
        assert -128 <= imm <= 127
        h(off, 0xD000 | (cond << 8) | (imm & 0xFF))

    cond(14, 0xB, FAIL)   # blt
    cond(32, 0x1, CLOSE_LABEL)  # bne
    cond(42, 0x1, CLOSE_LABEL)
    cond(50, 0x1, CLOSE_LABEL)
    imm = (FAIL - (70 + 4)) // 2
    assert -2048 <= imm <= 2047
    h(70, 0xE000 | (imm & 0x7FF))

    return bytes(code), enc_bl(PATCH_VA, CAVE)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", required=True)
    ap.add_argument("--out", type=Path, default=Path("build/b1010_loader.bin"))
    args = ap.parse_args()
    stock = bytearray(Path(args.module).read_bytes())
    loader, bl = build()
    patch_off = PATCH_VA - BASE
    cave_off = CAVE - BASE
    assert stock[patch_off:patch_off + 4] == bytes.fromhex("40690021"), stock[patch_off:patch_off+4].hex()
    stock[patch_off:patch_off + 4] = bl
    stock[cave_off:cave_off + len(loader)] = loader
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(stock)
    meta = {
        "patch_va": hex(PATCH_VA), "patch_off": hex(patch_off),
        "cave_va": hex(CAVE), "cave_off": hex(cave_off),
        "buffer": hex(BUFFER), "loader_size": len(loader),
        "loader_sha256": hashlib.sha256(loader).hexdigest(),
        "bl": bl.hex(), "module_sha256": hashlib.sha256(stock).hexdigest(),
    }
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
