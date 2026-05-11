# openUBMC — AI 可读性索引

> 基于 ~66 个组件的结构化索引，支持功能查询、专利挖掘、框架流程梳理三种场景。
> 详细组件文档在 `.claude/components/`，跨组件流程在 `.claude/flows/`。

## 项目架构（4 层模型）

```
┌──────────────────────────────────────┐
│  Northbound (北向)                    │  ← webui, ipmi_mgmt, vnc_proxy, irc_client
│  HTTP/Redfish/IPMI/KVM/VNC/IRC       │
├──────────────────────────────────────┤
│  MDS Framework (业务框架)             │  ← power_mgmt, thermal_mgmt, chassis, bios,
│  业务组件 + MDB 接口 + ORM + 信号     │     event_mgmt, sensor_mgmt, account, storage...
├──────────────────────────────────────┤
│  MDB Interface (资源协作标准)          │  ← mdb_interface (D-Bus 接口模型定义)
│  bmc.<domain>.<Resource>             │
├──────────────────────────────────────┤
│  Device Interface (南向)              │  ← bcal, component_drivers, general_hardware
│  I2C/SPI/PCIe/GPIO 驱动抽象          │
└──────────────────────────────────────┘
```

## 按功能域查找

| 功能域 | 核心组件 | 一句话职责 | 文档 |
|--------|---------|-----------|------|
| **框架与基础设施** | infrastructure | CI/CD 工具链、构建系统、代码生成 | [md](.claude/components/infrastructure.md) |
| | mdb_interface | MDS 接口模型定义库，D-Bus 资源协作标准 | [md](.claude/components/mdb_interface.md) |
| | libmcpp | C++ 框架基础库（日志/容器/序列化/DBus） | [md](.claude/components/libmcpp.md) |
| | libipmi | IPMI 协议栈 C++ 库（消息编解码/传输层） | [md](.claude/components/libipmi.md) |
| **传感器与监控** | sensor_mgmt | 传感器全生命周期管理（采集/阈值/告警/SDR） | [md](.claude/components/sensor_mgmt.md) |
| | sensor | 传感器对象模型与硬件抽象层 | [md](.claude/components/sensor.md) |
| | thermal_mgmt | 风扇/液冷泵/关断阀调速控制与散热策略 | [md](.claude/components/thermal_mgmt.md) |
| | devmon | 设备监控守护进程（CSR 寄存器轮询） | [md](.claude/components/devmon.md) |
| | observability | BMC 可观测性框架（日志/指标/追踪） | [md](.claude/components/observability.md) |
| **电源管理** | power_mgmt | PSU 全生命周期管理、双路供电、PDU 配电 | [md](.claude/components/power_mgmt.md) |
| **计算资源** | compute_mgmt | CPU/内存/PMU 建模与 Metric 采集 | [md](.claude/components/compute_mgmt.md) |
| | bios | BIOS 固件全生命周期管理（升级/配置/恢复） | [md](.claude/components/bios.md) |
| **硬件管理** | bcal | BMC 芯片抽象层（I2C/SPI/CAN/GPIO） | [md](.claude/components/bcal.md) |
| | general_hardware | 单板/插卡/FPGA/CPLD/VRD/Retimer 管理 | [md](.claude/components/general_hardware.md) |
| | component_drivers | PCIe 板卡驱动框架与协议栈（NCSI/MCTP） | [md](.claude/components/component_drivers.md) |
| | pcie_device | PCIe 拓扑管理与 RAS 告警 | [md](.claude/components/pcie_device.md) |
| | bus_tools | I2C/SMBus 总线调试工具集 | [md](.claude/components/bus_tools.md) |
| **存储** | storage | RAID/控制器/物理盘/逻辑卷/NVMe 管理 | [md](.claude/components/storage.md) |
| **网络** | network_adapter | 网卡适配器管理（BMA 代理/SML 抽象） | [md](.claude/components/network_adapter.md) |
| | lsw | 交换机芯片管理与 VLAN 配置 | [md](.claude/components/lsw.md) |
| **事件管理** | event_mgmt | 事件收集/过滤/聚合/转发/日志持久化 | [md](.claude/components/event_mgmt.md) |
| **机框管理** | chassis | 机框全生命周期（电源/散热/定位/资产） | [md](.claude/components/chassis.md) |
| | fructrl | FRU 控制（上电/复位/NMI/电源按钮） | [md](.claude/components/fructrl.md) |
| | frudata | FRU 数据读写（EERPOM/IPMI） | [md](.claude/components/frudata.md) |
| | rack_mgmt | 机架级管理（整机架电源/散热策略） | [md](.claude/components/rack_mgmt.md) |
| **账号与安全** | account | BMC 账号管理与认证子系统（本地/LDAP/Kerberos） | [md](.claude/components/account.md) |
| | iam_lite | 轻量级 IAM（RBAC/登录规则/证书认证） | [md](.claude/components/iam_lite.md) |
| | spdm | SPDM 协议实现（组件认证/完整性度量） | [md](.claude/components/spdm.md) |
| **固件升级** | bmc_upgrade_mgmt | BMC 固件升级框架（升级包管理/闪存/回滚） | [md](.claude/components/bmc_upgrade_mgmt.md) |
| **制造测试** | manufacture | 装备测试框架（DFT/老化/功能验证） | [md](.claude/components/manufacture.md) |
| **数据同步** | bmc_datasync | BMC 间数据同步（CAN 总线/心跳/远程访问） | [md](.claude/components/bmc_datasync.md) |
| | active_standby_mgmt | 主备 BMC 切换管理 | [md](.claude/components/active_standby_mgmt.md) |
| **北向接口** | webui | BMC 前端 Web 管理界面（Vue3/TypeScript） | [md](.claude/components/webui.md) |
| | ipmi_mgmt | IPMI 协议栈守护进程（UDP/RMCP+） | [md](.claude/components/ipmi_mgmt.md) |
| | vnc_proxy | VNC 远程桌面代理 | [md](.claude/components/vnc_proxy.md) |
| | irc_client | IRC 远程控制客户端 | [md](.claude/components/irc_client.md) |
| | lcd_console | LCD 面板显示与控制 | [md](.claude/components/lcd_console.md) |
| **外部集成** | ansible_plugin | Ansible 自动化插件 | [md](.claude/components/ansible_plugin.md) |
| | nagios_plugin | Nagios 监控插件 | [md](.claude/components/nagios_plugin.md) |
| | zabbix_plugin | Zabbix 监控插件 | [md](.claude/components/zabbix_plugin.md) |
| **其他** | cmdlets_plugin | PowerShell Cmdlets 插件 | [md](.claude/components/cmdlets_plugin.md) |
| | qemu | QEMU 虚拟化平台 | [md](.claude/components/qemu.md) |
| | roottfs_user | rootfs 用户空间定制 | [md](.claude/components/rootfs_user.md) |

## 按架构层次查找

| 层次 | 组件列表 |
|------|---------|
| **Device Interface (南向驱动)** | bcal, component_drivers, general_hardware |
| **MDS Framework (框架核心)** | infrastructure, mdb_interface, libmcpp, libipmi, libirc, libroute_mapper |
| **MDS Framework (业务组件)** | power_mgmt, thermal_mgmt, chassis, bios, sensor_mgmt, event_mgmt, compute_mgmt, account, storage, network_adapter, pcie_device, sensor, devmon, fructrl, frudata, rack_mgmt, rackmount, bmc_upgrade_mgmt, bmc_datasync, active_standby_mgmt, iam_lite, spdm, dcmid, lsw, hica, bus_tools, manufacture, observability, lcd_console, profile_schema, vpd, rootfs_user, openubmc_profiles, openubmc_dsl_rulepack, software-center-config, ccf_openubmc, bingo, web_online_help |
| **Northbound (北向接口)** | webui, ipmi_mgmt, vnc_proxy, irc_client |
| **外部集成插件** | ansible_plugin, nagios_plugin, zabbix_plugin, cmdlets_plugin |
| **虚拟化/模拟** | qemu, qemu_mockup |

## 跨组件流程索引

| 流程 | 文档 | 涉及核心组件 |
|------|------|-------------|
| BMC 启动初始化 | [bmc_initialization.md](.claude/flows/bmc_initialization.md) | infrastructure, mdb_interface, manifest |
| 服务器开机 | [power_on_sequence.md](.claude/flows/power_on_sequence.md) | power_mgmt, chassis, bios, ipmi_mgmt |
| 固件升级 | [firmware_upgrade.md](.claude/flows/firmware_upgrade.md) | bmc_upgrade_mgmt, storage, infrastructure |
| 传感器监控告警 | [sensor_monitoring.md](.claude/flows/sensor_monitoring.md) | sensor_mgmt, thermal_mgmt, event_mgmt |
| 事件处理链路 | [event_handling.md](.claude/flows/event_handling.md) | event_mgmt, ipmi_mgmt, webui |

## 关键目录

| 目录 | 说明 |
|------|------|
| `.claude/components/` | 组件 AI 索引文档（~57 篇） |
| `.claude/flows/` | 跨组件流程文档 |
| `.claude/scripts/` | 骨架提取脚本（extract_lua.py / extract_c.py / extract_json_schema.py） |
| `.claude/rules/` | 编码约定文档 |
| `docs/` | 项目文档 |
| `manifest/` | 组件清单与依赖声明 |
| `mdb_interface/json/intf/` | MDS 接口定义（JSON Schema） |

## 编码约定

详见 [.claude/rules/openubmc-conventions.md](.claude/rules/openubmc-conventions.md)

- **Lua**: `require 'xxx'`, `function M:method()`, `return singleton(module)`
- **C/C++**: `#include "local.h"` vs `#include <mc/engine.h>`, Meson 构建
- **MDS**: `mds/model.json`, `bmc.<domain>.<Resource>`, `baseType`/`readOnly`/`default`

## AI 使用指引

### 功能查询模式
1. 在本文件"按功能域查找"表中定位目标组件
2. 打开对应 `.claude/components/<name>.md` 查看第 2 节（接口）和第 3 节（模块）
3. 按文件路径直接 Read 源码

### 专利挖掘模式
1. 搜索 `[PATENT:` 标注：`grep -rn '\[PATENT:' .claude/components/`
2. 查看组件文档第 7 节（已实现创新）和第 8 节（改进方向）
3. 汇总报告见 `PATENTS.md`

### 框架流程梳理模式
1. 先读本文件了解 4 层架构
2. 读对应流程文档（`.claude/flows/`）了解端到端数据流
3. 读组件文档第 4 节（数据流）和第 5 节（依赖关系）

### 文档更新
代码变更后，运行骨架 diff 检测受影响小节：
```bash
python .claude/scripts/diff_update.py <component_dir> --baseline .claude/components/<name>.json
```
