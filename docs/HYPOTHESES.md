# D750 Fenestra 进展与猜想（2026-12-12）

本文把“已经验证的事实”和“还没验证的猜想”分开，避免把 mock 当相机结论。

## 1. 已确认（有证据）

### 1.1 模块/地址

- D750 1.15 主模块 `b1010_115a.bin`，装载基址 `0x90020000`。
- eSysc 命令 ID：`CardMountComplete=0x15`、`CardMountError=0x16`、
  `CardUnmountComplete=0x17`、`CardFirstMountReqested=0x1D`、`PowerOnBoot=0x12`。
- `eSyscController_Card`（id 4）→ getter `0x900A9770` → 对象 `0x90E604B8`
  → 卡命令分发器 `0x900A9A20`。
- `CardMountComplete` 分支：`0x900A9AC8`（原指令
  `ldr r0,[r0,#0x14]; movs r1,#0`）。
- 文件服务包装：open `0x901AB324`（`0x800`）、read `0x901AB2A0`（`0x100`）、
  close `0x901AB23A`（`0x20`）；调度 `0x901AB142`，memset `0x901B0588`。

### 1.2 Loader

- 注入：`0x900A9AC8` 写 `BL 0x903275EC`；洞穴 `0x903275EC`（47,172 B 零区）；
  读缓冲 `0x903285EC`。
- loader 160 B，SHA-256
  `92ddef29ac4165a0a2c524af8bb2619310f2f38de418203361413c3a2f693076`。
- 逻辑：open → read → 校验 `WLM1`/cam `0xD750` → close → entry；open 失败
  直接返回 `0x900A9ACC`，r0=arg/r1=0。
- Unicorn 结果：direct success `0x800→0x100→0x20`、entry=0；direct missing
  仅 `0x800`；BL hook success/missing 都回到 `0x900A9ACC`。

### 1.3 固件

- 完整镜像 `D750_0115.fenestra_loader.bin`，21,552,187 B，SHA-256
  `574a90e2fd6196a37b892d276e959fcc22cf00b2ac33289f7189e08c3c16f672`。
- 重封包自校验：目录/trailer/模块 CRC/包 CRC OK；解密回读 bit-identical；
  改动模块 `b1010_115a.bin`，patched SHA-256
  `bd8031689879a1c0b1a3dd47ef8ec2104696ac607ec524fdb54e8b6a8c411580`。
- QEMU M0 stock vs patched：都停在 `rd 0xA3401400`，PC `0x9027EF1C`。

## 2. 强猜想（有间接证据，未命名/未相机验证）

1. **`0x800` 是 open、`0x100` 是 read、`0x20` 是 close。**
   - 证据：WLANQUE5/MIPU 消费者的调用顺序；请求结构第一字 opcode；
     名字和 D850 loader 的语义形状一致。
   - 未证：Nikon 的正式命名、真实返回值语义。

2. **`0x900A9AC8` 是 `CardMountComplete` 成功分支。**
   - 证据：分发器 `cmp #0x15` 后跳到该地址；命令表 ID 解析。
   - 未证：真实卡挂载时该分支的上下文/时序。

3. **洞穴 `0x903275EC` 在真实 D750 上可执行。**
   - 证据：Unicorn 映射 RWX、QEMU 模块 M0 可装载；零区。
   - 未证：真实页表/权限、运行时是否被占用。

4. **读缓冲 `0x903285EC` 在卡挂载时可用。**
   - 证据：与洞穴同一零区，loader 只读 0x80 B。
   - 未证：运行时占用、是否与 boot/堆/DMA 冲突。

5. **镜像容器可被相机接受。**
   - 证据：容器 CRC/包校验/解密回读全部通过；与原厂同大小。
   - 未证：相机签名/启动接受度、真机刷写。

## 3. 弱猜想/待验证

- 真实 FAT/`B:\` 服务在 `CardMountComplete` 时已可用；
- loader 在卡挂载上下文里可安全调用文件服务（栈/重入/中断）；
- 真实 D750 页表允许执行 `0x903...` 洞穴；
- 最小 WLM（不填 exports）足以让 loader 跳 entry；真实 Fenestra core 可能需要
  `wlm_exports_t`；
- 读窗口 `0xF00` 对 D750 是否成立（D850 是 `0xF00`，D750 未测）；
- 洞穴 47 KB 是否会被后续 boot 代码复用。

## 4. “最大同心圆”设计猜想

- 内圈：WLM1 容器/ABI 与稳定 core 本体，**字节不变**；
- 第二圈：机型描述符（cam id/fw、open/read/close、分发器、hook、cave、
  buffer、log region）；
- 外圈：每机型 shim（入口跳板、header 身份、hook 注入）。
- 换机型只改外圈；稳定 core 哈希不变；旧机型回归必须通过。

## 5. 风险

| 风险 | 影响 |
| --- | --- |
| 文件服务 dispatcher 是 mock | 真实读卡可能失败 |
| 页权限未验证 | 洞穴执行可能 fault |
| hook 上下文未验证 | 卡挂载时调用可能死机 |
| 镜像未上机 | 相机可能拒绝 |
| 最小 WLM 无 exports | 真实 core 可能无法注册 |

## 6. 下一步

1. 真机只读测试 loader（不刷机优先；若必须刷，先备份/回退）；
2. 用真实卡/文件验证 `0x800/0x100/0x20`；
3. 验证洞穴/缓冲运行时空闲与页权限；
4. 通过后再加 MEMLOG 固定区/内存钩子。
