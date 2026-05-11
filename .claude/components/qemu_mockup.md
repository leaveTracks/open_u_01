---
component: qemu_mockup
layer: mds_framework
category: 仿真/测试基础设施
deps: [asm/atomic.h, asm/byteorder.h, asm/io.h, asm/uaccess.h, cJSON.h, crypto/hash.h, dfx.h, hisport.h, linux/byteorder/generic.h, linux/cdev.h]
consumed_by: [网卡仿真, NVMe硬盘仿真, Raid卡仿真, GPU/NPU仿真, 智能网卡仿真, I2C传感器组件, CPLD/FPGA固件升级组件, 诊断组件]
primary_lang: [lua, c/cpp]
---

# qemu_mockup -- QEMU 硬件仿真数据与驱动组件

## 1. 职责概述

qemu_mockup 是 OpenUBMC 的 QEMU 虚拟化硬件仿真层，使 BMC 固件在无物理硬件的虚拟机中完成功能开发、接口联调和自动化测试。包含两部分核心职能：

1. **仿真数据**：`src/lualib/mock/data/mockdata/` 下以板卡为颗粒度存放底层器件仿真数据（eeprom/smc/lm75 等），覆盖网卡、NVMe 硬盘、Raid 卡、GPU/NPU、智能网卡等设备类型，按厂商/型号/寄存器地址分层组织 JSON。
2. **仿真驱动**：`src/lualib/mock/drivers/` 下四个内核字符设备驱动（mctp/hisport/sys_info/dfx），拦截上层硬件请求并返回预配置的 mock 响应。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| gpio | 导出 | Lua Module | GPIO 仿真桩，继承 stream.base，所有读写返回固定空值/0 |
| jtag | 导出 | Lua Module | JTAG 仿真桩（继承 jtag_base），write/get_cpld_id/check_bypass_channel |
| jtag_base | 导出 | Lua Module | JTAG 基类（继承 stream），额外提供 set_num/set_bypass_mode |
| jtag_over_gpio | 导出 | Lua Module | JTAG over GPIO 仿真（继承 jtag_base），接口同 jtag |
| jtag_over_localbus | 导出 | Lua Module | JTAG over LocalBus 仿真（继承 jtag_base），接口同 jtag |
| mctp | 导出 | Char Device | MCTP over PCIe 仿真驱动，支持 NCSI/VDP(Raid)/NVMe-MI/Control 四类消息 |
| hisport | 导出 | Char Device | I2C/SMBus 总线仿真，ioctl 读写，覆盖总线 12~15 |
| sys_info | 导出 | Char Device | 系统信息仿真，返回硬编码的内存/jiffies/版本号等参数 |
| dfx | 导出 | Char Device | 诊断框架仿真，当前所有 ioctl 为空实现（预留扩展） |
| load_pcie | 内部工具 | CLI | 解析 pcie_card.json 生成 MCTP 驱动所需的 BDF 二进制文件 |
| load_pcie_nvme | 内部工具 | CLI | 解析 pcie_nvme.json 生成 NVMe BDF 二进制文件（槽位起始 44） |

## 3. 内部模块

```
src/lualib/mock/data/lua/
├── gpio.lua              # GPIO 空桩，所有方法返回固定值
├── jtag.lua              # JTAG 桩，继承 jtag_base
├── jtag_base.lua         # JTAG 基类，扩展 set_num/set_bypass_mode
├── jtag_over_gpio.lua    # JTAG-GPIO 桩
└── jtag_over_localbus.lua  # JTAG-LocalBus 桩

src/lualib/mock/data/script/
├── load_pcie.c           # JSON→BDF 转换，枚举槽位/在位状态
└── load_pcie_nvme.c      # JSON→BDF 转换（NVMe，槽位起始 44）

src/lualib/mock/drivers/
├── dfx/dfx.c             # /dev/dfx，26 个 ioctl 全部返回 0
├── hisport/hisport.c     # /dev/hisport，ioctl(INIT/WRITE/READ)，首次使用初始化 I2C 12~15
├── mctp/mctp.c           # /dev/mctp，核心驱动~2630行：协议解析→查表→缓存→多包→动态填充
└── sys_info/sys_info.c   # /dev/sys_info，13 个 ioctl 返回固化系统参数

src/service/main.lua      # Mako 模板生成的服务入口，注册 skynet 服务 "qemu_mockup"
```

### 关键设计意图

- **main.lua**: 注册 skynet 服务并启动 qemu_mockup_app，作为 MDS 应用生命周期入口。
- **gpio/jtag/jtag_* Lua 桩**: 在无真实硬件的 QEMU 环境中满足上层 stream 接口约定，均为空实现/固定返回值。jtag_base 通过 set_num/set_bypass_mode 支持通道管理。
- **mctp 驱动**: 采用"写请求入队 → 读响应出队"异步模型。write() 解析 MCTP 报文提取上下文 Key 入队，同时检测 BDF 文件 MD5 变化自动更新路由表；read() 取 Key 查 fixed_table → 从 /mockdata/pciecard/ 文件缓存读数据 → 填充动态字段（EID/channel/msg_tag/checksum）→ 返回。多包通过 multipacket_state 状态机逐包 offset 计算，文件缓存基于哈希表 + 15s TTL workqueue 清理。
- **hisport 驱动**: 通过 ioctl INIT/WRITE/READ 提供 I2C 总线仿真，首次读写时自动初始化总线 12~15。
- **load_pcie/load_pcie_nvme**: 将 JSON 设备拓扑转为 mctp 驱动可读的二进制 BDF 文件，实现配置与代码解耦。

## 4. 数据流

```
上层组件 (网卡/NVMe/Raid/GPU/...) 
    │                │                 │
    ▼ I2C            ▼ MCTP            ▼ GPIO/JTAG
/dev/hisport     /dev/mctp         Lua stream 桩
(ioctl)          (read/write)      (空实现)
    │                │
    ▼                ▼
I2C 12~15      write()入队→read()出队
    │           查fixed_table→缓存→填充
    ▼                ▼
返回I2C数据    返回MCTP响应报文
```

三条关键路径：(1) **MCTP 响应**：write 入队 → read 出队 → 查表偏移 → 缓存读取 → 动态字段填充。(2) **MCTP 热插拔**：write 时测 BDF 文件 MD5 → 变化则更新路由表 + 删除旧缓存。(3) **I2C 读写**：ioctl 参数校验 → i2c_transaction → 返回结果。

## 5. 依赖关系

```
上游依赖:
← asm/atomic.h, asm/byteorder.h, asm/io.h, asm/uaccess.h
← cJSON.h, crypto/hash.h, dfx.h, hisport.h
← linux/byteorder/generic.h, linux/cdev.h, linux/compiler.h
← linux/crypto.h, linux/delay.h, linux/device.h, linux/err.h
← linux/errno.h, linux/fs.h, linux/hashtable.h, linux/init.h
← linux/interrupt.h

下游消费者:
← 网卡仿真 (NCSI)  ← NVMe 硬盘仿真 (NVMe-MI)  ← Raid 卡仿真 (VDP)
← GPU/NPU 仿真     ← 智能网卡仿真            ← I2C 传感器/FUR 组件
← CPLD/FPGA 升级   ← 诊断/DFX 组件
```

## 6. 配置项

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| config.cfg: set_start | `qemu_mockup/service/main` | 服务启动入口 |
| mds/service.json: version | `0.0.70` | 组件版本 |
| heport: HISPORT_BUS_ID_ADD | `12` | I2C 总线偏移，实际使用 12~15 |
| heport: MAX_DATA_LEN | `1024` | 单次 I2C 最大数据长度 |
| mctp: MAX_CACHE_SIZE | `4096` | MCTP 响应包缓存大小 |
| mctp: cache_cleanup TTL | `15 * HZ` | 文件缓存淘汰周期 |
| mockdata/IMU/pcie_card.json | 内置 | PCIe 卡 BDF 拓扑配置 |
| mockdata/SEU/pcie_nvme.json | 内置 | NVMe 盘 BDF 拓扑配置 |
| mockdata/PCIeCard/*.json | 内置 | 各设备型号 MCTP 仿真响应数据 |

## 7. 已实现创新点

1. **多协议统一 MCTP 仿真**：单字符设备驱动通过消息类型分发 (0x00/0x02/0x04/0x7e) 同时支持 Control、NCSI、NVMe-MI、VDP 四种协议及华为/Intel/Mellanox 三家厂商私有扩展。
2. **多包分片状态机**：`multipacket_state` 统一管理 NCSI/VDP/NVMe-MI 三种协议的多包序列，在 read 时按需初始化并逐包计算 offset。
3. **MD5 热插拔感知**：监控 `pcie_card.bin` 的 MD5 变化自动触发路由表更新和缓存失效，支持模拟 PCIe 热插拔。
4. **哈希表文件缓存**：基于内核 hashtable 缓存仿真数据文件，15s TTL workqueue 过期清理，兼顾 I/O 性能与数据新鲜度。
5. **JSON 驱动设备配置**：`pcie_card.json` / `pcie_nvme.json` 描述 PCIe 拓扑，工具脚本生成二进制 BDF，实现配置代码解耦。

## 8. 设计局限与改进方向

1. **DFX 驱动完全桩化**：26 个 ioctl 全部返回 0，待补充故障注入、性能统计等诊断接口。
2. **Lua 层空实现**：gpio/jtag 等 stream 桩无法验证上层调用逻辑，可增加配置化的 mock 数据注入能力。
3. **I2C 总线固定范围**：硬编码总线 12~15，不支持动态配置和扩展。
4. **sys_info 硬编码**：所有返回值均为编译期常量，无法模拟不同硬件配置。
5. **不支持 x86 编译**：仅支持 ARM64 交叉编译（v0.0.53），限制本地开发调试。
6. **固定表编译期绑定**：`fixed_table`/`command_table` 为静态数组，新增设备型号需修改源码重新编译。
7. **无错误注入机制**：所有仿真数据为正常返回值，缺少超时/CRC 错误/设备不在位等异常场景模拟能力。
