# 对齐 D850-QEMU 当前进展（2026-12-12）

> [English](d850-alignment.en.md) | 中文

> 目的：把 D750-QEMU 的下一步从“继续冷调 GUI 任务入口”切到
> D850 已经验证过的方向：**T-Kernel/console/heap 上下文**。

## 1. D850 现在到哪

根据 D850-QEMU `README.md` / `docs/status.md` / `evidence/assisted-gui.md`：

- M1 完成：真实 reset `0x1037CBA8`、payload base `0x10020000`、MIDR gate；
- `VA 0xC` 已用 `0x800E8464 -> [0x8007C3D0]` 常量 alias 修掉；
- stock `-smp 2` 已到 stage-2，并发生 2 次 `svc #4`；
- `D850_HEAP_FIXTURE=1` 把 `init_kernel` 推进到 `start_system`，但第二次
  `0x400141A6 alloc(0x1FF0)` 在 CPU0 的 allocator bin 遍历中失败；
- 当前主阻塞是 **真实 allocator bin/页池/块切分**，不是 GUI；
- `console=on` 能打印 `TM> Help`，但它是伪造设备对象，存在 init 路径副作用；
- assisted GUI 冷调用的结论：APPMENU 是菜单状态 handler，LCD init
  `0x1033A3F4` 可独立调用，但没有 T-Kernel 任务/菜单对象/回调表，
  **不会写 framebuffer**。继续冷调单个函数已到尽头。

## 2. D750 对应状态

| 项目 | D750 现状 |
| --- | --- |
| A-core | host-assisted 到 `0x10025474` 的 SVC/A300 服务循环 |
| M-core | `a1010` BE8 到 idle `0xC04A` |
| T-Kernel 入口 | ❌ 未定位/未进入 |
| heap/allocator | ❌ 未定位 |
| console/log | ❌ 无；但镜像里有 T-Kernel 服务字符串和 log 命令名 |
| GUI 冷调用 | ⚠️ `TFTSERV/TFTBACK/HDMSERV/APPMENU` 已试；TFTSERV 返回，其余丢 SP |
| framebuffer | ❌ 无固件写入 |

D750 的 log 命令名表在 `0x9132F600` 附近，包含
`help/opthelp/logdump/loglevelallchg/logoutputchg/memdump/logdirect/
logfsave/logtime`；`logdump: UserId:0x%x ...` 在 `0x9002EFC9`。
这比继续找 GUI 函数更像 D850 的 **console/boot monitor** 入口。

## 3. 方向调整

暂停“冷调 GUI 任务入口”，按 D850 的优先级推进：

1. **log/console 路径**  
   找 `logdump/logdirect/logfsave/memdump` 的命令表/解析器和打印函数；
   用宿主上下文调用，先拿到任何原厂日志（串口、RAM 缓冲或 SD 文件）。
   这是 D850 `TM> Help` 的 D750 对应物，但不伪造设备对象。

2. **T-Kernel 初始化/allocator**  
   用 `Heap/Alloc/T-Kernel` 字符串和 service 表定位 D750 的
   init_kernel/allocator；参考 D850 的 heap fixture，但必须用 D750 真实
   结构，不照搬地址。

3. **GUI 冷调用降级**  
   只有在拿到 T-Kernel 任务/菜单 checkpoint 后，才重新调用原厂绘制；
   不再把 `TFTSERV/TFTBACK/APPMENU` 当独立画屏入口。

## 4. 验收（当前均未达成）

- ❌ 第一里程碑：`logdump`/`logdirect` 路径尚未执行成功，**没有产生可读原厂日志**；
  目前只有 `logdump` 函数定位和一次失败的零结构冷调用；
- ❌ 第二里程碑：T-Kernel init/allocator 尚未定位/走到下一次分配；
- GUI 仍不是当前验收项；没有 T-Kernel 上下文就不宣称 GUI。

> 不要把“定位到 logdump 地址”写成“第一里程碑完成”。实际可读日志、日志文件
> 路径和输出端都还不存在。

## 5. 参考

- D850-QEMU `evidence/assisted-gui.md`
- D850-QEMU `docs/status.md`（2026-12-12 当前状态）
- D750-QEMU `docs/gui-context.md` §8（任务入口冷调用结果）
- D750-QEMU `evidence/gui-context/summary.json`

## 6. 首轮 logdump 冷调用（2026-12-12）

静态定位到 `logdump` 函数：

- Thumb 入口 `0x9002EE22`；
- `ADR r1, 0x9002EFC8`，即 `logdump: UserId:0x%x Save...` 格式串；
- 先调 `0x900754D0` 格式化，再循环处理 log slot。

用 GDB/RSP 设置 `r1=0x97FFE000`（零结构，`[r1]=0x97FFD000`）、`r2=0/1`、
`r3=0` 后直接调用：`halt-suspicious`，SP=0，LR=`0x9002EE26`，0 UART、
0 MMIO。说明 `logdump` 需要有效 log 对象/全局状态，不是独立日志读取器。

`tools/probe.py` 增加了 `write_register`（RSP `P` 包），这是本轮唯一代码改动。
下一步：找 `logdump` 的调用者/命令解析器和真实 log buffer 指针，而不是继续
用零结构冷调。

证据：[`evidence/log-command/summary.json`](../evidence/log-command/summary.json)。
