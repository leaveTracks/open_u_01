---
component: bus_tools
layer: mds_framework
category: 辅助/工具
deps: [.., dirent.h, errno.h, fcntl.h, hisportdriver.h, i2c/smbus.h, i2cbusses.h, i2cdriver.h, limits.h, linux/i2c-dev.h, linux/i2c.h, linux/types.h, stdarg.h, stdbool.h, stdint.h, stdio.h, stdlib.h, string.h, strings.h, sys/ioctl.h]
consumed_by: [qemu_mockup, 开发者调试]
primary_lang: [c/cpp]
---

# bus_tools -- BMC总线资源命令行调试工具集

## 1. 职责概述

bus_tools 是 openUBMC 的低速总线命令行调试工具集，基于开源 i2c-tools V4.3 演进而来。主要提供以下能力：

- **I2C 总线扫描**：列出系统中所有 I2C 总线（通过 mdbctl 查询 MDS 框架），扫描指定 I2C 总线上 0x00-0x7F 地址范围内的设备。
- **I2C 设备读写**：通过 `i2ctransfer` 支持对 I2C 设备的单次/批量读、写、以及 Write-Read 组合操作（先写寄存器偏移再读数据），覆盖了原 i2cget/i2cset/i2cdump 的功能。
- **HiSport 总线扫描**：扫描华为自研 HiSport 低速总线上的设备地址，支持动态探测多个偏移量宽度以适配不同设备协议。
- **MDS 框架桥接**：通过 `popen` 调用 `mdbctl` 命令，将用户空间工具与 MDS 框架的 Bus 接口（bmc.kepler.Bus）对接，实现总线可访问性控制与 BlockIO 读写。

组件产出的三个命令行工具安装在 `/usr/sbin/` 下：`i2cdetect`、`i2ctransfer`、`hisportdetect`。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| i2cdetect CLI | 对外命令行 | 命令行参数 | 扫描 I2C 总线列表 (`-l`) 或指定总线的设备地址 (`[-a] I2CBUS [FIRST LAST]`) |
| i2ctransfer CLI | 对外命令行 | 命令行参数 | I2C 消息级读写传输 (`I2CBUS {r\|w}LENGTH[@ADDRESS] [DATA]...`) |
| hisportdetect CLI | 对外命令行 | 命令行参数 | 扫描 HiSport 总线设备地址 (`[-a] HISPORTBUS [FIRST LAST]`) |
| `/dev/i2c` ioctl | 向下（内核驱动） | ioctl(I2C_CMD_*) | I2C 设备初始化和读操作，通过魔数 `'i'` 编码命令 |
| `/dev/hisport` ioctl | 向下（内核驱动） | ioctl(HISPORT_CMD_*) | HiSport 设备初始化、读操作，通过魔数 `'h'` 编码命令 |
| mdbctl popen | 向上（MDS 框架） | shell 命令调用 | 通过 `/opt/bmc/skynet/lua /opt/bmc/apps/mdbctl/service/mdbctl.lua` 调用框架总线管理接口 |

### i2cdriver.h
- `int32_t i2c_open(void)` :打开 `/dev/i2c` 设备节点，返回文件描述符
- `int32_t i2c_init(int fd, uint32_t bus, uint32_t addr)` :通过 ioctl 初始化 I2C 控制器（设置总线号、速率 100kHz、主机模式、SDA hold 比 50%）
- `int32_t i2c_close(int fd)` :关闭 I2C 设备文件描述符
- `int32_t i2c_read(int fd, struct i2c_data_s* data_in, uint8_t* read_buf)` :通过 ioctl I2C_CMD_READ 从设备读取数据（先发送偏移量再读），内部创建数据副本避免修改调用方参数
- *设计意图：i2cdriver 面向 `/dev/i2c` 字符设备驱动，仅暴露读操作接口（写操作由 i2cbusses 层的 busctl_i2c_write 通过 mdbctl 实现）。I2C_CMD_WRITE 的 ioctl 魔数和 `struct i2c_write_data_s` 已在头文件中定义但尚未封装为函数，预留了写操作扩展空间。*

### hisportdriver.h
- `int32_t hisport_open(void)` :打开 `/dev/hisport` 设备节点，返回文件描述符
- `int32_t hisport_init(int fd)` :通过 ioctl 初始化 HiSport 控制器（总线数 128、寄存器数 10、标志位 2、发送/接收/标志寄存器地址、最大批量/数据长度等默认参数）
- `int32_t hisport_close(int fd)` :关闭 HiSport 设备文件描述符
- `int32_t hisport_read(int fd, struct hisport_data_s* data_in)` :通过 ioctl HISPORT_CMD_READ 从 HiSport 设备读取数据，内部创建数据副本避免修改调用方参数
- *设计意图：hisportdriver 是华为自研 HiSport 低速总线的用户态驱动封装。与 i2cdriver 的接口风格一致（open/init/close/read），保持对称性。HiSport 的 `struct hisport_data_s` 比 I2C 的 `struct i2c_data_s` 更精细：区分偏移量宽度和数据宽度、支持读写标志、读/写计数、延时等，反映了 HiSport 协议的复杂性。*

### i2cbusses.h
- `void free_adapters(struct i2c_adap* adapters)` :释放 `gather_i2c_busses` 返回的适配器链表内存
- `int lookup_i2c_bus(const char* i2cbus_arg)` :解析 I2C 总线参数（支持数字编号和 "i2c-N" 名称两种格式，最大 0xFFFFF）
- `int parse_i2c_address(const char* address_arg)` :解析 I2C 设备地址参数（合法范围 0x03-0x77）
- `int open_i2c_dev(int i2cbus, char* filename, size_t size, int quiet)` :按 `/dev/i2c/N` 和 `/dev/i2c-N` 两种路径尝试打开 I2C 设备节点
- `int set_slave_addr(int file, int address, int force)` :通过 ioctl(I2C_SLAVE/I2C_SLAVE_FORCE) 设置从设备地址
- `int i2c_parse_i2c_address(const char* address_arg)` :同上 parse_i2c_address 的重复声明（历史遗留）
- `int mdbctl_smbus_read_byte(int i2cbus, int addr)` :通过 mdbctl 调用框架 BlockIO.Read 接口读取一个字节
- `int mdbctl_smbus_read_byte_data(int i2cbus, int addr, uint8_t command)` :通过 mdbctl 调用框架 BlockIO.Read 接口读取指定命令的一个字节数据
- `int print_i2c_busses(void)` :通过 mdbctl 的 `lsobj I2c` 列出 MDS 框架管理的所有 I2C 总线
- `int busctl_i2c_read(int i2cbus, int addr, unsigned short len, unsigned char* buf)` :通过 mdbctl BlockIO.Read 接口读取指定长度的数据
- `int busctl_i2c_write(int i2cbus, int addr, unsigned short len, unsigned char* buf)` :通过 mdbctl BlockIO.Write 接口写入指定长度的数据
- `int busctl_i2c_write_read(int i2cbus, int addr, unsigned short write_len, unsigned char* write_buf, unsigned short read_len, unsigned char* read_buf)` :通过 mdbctl BlockIO.WriteRead 接口先写后读
- `void debug_print(const char* format, ...)` :条件输出调试日志（受全局 `DEBUG_MODE` 控制）
- *设计意图：i2cbusses 是高层工具函数层，提供 I2C 总线管理的完整生命周期函数（发现、查找、打开、地址设置、读写）。它将底层有两种实现路径：（1）传统的 Linux i2c-dev ioctl 路径（open_i2c_dev/set_slave_addr），（2）openUBMC 特有的 mdbctl popen 路径（busctl_i2c_* 系列），后者通过 shell 调用 MDS 框架的 Lua 服务完成实际 IO，避免直接操作 `/dev` 节点时的权限和并发问题。`gather_i2c_busses` 声明但未在源码中实现，可能依赖外部链接或尚未合入。*

### smbus.h
- `extern __s32 i2c_smbus_access(...)` :底层 SMBus 访问原语（通过 ioctl I2C_SMBUS 实现）
- `extern __s32 i2c_smbus_write_quick(...)` :SMBus Quick 命令（仅发地址位，无数据）
- `extern __s32 i2c_smbus_read_byte(...)` :SMBus 读字节（无命令码）
- `extern __s32 i2c_smbus_write_byte(...)` :SMBus 写字节（无命令码）
- `extern __s32 i2c_smbus_read_byte_data(...)` :SMBus 读字节数据（带命令码）
- `extern __s32 i2c_smbus_write_byte_data(...)` :SMBus 写字节数据（带命令码）
- `extern __s32 i2c_smbus_read_word_data(...)` :SMBus 读字数据
- `extern __s32 i2c_smbus_write_word_data(...)` :SMBus 写字数据
- `extern __s32 i2c_smbus_process_call(...)` :SMBus 过程调用（写2字节+读2字节）
- `extern __s32 i2c_smbus_read_block_data(...)` :SMBus 读块数据（最大32字节）
- `extern __s32 i2c_smbus_write_block_data(...)` :SMBus 写块数据
- `extern __s32 i2c_smbus_read_i2c_block_data(...)` :I2C 块读（SMBus 包装的 I2C 块传输）
- `extern __s32 i2c_smbus_write_i2c_block_data(...)` :I2C 块写
- `extern __s32 i2c_smbus_block_process_call(...)` :SMBus 块过程调用
- *设计意图：smbus.h 是标准 i2c-tools 的 SMBus 协议层声明，完整定义了 SMBus 2.0 规范的所有传输类型。声明为 `extern` 但没有在 bus_tools 源码中给出实现（实际编译时可能链接外部的 `libi2c` 库或内核实现）。当前 i2cdetect/i2ctransfer/hisportdetect 均未调用这些函数，它们走的是 i2cdriver ioctl 路径或 mdbctl popen 路径。smbus.h 在此组件中的存在更多是作为标准接口预留。*

## 4. 数据流

### 4.1 I2C 设备扫描数据流 (i2cdetect)

```
用户 CLI 调用: i2cdetect [-a] I2CBUS [FIRST LAST]
  │
  ├─► main() 解析参数 (flags: -a/-l/-V/-D, bus, range)
  │
  ├─► scan_i2c_bus()  ──────────────────────────────────────────────┐
  │     │                                                            │
  │     ├─► i2c_open() ─────► open("/dev/i2c", O_RDWR)              │
  │     ├─► i2c_init() ─────► ioctl(fd, I2C_CMD_INIT, &init_data)   │  ioctl 路径 
  │     │                       参数: speed=100kHz, 主机模式          │  (内核驱动)
  │     │                                                            │
  │     └─► 对每个地址 (0x00-0x7F, 16列每行):                        │
  │            prepare_i2c_params()  构建 I2C 传输包                  │
  │              └─► 尝试 offset_width=0..4 多种偏移量宽度探测        │
  │                   i2c_read(fd, &read_params, buf)                │
  │                     └─► ioctl(fd, I2C_CMD_READ, &data_copy)      │
  │                                                            ◄────┘
  │     ├─► 输出16进制的扫描结果表格到 stdout
  │     └─► i2c_close()
  │
  └─► exit(0)
```

### 4.2 I2C 消息传输数据流 (i2ctransfer)

```
用户 CLI 调用: i2ctransfer I2CBUS w1@0x50 0x64 r8
  │
  ├─► main() 解析 DESC 描述符和数据
  │     状态机: PARSE_GET_DESC ↔ PARSE_GET_DATA
  │     构建 struct i2c_msg 数组 (含 addr, flags, len, buf)
  │
  ├─► mdbctl_handle_msgs()
  │     │
  │     ├─► msg.flags & I2C_M_RD:
  │     │     └─► busctl_i2c_read()
  │     │           └─► popen("mdbctl ... call I2c_N bmc.kepler.Bus.BlockIO Read ...")
  │     │                 解析返回的 "[val1,val2,...]" 格式数据
  │     │
  │     ├─► msg.flags == 0 && next.msg.flags & I2C_M_RD:
  │     │     └─► busctl_i2c_write_read()                          ← mdbctl popen 路径
  │     │           └─► popen("mdbctl ... call I2c_N bmc.kepler.Bus.BlockIO WriteRead ...")
  │     │                 解析返回的 "[val1,val2,...]" 格式数据
  │     │
  │     └─► msg.flags == 0 (纯写):
  │           └─► busctl_i2c_write()
  │                 └─► popen("mdbctl ... call I2c_N bmc.kepler.Bus.BlockIO Write ...")
  │                       检查返回是否为空行（成功标志）
  │
  ├─► print_msgs() 输出读取结果到 stdout
  └─► exit(0)
```

### 4.3 HiSport 设备扫描数据流 (hisportdetect)

```
用户 CLI 调用: hisportdetect [-a] HISPORTBUS [FIRST LAST]
  │
  ├─► main() 参数处理
  │     状态机: INITIAL → PROCESSING_FLAGS → VALIDATING_BUS → CHECKING_RANGE → EXECUTING_COMMAND
  │
  ├─► dispatch_operation(OPERATION_SCAN)
  │     └─► execute_bus_scanning()
  │           │
  │           ├─► set_bus_accessibility(bus, false)  ──────────────┐
  │           │     └─► popen("mdbctl ... call Hisport_N           │
  │           │              bmc.kepler.Bus SetAccessibility ...") │ mdbctl popen 路径
  │           │                                                     │ (设置总线不可访问,
  │           ├─► hisport_open() ───► open("/dev/hisport", O_RDWR) │  防止并发冲突)
  │           ├─► hisport_init() ───► ioctl(fd, HISPORT_CMD_INIT)  │
  │           │                                                     │
  │           ├─► execute_recursive_scan()  ─────────────────────┐  │
  │           │     └─► 对每个地址探测不同的 offset_width(0..4):  │  │
  │           │           probe_device_presence()                 │ ioctl 路径
  │           │             └─► hisport_read()                    │ (内核驱动)
  │           │                   └─► ioctl(fd, HISPORT_CMD_READ) │  │
  │           ├─► 输出16进制扫描结果表格到 stdout               ◄─┘  │
  │           │                                                     │
  │           ├─► hisport_close()                                   │
  │           └─► set_bus_accessibility(bus, true)   ───────────────┘
  │                 └─► popen("mdbctl ... SetAccessibility true")    (恢复总线可访问)
  │
  └─► exit(0)
```

### 4.4 关键设计模式

- **双路径读写**：ioctl 直接驱动路径（用于设备扫描检测）和 mdbctl popen 框架路径（用于生产级 BlockIO 读写），两条路径服务于不同场景。
- **多偏移量宽度探测**：`i2cdetect` 和 `hisportdetect` 检测设备时，并不假设固定的寄存器偏移宽度，而是依次尝试 offset_width=0 到 4（i2cdetect: 0..4, hisportdetect: 0..4），只要任意一个宽度能成功读取就认为设备存在。这解决了不同 I2C/HiSport 设备协议中偏移量字节数不统一的问题。
- **总线可访问性闸门**：`hisportdetect` 在扫描前后分别通过 mdbctl 设置总线的 SetAccessibility（false/true），防止扫描期间其他模块通过 MDS 框架访问同一总线导致冲突。

## 5. 依赖关系

```
← ..
← dirent.h
← errno.h
← fcntl.h
← hisportdriver.h
← i2c/smbus.h
← i2cbusses.h
← i2cdriver.h
← limits.h
← linux/i2c-dev.h
← linux/i2c.h
← linux/types.h
← stdarg.h
← stdbool.h
← stdint.h
← stdio.h
← stdlib.h
← string.h
← strings.h
← sys/ioctl.h
← sys/param.h
← sys/stat.h
← sys/types.h
← unistd.h
← /dev/i2c (内核 I2C 字符设备驱动)
← /dev/hisport (内核 HiSport 字符设备驱动)
← /opt/bmc/skynet/lua + /opt/bmc/apps/mdbctl/service/mdbctl.lua (MDS 框架 mdbctl 运行时)
```

**下游消费者：**
- **qemu_mockup**：`qemu_mockup/src/lualib/mock/drivers/hisport/` 中引用了 `hisportdriver.h` 的接口，用于 HiSport 设备的虚拟化模拟。
- **开发者调试**：i2cdetect、i2ctransfer、hisportdetect 工具本身是面向开发/调试场景的命令行工具，被 BMC 固件开发者和硬件调试工程师直接使用。

**外部运行时依赖：**
- `/dev/i2c` 和 `/dev/hisport` 内核驱动设备节点必须存在且具有读写权限。
- MDS 框架必须已加载，`mdbctl.lua` 路径有效，并且对应的 I2C/HiSport 总线对象已在 MDS 框架中注册。

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| MDBCTL 路径 | `/opt/bmc/skynet/lua /opt/bmc/apps/mdbctl/service/mdbctl.lua` | 编译期宏 | i2cbusses.c/hisportdetect.c 中对 mdbctl 的调用路径，硬编码在 `#define` 中 |
| SYSTEM_MDBCTL_PATH | `source /etc/profile; /opt/bmc/skynet/lua /opt/bmc/apps/mdbctl/service/mdbctl.lua` | 编译期宏 | hisportdetect.c 专用，额外 `source /etc/profile` 以确保环境变量 |
| HISPORT_DEVICE_NAME | `/dev/hisport` | 编译期宏 | HiSport 设备节点路径 |
| DEVICE_NAME | `/dev/i2c` | 编译期宏 | I2C 设备节点路径 |
| I2C 速率 (speed) | 100 | 编译期常量 | i2c_init() 中的 I2C 总线速率（kHz） |
| I2C SDA hold 比率 | 50 | 编译期常量 | i2c_init() 中的 SDA 保持时间比率 |
| I2C timeout | 100ms | 编译期常量 | i2cdetect.c 中每次 i2c_read 的超时时间 |
| I2C 重试次数 | 1 | 编译期常量 | i2cdetect.c 中读操作的重试次数 |
| HiSport 总线编号 | 128 | 编译期常量 | hisport_init() 中的 bus_num |
| HiSport 寄存器编号 | 10 | 编译期常量 | hisport_init() 中的 reg_num |
| HiSport 标志位编号 | 2 | 编译期常量 | hisport_init() 中的 flag_num |
| HiSport 发送寄存器地址 | 0x00 | 编译期常量 | hisport_init() 中的 send_reg_addr |
| HiSport 接收寄存器地址 | 0x10 | 编译期常量 | hisport_init() 中的 recv_reg_addr |
| HiSport 标志寄存器地址 | 0x1A | 编译期常量 | hisport_init() 中的 flag_reg_addr |
| HiSport 最大批量长度 | 2 | 编译期常量 | hisport_init() 中的 max_batch_len |
| HiSport 最大数据长度 | 1024 | 编译期常量 | hisport_init() 中的 max_data_len |
| HiSport 最大偏移量宽度 | 2 | 编译期常量 | hisport_init() 中的 max_offset_width |
| HiSport 最大长度宽度 | 2 | 编译期常量 | hisport_init() 中的 max_length_width |
| 默认扫描起始地址 | 0x03 (I2C) / 0x00 (HiSport) | 编译期常量 | 未指定范围时的起始地址 |
| 默认扫描结束地址 | 0x77 (I2C) / 0xFF (HiSport) | 编译期常量 | 未指定范围时的结束地址 |
| permissions.ini 安装路径 | `usr/sbin/i2cdetect`, `usr/sbin/i2ctransfer`, `usr/sbin/hisportdetect` | 打包配置 | 三个工具的安装目录和权限均为 755，root:root |
| I2C_RDRW_IOCTL_MAX_MSGS | (内核定义) | 内核头文件 | i2ctransfer 单次最多传输的消息数 |

注：所有配置项均为编译期宏或常量，不支持运行时配置。HiSport 初始化参数在 `hisport_init()` 中硬编码且无法从命令行覆盖。

## 7. 已实现创新点

1. **MDS 框架桥接总线访问 [PATENT:mdbctl-bus-bridge]**
   在传统 Linux i2c-tools 仅支持 `/dev/i2c` 直接 ioctl 的基础上，新增了通过 `popen("mdbctl ...")` 调用 MDS 框架 Lua 服务进行总线读写的路径。`busctl_i2c_read/write/write_read` 系列函数将 I2C 操作转换为对 `bmc.kepler.Bus.BlockIO` 接口的调用，使工具能在 openUBMC 的 MDS 组件模型下工作，享受框架提供的权限控制和总线管理能力。

2. **多偏移量宽度自适应探测 [PATENT:offsetwidth-adaptive-probe]**
   `i2cdetect` 和 `hisportdetect` 在扫描设备时，不假设设备的寄存器偏移量固定字节数，而是顺序尝试 offset_width=0 到 4（即0到4字节偏移量），任意一种宽度能成功读取即判定设备存在。此设计解决了不同 I2C 设备（如 EEPROM 用2字节偏移、温度传感器用1字节偏移）协议差异导致的检测兼容性问题。

3. **总线可访问性闸门 [PATENT:bus-accessibility-gate]**
   `hisportdetect` 在扫描前通过 mdbctl 调用 `SetAccessibility false` 禁用框架侧对目标总线的访问，扫描完成后恢复为 `true`。这种"开门-关门"模式在设备扫描这种独占性操作期间，避免了 MDS 框架内其他组件（如 sensor、thermal_mgmt）访问同一总线导致的竞态冲突。

4. **状态机命令行解析 [PATENT:statemachine-argparse]**
   `hisportdetect` 使用显式状态机（`argument_processing_state_t`，含 INITIAL/PROCESSING_FLAGS/VALIDATING_BUS/CHECKING_RANGE/EXECUTING_COMMAND/ERROR 六种状态）处理命令行参数，而非传统的 if-else 链式解析。状态机每个状态仅处理当前阶段的逻辑，使参数处理流程结构清晰、易于扩展新的命令行选项。

5. **Write-Read 组合传输的自动合并优化 [PATENT:write-read-auto-merge]**
   `i2ctransfer` 中的 `mdbctl_handle_msgs` 能够识别相邻的"写消息+读消息"对（msg[i].flags==0 且 msg[i+1].flags & I2C_M_RD），将其合并为单次 `busctl_i2c_write_read()` 调用，而非拆分为两次独立传输。这避免了 I2C 总线上的 Stop-Start 间隙，匹配了常见设备（如 EEPROM）"先发偏移量再读数据"的访问模式，减少往返延迟。

## 8. 设计局限与改进方向

- **mdbctl 路径硬编码**：`MDBCTL` 和 `SYSTEM_MDBCTL_PATH` 宏硬编码了 mdbctl 调用命令，且两个文件使用了不同的路径格式（是否 source /etc/profile）。改进方向：改为从环境变量或配置文件读取 mdbctl 路径，或通过共享头文件统一定义。

- **hisport_init 参数无法覆盖**：HiSport 驱动初始化参数（总线数、寄存器地址、数据长度等）在 `hisport_init()` 中硬编码，无法通过命令行参数调整。改进方向：增加命令行选项或配置文件支持，允许高级用户根据实际硬件调整。

- **i2cdetect mode 参数无实际效果**：`-r` (MODE_READ) 和 `-q` (MODE_QUICK) 标志被解析但 `scan_i2c_bus()` 中直接 `(void)mode` 忽略，始终使用读模式检测。改进方向：实现 Quick 模式（仅发地址不读数据），或移除无效选项。

- **smbus.h 无实现**：`smbus.h` 声明了完整的 SMBus 协议函数集但无对应的 `.c` 实现文件，函数实现依赖外部 `libi2c` 库。如果在不包含该库的环境中编译可能链接失败。改进方向：明确依赖关系或提供内部实现。

- **/dev/ttyS0 硬编码日志**：`i2cdetect` 和 `hisportdetect` 在操作执行前向 `/dev/ttyS0` 写入日志，但未检查串口设备是否存在或有权限。改进方向：改为 syslog 或标准错误输出。

- **错误处理不够精细**：函数返回统一的 `-1`（失败）和 `0`（成功），未区分不同的错误原因（设备不存在、权限不足、超时等）。改进方向：定义有意义的错误码枚举，方便上层调用者根据错误类型决策。

- **无单元测试覆盖**：CI 配置中 `ut: false` 且源码中无 test 目录。改进方向：为 i2cbusses 工具函数（地址解析、查找等纯逻辑函数）添加单元测试。

- **并发安全性**：`mdbctl_handle_msgs` 对同一总线的多个消息是串行调用 mdbctl 的，但没有跨进程的锁机制。如果多个 `i2ctransfer` 实例同时操作同一总线，可能出现竞态。改进方向：在 mdbctl 层面增加总线级锁，或由上层组件负责互斥。
