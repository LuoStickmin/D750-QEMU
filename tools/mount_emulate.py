#!/usr/bin/env python3
"""Mount-emulation: call the D7200 file-service wrappers with a mocked dispatcher.

This does NOT touch a camera.  It executes the real open/read/close wrappers in
b1230_104.bin and intercepts 0x901AD05C, returning a fake handle and feeding a
synthetic WLM1.  It proves the wrapper/request sequence can mount a CORE.WLM.
"""
from __future__ import annotations

import argparse
import struct
from pathlib import Path

from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC, UC_HOOK_CODE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_CPSR)

BASE = 0x90020000
RAM_BASE = 0x90000000
RAM_SIZE = 128 * 1024 * 1024
STACK = 0x97FFF000
PATH = 0x97F00000
BUF = 0x97F01000
WLM = 0x97F02000
HALT = 0x0FF0
OPEN = 0x901AD268
READ = 0x901AD1BA
CLOSE = 0x901AD154
DISPATCH = 0x901AD05C
MEMSET = 0x901B271C

MODELS = {
    "d7200": {"OPEN": 0x901AD268, "READ": 0x901AD1BA, "CLOSE": 0x901AD154,
              "DISPATCH": 0x901AD05C, "MEMSET": 0x901B271C,
              "CAM_ID": 0xD720},
    "d750": {"OPEN": 0x901AB324, "READ": 0x901AB2A0, "CLOSE": 0x901AB23A,
             "DISPATCH": 0x901AB142, "MEMSET": 0x901B0588,
             "CAM_ID": 0xD750},
}


def wlm1() -> bytes:
    b = bytearray(0x100)
    b[0:4] = b"WLM1"
    struct.pack_into("<I", b, 0x28, 0xD720)   # camera id
    struct.pack_into("<I", b, 0x30, 0x40)     # entry offset
    struct.pack_into("<I", b, 0x34, len(b))   # text size
    b[0x40:0x48] = bytes.fromhex("0000a0e31eff2fe1")  # ARM mov r0,#0; bx lr
    return bytes(b)


def call(mu: Uc, addr: int, args: list[int]) -> int:
    mu.reg_write(UC_ARM_REG_SP, STACK)
    mu.reg_write(UC_ARM_REG_LR, HALT)
    mu.reg_write(UC_ARM_REG_CPSR, mu.reg_read(UC_ARM_REG_CPSR) | 0x20)
    for i, v in enumerate(args):
        mu.reg_write([UC_ARM_REG_R0, UC_ARM_REG_R1,
                      UC_ARM_REG_R2, UC_ARM_REG_R3][i], v)
    mu.emu_start(addr | 1, HALT, count=2_000_000)
    return mu.reg_read(UC_ARM_REG_R0)



def call_thumb(mu: Uc, addr: int, args: list[int]) -> int:
    mu.reg_write(UC_ARM_REG_SP, STACK)
    mu.reg_write(UC_ARM_REG_LR, HALT)
    for i, v in enumerate(args):
        mu.reg_write([UC_ARM_REG_R0, UC_ARM_REG_R1,
                      UC_ARM_REG_R2, UC_ARM_REG_R3][i], v)
    mu.reg_write(UC_ARM_REG_CPSR, mu.reg_read(UC_ARM_REG_CPSR) | 0x20)
    mu.emu_start(addr | 1, HALT, count=1_000_000)
    return mu.reg_read(UC_ARM_REG_R0)

def call_arm(mu: Uc, addr: int, args: list[int]) -> int:
    mu.reg_write(UC_ARM_REG_SP, STACK)
    mu.emu_start(addr, HALT, count=1_000_000)
    return mu.reg_read(UC_ARM_REG_R0)

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--payload", required=True)
    ap.add_argument("--out", type=Path, default=Path("evidence/mount_emulate.json"))
    ap.add_argument("--wlm", type=Path, help="use a real WLM file instead of the synthetic one")
    ap.add_argument("--model", choices=["d7200", "d750"], default="d750")
    ap.add_argument("--entry-thumb", action="store_true",
                    help="call the WLM entry in Thumb state (entry|1)")
    args = ap.parse_args()
    globals().update(MODELS[args.model])

    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.mem_map(RAM_BASE, RAM_SIZE, UC_PROT_READ | UC_PROT_WRITE | UC_PROT_EXEC)
    mu.mem_map(0x00000000, 0x10000)
    mu.mem_write(0x0FF0, struct.pack("<I", 0xEAFFFFFE))
    mu.mem_write(BASE, Path(args.payload).read_bytes())
    path = b"B:\\FENESTRA\\CORE.WLM\x00"
    mu.mem_write(PATH, path)
    image = args.wlm.read_bytes() if args.wlm else wlm1()
    mu.mem_write(WLM, image)
    log = []

    def skip_memset(uc, address, size, _user):
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def dispatch(uc, address, size, _user):
        req = uc.reg_read(UC_ARM_REG_R0)
        blob = bytes(uc.mem_read(req, 0xA0))
        op = struct.unpack_from("<I", blob, 0)[0]
        log.append({"op": hex(op), "req": blob.hex()})
        lr = uc.reg_read(UC_ARM_REG_LR)
        if op == 0x800:
            uc.reg_write(UC_ARM_REG_R0, 0x42)
        elif op in (0x100, 0x80):
            handle = struct.unpack_from("<I", blob, 0x1C)[0]
            buf = struct.unpack_from("<I", blob, 0x24)[0]
            length = struct.unpack_from("<I", blob, 0x28)[0]
            if handle == 0x42 and BUF <= buf < BUF + 0x1000:
                n = min(length, len(image))
                uc.mem_write(buf, image[:n])
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif op == 0x20:
            uc.reg_write(UC_ARM_REG_R0, 0)
        else:
            uc.reg_write(UC_ARM_REG_R0, 0)
        uc.reg_write(UC_ARM_REG_PC, lr)

    mu.hook_add(UC_HOOK_CODE, skip_memset, begin=MEMSET, end=MEMSET + 1)
    mu.hook_add(UC_HOOK_CODE, dispatch, begin=DISPATCH, end=DISPATCH + 1)

    h = call(mu, OPEN, [PATH, 2])
    n = call(mu, READ, [h, BUF, 0x100, 0])
    c = call(mu, CLOSE, [h])
    entry_off = struct.unpack_from("<I", bytes(mu.mem_read(BUF, 0x40)), 0x30)[0]
    entry_rc = (call_thumb if args.entry_thumb else call_arm)(
        mu, BUF + entry_off, [0, BUF + 0x80])
    got = bytes(mu.mem_read(BUF, 0x100))
    result = {
        "open_handle": hex(h), "read_rc": n, "close_rc": c, "entry_rc": entry_rc,
        "magic": got[:4].decode("latin1"),
        "camera_id": hex(struct.unpack_from("<I", got, 0x28)[0]),
        "entry": hex(struct.unpack_from("<I", got, 0x30)[0]),
        "ops": [x["op"] for x in log],
        "ok": (got[:4] == b"WLM1" and struct.unpack_from("<I", got, 0x28)[0] == CAM_ID
               and entry_rc == 0),
    }
    # missing-file scenario: dispatcher returns -1 for open
    mu2 = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu2.mem_map(RAM_BASE, RAM_SIZE, UC_PROT_READ | UC_PROT_WRITE | UC_PROT_EXEC)
    mu2.mem_map(0x00000000, 0x10000)
    mu2.mem_write(0x0FF0, struct.pack("<I", 0xEAFFFFFE))
    mu2.mem_write(BASE, Path(args.payload).read_bytes())
    mu2.mem_write(PATH, path)

    def skip_memset2(uc, address, size, _user):
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def dispatch_missing(uc, address, size, _user):
        uc.reg_write(UC_ARM_REG_R0, 0xFFFFFFFF)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    mu2.hook_add(UC_HOOK_CODE, skip_memset2, begin=MEMSET, end=MEMSET + 1)
    mu2.hook_add(UC_HOOK_CODE, dispatch_missing, begin=DISPATCH, end=DISPATCH + 1)
    missing_h = call(mu2, OPEN, [PATH, 2])
    result["missing_open_rc"] = hex(missing_h)
    result["missing_ok"] = missing_h >= 0x80000000

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(__import__("json").dumps(result, indent=2) + "\n", encoding="utf-8")
    print(__import__("json").dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
