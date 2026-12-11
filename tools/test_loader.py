#!/usr/bin/env python3
"""Execute the built D750 loader (cave 0x903275EC) with real wrappers and a
mocked file-service dispatcher.  Also test the BL hook at 0x900A9AC8."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path
from collections import deque

from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_READ, UC_PROT_WRITE,
                     UC_PROT_EXEC, UC_HOOK_CODE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_CPSR)

BASE = 0x90020000
CAVE = 0x903275EC
BUFFER = 0x903285EC
PATCH = 0x900A9AC8
RET = 0x900A9ACC
REQ = 0x97F03000
IMG = 0x97F04000
STACK = 0x97FFF000
HALT = 0x0FF0
OPEN, READ, CLOSE = 0x901AB324, 0x901AB2A0, 0x901AB23A
DISPATCH, MEMSET = 0x901AB142, 0x901B0588
HANDLE = 0x42


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", required=True)
    ap.add_argument("--wlm", required=True)
    ap.add_argument("--out", type=Path, default=Path("evidence/loader_test.json"))
    args = ap.parse_args()

    code = Path(args.module).read_bytes()
    image = Path(args.wlm).read_bytes()
    results = {}

    def make(missing: bool) -> Uc:
        mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        mu.mem_map(0x90000000, 128 * 1024 * 1024,
                   UC_PROT_READ | UC_PROT_WRITE | UC_PROT_EXEC)
        mu.mem_map(0, 0x10000)
        mu.mem_write(HALT, struct.pack("<I", 0xEAFFFFFE))
        mu.mem_write(BASE, code)
        mu.mem_write(IMG, image)
        req = bytearray(0xA0)
        struct.pack_into("<I", req, 0x10, 0x15)
        mu.mem_write(REQ, bytes(req))
        ops = []

        def skip(uc, address, size, _user):
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

        def dispatch(uc, address, size, _user):
            r = uc.reg_read(UC_ARM_REG_R0)
            blob = bytes(uc.mem_read(r, 0xA0))
            op = struct.unpack_from("<I", blob, 0)[0]
            ops.append(op)
            lr = uc.reg_read(UC_ARM_REG_LR)
            if op == 0x800:
                uc.reg_write(UC_ARM_REG_R0, 0xFFFFFFFF if missing else HANDLE)
            elif op in (0x100, 0x80):
                h = struct.unpack_from("<I", blob, 0x1C)[0]
                buf = struct.unpack_from("<I", blob, 0x24)[0]
                n = struct.unpack_from("<I", blob, 0x28)[0]
                if h == HANDLE and buf == BUFFER:
                    uc.mem_write(buf, image[:min(n, len(image))])
                uc.reg_write(UC_ARM_REG_R0, 0)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, lr)

        mu.hook_add(UC_HOOK_CODE, skip, begin=MEMSET, end=MEMSET + 1)
        mu.hook_add(UC_HOOK_CODE, dispatch, begin=DISPATCH, end=DISPATCH + 1)
        mu._ops = ops  # type: ignore[attr-defined]
        return mu

    def call(mu: Uc, addr: int, args: list[int]) -> int:
        mu.reg_write(UC_ARM_REG_SP, STACK)
        mu.reg_write(UC_ARM_REG_LR, HALT)
        for i, v in enumerate(args):
            mu.reg_write([UC_ARM_REG_R0, UC_ARM_REG_R1,
                          UC_ARM_REG_R2, UC_ARM_REG_R3][i], v)
        mu.reg_write(UC_ARM_REG_CPSR, mu.reg_read(UC_ARM_REG_CPSR) | 0x20)
        last = deque(maxlen=24)
        mu.hook_add(UC_HOOK_CODE, lambda uc, a, z, u: last.append(a))
        try:
            mu.emu_start(addr | 1, HALT, count=2_000_000)
        except Exception as exc:
            print(f"fault pc=0x{mu.reg_read(UC_ARM_REG_PC):08x} {type(exc).__name__}: {exc}")
            print("last:", [hex(x) for x in last])
            raise
        return mu.reg_read(UC_ARM_REG_R0)

    # direct loader call, success
    mu = make(False)
    r0 = call(mu, CAVE, [REQ])
    results["direct_success"] = {
        "r0": hex(r0),
        "ops": [hex(x) for x in mu._ops],  # type: ignore[attr-defined]
        "magic": bytes(mu.mem_read(BUFFER, 4)).decode("latin1"),
        "cam": hex(struct.unpack_from("<I", bytes(mu.mem_read(BUFFER + 0x28, 4)), 0)[0]),
        "ok": r0 == 0 and bytes(mu.mem_read(BUFFER, 4)) == b"WLM1",
    }

    # direct loader call, missing file
    mu = make(True)
    r0 = call(mu, CAVE, [REQ])
    results["direct_missing"] = {
        "r0": hex(r0),
        "ops": [hex(x) for x in mu._ops],  # type: ignore[attr-defined]
        "ok": r0 == 0 and all(x == 0x800 for x in mu._ops),  # type: ignore[attr-defined]
    }

    # BL hook path: PC=0x900A9AC8, stop at 0x900A9ACC
    for name, missing in (("hook_success", False), ("hook_missing", True)):
        mu = make(missing)
        stopped = {"hit": False, "r0": None, "r1": None}

        def at_ret(uc, address, size, _user):
            stopped["hit"] = True
            stopped["r0"] = uc.reg_read(UC_ARM_REG_R0)
            stopped["r1"] = uc.reg_read(UC_ARM_REG_R1)
            uc.emu_stop()

        mu.hook_add(UC_HOOK_CODE, at_ret, begin=RET, end=RET + 1)
        mu.reg_write(UC_ARM_REG_SP, STACK)
        mu.reg_write(UC_ARM_REG_LR, HALT)
        mu.reg_write(UC_ARM_REG_R0, REQ)
        mu.reg_write(UC_ARM_REG_CPSR, mu.reg_read(UC_ARM_REG_CPSR) | 0x20)
        try:
            mu.emu_start(PATCH | 1, HALT, count=2_000_000)
        except Exception as exc:  # noqa: BLE001
            stopped["error"] = f"{type(exc).__name__}: {exc}"
        results[name] = {
            "hit": stopped["hit"], "r0": hex(stopped["r0"] or 0),
            "r1": hex(stopped["r1"] or 0),
            "error": stopped.get("error"),
            "ok": stopped["hit"] and (stopped["r0"] or 0) == 0,
        }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))
    return 0 if all(v.get("ok") for v in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
