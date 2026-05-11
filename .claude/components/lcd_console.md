---
component: lcd_console
layer: mds_framework
category: application
deps: [common.bus_common, common.i2c, incontrol.operate_task, iserial_display.client, iserial_display.service, mc.class, mc.context, mc.logging, monitor.monitor_task, net.network_task, product.product_task, selinfo.events_task, sysinfo.cpu.cpu_task, sysinfo.memory.memory_task, sysinfo.power.power_task]
consumed_by: [无下游消费者，叶子应用，直接驱动 LCD 串行显示屏硬件]
primary_lang: [lua]
---

# lcd_console -- 串行显示屏数据采集与指令交互应用

## 1. 职责概述

`lcd_console`（运行时注册为 `iserial_display` 服务）为 BMC 串行 LCD 显示屏的数据采集与指令交互应用。周期性从 BMC 各子系统采集产品、网络、CPU、内存、电源、传感器、事件告警等信息，通过 I2C 总线发送到串行屏幕展示。同时支持双向通信：从屏幕读取用户操作指令，执行 BMC 重启、风扇模式切换、日志回传控制。可选配置 I2C / SPI / UART 协议（当前仅实现 I2C）及多板卡适配（common / openUBMC / S920H20 / S920X20）。

## 2. 对外接口

| 接口名 | 方向 | 说明 |
|--------|------|------|
| iserial_display | 导出 | skynet 服务，接收 `CMD.exit()`，入口为 `src/service/main.lua` |
| bus_common | 内部 | 总线抽象层，提供 `send(map)` / `read(len)` / `send_log_tail()`，委托到 i2c 实现 |
| i2c | 内部 | I2C 协议实现：语义键到控件名映射、byte-array 编码、I2C 读写（0x58 地址）、日志分片传输 |
| operate_task | 内部 | 反向控制通道：从 I2C 读命令帧，执行 BMC 重启 / 风扇模式 / 日志回传 |
| monitor_task | 内部 | 健康数据：传感器温度（CPU/磁盘/进风）、FRU 电源状态、风扇最大转速 |
| network_task | 内部 | 网络数据：IPv4 地址、子网掩码、网关、MAC |
| product_task | 内部 | 产品数据：名称、序列号、制造商、资产标签、BMC/BIOS 版本 |
| events_task | 内部 | 事件告警：历史事件(SEL) + 活跃告警(Alarm) 各最多 7 条 |
| cpu_task | 内部 | CPU 数据：双路 CPU 名称、制造商、型号、序列号 |
| memory_task | 内部 | 内存数据：在位内存条属性 + 总容量 |
| power_task | 内部 | 电源数据：双路 PSU 属性 + 实时输入功率 |

## 3. 内部模块

```
src/lualib/
├── iserial_display_app.lua   # 主编排器：pcall 保护依次启动 8 个 task 的协程循环
├── common/
│   ├── bus_common.lua        # 协议无关总线抽象（委托到 i2c，切换 SPI/UART 扩展点）
│   └── i2c.lua               # I2C 实现：DISPLAY_KEY_MAP 语义映射 + encode 编码 + I2C 读写
├── incontrol/operate_task.lua # 反向控制：滑动窗口扫描 0x07 命令帧并分发
├── monitor/monitor_task.lua  # 健康监控面板
├── net/network_task.lua      # 网络状态面板
├── product/product_task.lua  # 产品信息面板
├── selinfo/events_task.lua   # 事件告警面板
└── sysinfo/
    ├── cpu/cpu_task.lua      # CPU 信息面板
    ├── memory/memory_task.lua # 内存信息面板
    └── power/power_task.lua  # 电源信息面板

src/service/main.lua          # 入口：启动 sd_bus → 注册 iserial_display → 创建 app 实例
gen/iserial_display/
├── service.lua               # [生成] 服务基类（继承 mc.service_app_base）
├── client.lua                # [生成] MDB 客户端（17 个接口的 Get/Foreach/Subscribe）
└── json_types/*.lua          # [生成] 各接口 JSON 类型定义
```

### 关键函数及设计意图

| 模块 | 关键函数 | 行号 | 设计意图 |
|------|----------|------|----------|
| iserial_display_app | `init()` → `iserial_display_task()` | :19/:25 | 主编排器，pcall 隔离各 task，任一异常不影响其他 |
| main | `CMD.exit()` | :23 | skynet 服务入口，接管 lua 消息分派 |
| bus_common | `send/read/send_log_tail` | :6/:11/:16 | 协议无关抽象层，task 不感知物理协议 |
| i2c | `encode_by_map` | :118 | 控件名="值" 字符串编码为 byte-array，尾部追加 3 字节 0xFF 帧分隔 |
| i2c | `write_to_i2c` / `read_from_i2c` | :150/:160 | I2C_8 总线读写，设备地址 0x58 |
| i2c | `send_file_tail_chunks` | :184 | 读 /var/log/bmccom.dat 尾部，50 字节分片，首/中/末+序号标记 |
| i2c | `send(semantic_map)` | :264 | 对外语义接口：语义键→控件名映射→编码→I2C 写入 |
| operate_task | `get_and_send_data` | :76 | 读 I2C 64 字节，滑动窗口匹配 `[0x07,type,action,0xFF]`，分发 3 种控制指令 |
| monitor_task | `get_data` | :15 | 采集 CPU/磁盘/进风口温度（CPU 取双路最大值）+ FRU 电源状态 + 风扇最大转速 |
| network_task | `get_data` | :15 | 采集 IPv4(IP/掩码/网关) + MAC |
| product_task | `get_data` | :16 | 采集产品名 + FRU 数据(序列号/制造商/标签) + BMC/BIOS 版本 |
| events_task | `get_data` | :21 | GetEventList(7 条) + GetAlarmList(7 条)，提取 Severity/Time/Code/Desc |
| cpu_task | `get_data` | :15 | 双路 CPU 名称/制造商/型号/序列号 |
| memory_task | `get_data` | :12 | 遍历在位条取属性，累计总容量 MiB |
| power_task | `get_data` | :15 | 双路 PSU 属性 + InputPowerWatts |

所有 task 遵循统一模式：`get_data()` 返回语义键值 map，`get_and_send_data()` fork 协程循环（间隔 60 ticks ~6s，operate 为 5 ticks），以 xpcall 保护调用 `bus_common.send(data)`。

## 4. 数据流

```
上报: MDB 接口 → client Get*/Foreach* → task.get_data() 语义map
      → bus_common.send → i2c.send(build_display_map→encode→write)
      → I2C(addr=0x58) → LCD 显示屏

反向: LCD → I2C → operate_task 读 64B → 匹配 [0x07,type,action,0xFF]
      → type=1: GracefulReset / type=2: SetSmartCoolingMode / type=3: send_file_tail_chunks
```

## 5. 依赖关系

```
← skynet/skynet.manager（协程框架）
← mc.{class,context,logging,service_app_base,mdb*}（MC 框架）
← sd_bus, database, class.model（基础设施）
← iserial_display.{service,client,db,json_types*}（生成代码）
← MDB 接口 17 个: Processor, Memory(optional), Events, FruCtrl, EnergyMetric, Fan, Sensors,
     OnePower, Metrics, BlockIO, SystemControl, SystemsProduct, FruDataProduct,
     FirmwareInfo, CoolingConfig, EthernetInterfaces, Ipv4

下游消费者：无（叶子应用，直接驱动硬件）
```

## 6. 配置项

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| board_name | common | 板卡类型: common / openUBMC / S920H20 / S920X20（service.json） |
| protocol_name | i2c | 协议: i2c / spi / uart，仅 I2C 已实现（service.json） |
| I2C 设备地址 | 0x58 | 硬编码在 i2c.lua |
| I2C 总线路径 | /bmc/kepler/Bus/I2c/I2c_8 | 硬编码在 i2c.lua |
| 采集间隔 | 60*100 ticks (~6s) | 各 task，operate_task 为 5*100 ticks |
| 日志分片 | 50 字节/片, 最大 100KB | 硬编码在 i2c.lua |

## 7. 已实现创新点

- **语义键映射**：`DISPLAY_KEY_MAP` 将业务语义键（如 `product.name`）与屏幕控件名（`product.name.txt`）解耦，task 层不感知屏幕布局，布局变更无需改 task
- **统一 task 模式**：`get_data()` + `get_and_send_data()` 约定 + xpcall 保护，新增信息类型只需实现这两个函数即可集成
- **双向 I2C 通信**：operate_task 实现显示屏→BMC 反向控制，让 LCD 屏从信息展板升级为运维操作终端
- **协议抽象**：bus_common 薄抽象层，切换物理协议只需替换一行 require
- **日志分片传输**：首/中/末标记 + 序号 + 3B 0xFF 帧尾，确保接收端可靠重组

## 8. 设计局限与改进方向

- **协议不完整**：SPI/UART 未实现，建议工厂模式按配置动态加载；**硬编码多**：I2C 地址/路径/分片大小散落源码，建议收敛到配置文件
- **命令帧误触发风险**：`[0x07,*,*,0xFF]` 滑动窗口可能与数据巧合匹配，建议增加 CRC 或严格帧格式
- **无事件驱动**：全 task 固定间隔轮询，`client.lua` 已有 On*Changed 信号订阅可复用；**无故障恢复**：I2C 失败不重试不告警，建议增加重试+离线缓存
- **model.json 为空**：未定义 MDS 模型，补充后方可纳入血缘追踪；**内存信息片面**：仅取第一根在位条，混插场景不全
