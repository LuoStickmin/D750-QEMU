#!/usr/bin/env python3
"""Differential check: stock vs loader-patched b1010.

1. static byte-diff ranges;
2. logdump cold call (0x9002EE22) with the same context, recorded in
   docs/d850-alignment.md §6.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_READ, UC_PROT_WRITE,
                     UC_PROT_EXEC, UC_HOOK_CODE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_CPSR)

BASE = 0x90020000
HALT = 0x0FF0
STACK = 0x97FFFF00
STRUCT = 0x97FFE000
LOGDUMP = 0x9002EE22


def diff_ranges(a: bytes, b: bytes) -> list[dict]:
    if len(a) != len(b):
        return [{"error": "size differs"}]
    ranges, start, last = [], None, None
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            if start is None:
                start = i
            last = i
        elif start is not None:
            ranges.append({"start": start, "end": last + 1, "len": last + 1 - start})
            start = None
    if start is not None:
        ranges.append({"start": start, "end": last + 1, "len": last + 1 - start})
    return ranges


def cold_logdump(payload: bytes) -> dict:
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.mem_map(0x90000000, 128 * 1024 * 1024,
               UC_PROT_READ | UC_PROT_WRITE | UC_PROT_EXEC)
    mu.mem_map(0, 0x10000)
    mu.mem_write(HALT, struct.pack("<I", 0xEAFFFFFE))
    mu.mem_write(BASE, payload)
    # zero struct with [0] = 0x97FFD000, as recorded in the cold-call evidence
    mu.mem_write(STRUCT, struct.pack("<I", 0x97FFD000) + b"\x00" * 0xFC)
    mu.reg_write(UC_ARM_REG_SP, STACK)
    mu.reg_write(UC_ARM_REG_LR, HALT)
    mu.reg_write(UC_ARM_REG_R0, 0)
    mu.reg_write(UC_ARM_REG_R1, STRUCT)
    mu.reg_write(UC_ARM_REG_R2, 0)
    mu.reg_write(UC_ARM_REG_R3, 0)
    mu.reg_write(UC_ARM_REG_CPSR, mu.reg_read(UC_ARM_REG_CPSR) | 0x20)
    count = [0]
    mu.hook_add(UC_HOOK_CODE, lambda uc, a, s, u: count.__setitem__(0, count[0] + 1))
    err = None
    try:
        mu.emu_start(LOGDUMP | 1, HALT, count=2_000_000)
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    return {
        "pc": hex(mu.reg_read(UC_ARM_REG_PC)),
        "sp": hex(mu.reg_read(UC_ARM_REG_SP)),
        "lr": hex(mu.reg_read(UC_ARM_REG_LR)),
        "r0": hex(mu.reg_read(UC_ARM_REG_R0)),
        "instructions": count[0],
        "error": err,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock", required=True)
    ap.add_argument("--patched", required=True)
    ap.add_argument("--out", type=Path, default=Path("evidence/patch-impact/summary.json"))
    args = ap.parse_args()
    a = Path(args.stock).read_bytes()
    b = Path(args.patched).read_bytes()
    ranges = diff_ranges(a, b)
    stock = cold_logdump(a)
    patched = cold_logdump(b)
    result = {
        "stock_sha256": __import__("hashlib").sha256(a).hexdigest(),
        "patched_sha256": __import__("hashlib").sha256(b).hexdigest(),
        "diff_ranges": [{k: (hex(v) if k != "len" else v) for k, v in r.items()}
                        for r in ranges],
        "cold_logdump": {"stock": stock, "patched": patched,
                         "same": stock == patched},
        "ok": stock == patched,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
