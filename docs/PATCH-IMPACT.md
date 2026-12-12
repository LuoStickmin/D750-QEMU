# Loader patch impact: counter-check vs current blockers (2026-12-12)

结论：**在进入卡挂载分支之前，loader 补丁不改变 D750 的启动/当前阻塞路径。**
这是“反证”：如果补丁影响了启动流程，静态差异或运行轨迹会出现分叉；实际没有。

## 1. 静态差异只有两处

stock `b1010_115a.bin` vs patched `b1010_loader.bin`：

| file offset | 内容 |
| --- | --- |
| `0x89AC8..0x89ACC` | `CardMountComplete` 分支的 4 B `BL 0x903275EC` |
| `0x3075EC..0x307688` | loader 代码/字面量/路径（零洞穴） |

没有改向量表、reset、M0/M1 启动代码、卡挂载之前的任何指令。

## 2. QEMU M0（当前最早阻塞）

stock 与 patched 都在同一点停止：

```text
strict rd 0xA3401400 size=4 (pc 0x9027EF1C)
```

即入口 `0x9027D524`、装载基址 `0x90020000`、第一条未建模 MMIO 完全一致。

## 3. QEMU M1

stock 与 patched 的 M1（`boot=stub`，a1010 base `0x10018000`）都：

```text
entry 0x9025D700, status timeout, 0 MMIO, 0 UART
```

没有分叉。M1 本身尚未到卡挂载，属于“当前阻塞之前”的近似检查。

## 4. 当前阻塞：logdump 冷调用

按 `docs/d850-alignment.md` §6 的上下文，用 Unicorn 对 stock/patched 调用
`logdump` `0x9002EE22`：

| 项 | stock | patched |
| --- | --- | --- |
| 结束 PC | `0x9002EE36` | `0x9002EE36` |
| SP | `0x97FFFE58` | `0x97FFFE58` |
| LR | `0x0FF0` | `0x0FF0` |
| r0 | `0x100A15A0` | `0x100A15A0` |
| 指令数 | 9 | 9 |
| 错误 | `READ_UNMAPPED` | `READ_UNMAPPED` |

两边完全相同：补丁没有改变当前 `logdump` 阻塞。

## 5. 反证逻辑

1. 补丁的写点只有 `0x89AC8`（卡挂载分支）和 `0x3075EC` 洞穴；
2. `0x89AC8` 在 `CardMountComplete` 处理中，早于它的 M0/M1/冷调用都不会执行它；
3. 静态 diff 没有碰到这些路径的代码；
4. 运行对比（M0、M1、logdump）都没有分叉。

因此：**补丁不影响进入卡挂载之前的启动流程/当前阻塞**。它只会在
`CardMountComplete` 真正发生时改变行为，这是设计目标，不是启动副作用。

## 6. 边界

- 只证明到“当前阻塞”为止；卡挂载后的行为是故意改变的。
- 真实 D750 页权限、FAT、hook 上下文仍未验证。
- QEMU M1 当前本身 timeout，证据强度弱于 M0 strict / logdump 对比。

## 7. 证据

- `evidence/patch-impact/summary.json`
- `evidence/m0_stock_strict/session.json`
- `evidence/m0_loader_strict/session.json`
- `evidence/m1_stock/session.json` / `m1_loader/session.json`
- `docs/d850-alignment.md` §6（logdump 上下文）
