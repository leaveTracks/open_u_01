---
component: zabbix_plugin
layer: vendor_plugin
category: 监控采集
deps: []
consumed_by: [Zabbix Server]
primary_lang: [XML]
---

# zabbix_plugin -- openUBMC Zabbix 监控模板插件

## 1. 职责概述

zabbix_plugin 是面向 openUBMC 受管设备的 Zabbix 监控模板插件包，以 Zabbix XML Template 形式交付。运维人员将其导入 Zabbix Server 后，即可通过 SNMP 协议对 openUBMC 设备进行监控，采集 CPU、内存、风扇、硬盘、电源、RAID 控制器、温度等关键硬件的健康状态和性能指标，并在异常时通过 Zabbix 触发器产生告警。同时提供设备资产信息（设备名、序列号、MAC 地址）的采集能力。

版本 1.2，兼容 Zabbix 3.4 / 4.0 / 5.0，支持 SNMP v2c 和 SNMP v3，许可协议为木兰宽松许可证 v2（MulanPSL v2）。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| SNMP GET / Discovery | 出向（Zabbix -> openUBMC） | SNMP v2c / v3 | 通过 SNMP 轮询 openUBMC MIB 节点，采集监控项和自动发现资源列表 |
| Zabbix Template Import | 入向（用户 -> Zabbix） | Zabbix XML v3.4 | 用户通过 Zabbix Web UI 导入 XML 模板文件，完成监控配置 |

## 3. 内部模块

```
zabbix_plugin/
├── README.md                        # 组件说明、兼容性信息
├── LICENSE                          # 木兰宽松许可证 v2
├── openUBMC Template V1.2.xml       # 主模板：监控项、自动发现、触发器、图表、宏
└── ValueMap V1.2.xml                # 独立值映射：枚举值到可读状态的映射表
```

模板（openUBMC Template V1.2.xml）内部分为以下逻辑单元：

**3.1 宏定义（Macros）**
- `{$SNMP_COMMUNITY}` -- SNMP 团体字，默认 `openUBMC12#$`
- `{$SNMP_PORT}` -- SNMP 端口，默认 `161`

**3.2 监控项（Items）** 共 16 项，按 Application 分组：

| Application | Items | 说明 |
|---|---|---|
| System | deviceName, deviceSerialNo, sysName, systemGuid, ethMACAddress | 设备资产信息，采集间隔 24h |
| System | presentSystemPower, peakPower, averagePower, powerConsumption | 电源功耗指标，单位 W / kWh |
| System | systemCpuUsage, systemMemUsage | BMC 自身 CPU/内存使用率（%） |
| System | systemDiskPartitionUsageThre | 磁盘分区使用率阈值（%） |
| System | systemHealth | 系统综合健康状态 |
| EntireStatus | cpuEntireStatus, fanEntireStatus, hardDiskEntireStatus, memoryEntireStatus, powerSupplyEntireStatus | 各类硬件整体健康状态 |

**3.3 自动发现规则（Discovery Rules）** 6 条，按 SNMP 表遍历子资源：

| 规则名 | 发现 OID（基路径） | 监控项原型 | 触发器原型 |
|---|---|---|---|
| cpuStatus | .1.3.6.1.4.1.2011.2.235.1.1.15.50 | 各 CPU 健康状态 | critical / major / minor |
| fanStatus | .1.3.6.1.4.1.2011.2.235.1.1.8.50 | 各风扇健康状态 | critical / major / minor |
| hardDiskStatus | .1.3.6.1.4.1.2011.2.235.1.1.18.50 | 各硬盘健康状态 | critical / major / minor |
| memoryStatus | .1.3.6.1.4.1.2011.2.235.1.1.16.50 | 各内存健康状态 | critical / major / minor |
| powerSupplyStatus | .1.3.6.1.4.1.2011.2.235.1.1.6.50 | 各电源健康状态 | critical / major / minor |
| raidControllerHealthStatus | .1.3.6.1.4.1.2011.2.235.1.1.36.50 | 各 RAID 卡健康状态 | major / minor（含位掩码判断） |

**3.4 触发器（Triggers）** 3 条全局触发器（不含原型）：

| 触发器名 | 表达式 | 优先级 |
|---|---|---|
| systemHealth Critical | systemHealth.last()=4 | 5 (Disaster) |
| systemHealth major | systemHealth.last()=3 | 4 (High) |
| systemHealth minor | systemHealth.last()=2 | 2 (Warning) |

**3.5 图表（Graphs）** 7 张性能趋势图：
averagePower, systemDiskPartitionUsageThre, peakPower, powerConsumption, presentSystemPower, systemCpuUsage, systemMemUsage

**3.6 值映射（Value Maps）**
ValueMap V1.2.xml 及模板内嵌定义了 21 个值映射表，覆盖各硬件健康状态（ok/minor/major/critical/absence/unknown）、RAID 控制器位掩码错误组合、无效 CPU/内存使用率、CCU 机柜传感器（门状态、液位、泄漏等）的标准化映射。

## 4. 数据流

```
openUBMC 设备(BMC)                  Zabbix Server                  运维人员
      │                                │                              │
      │  SNMP Agent 暴露 MIB 节点       │                              │
      │  1.3.6.1.4.1.2011.2.235.1.1.*  │                              │
      │◄───────────────────────────────│  SNMP GET (定期轮询)          │
      │  返回 数值 / 字符串 / 状态码    │                              │
      │───────────────────────────────►│                              │
      │                                │  值映射转换（状态码→可读文本） │
      │                                │  触发器表达式求值              │
      │                                │  图表数据聚合                  │
      │                                │──────────────────────────────►│ 仪表盘 / 告警通知
      │                                │◄──────────────────────────────│ 导入模板 XML
```

核心流程：
1. **模板导入**：运维人员将 openUBMC Template V1.2.xml 导入 Zabbix Server。
2. **自动发现**：Zabbix 通过 SNMP Discovery OID 遍历每类硬件的子资源表（CPU/风扇/硬盘/内存/电源/RAID），自动生成对应的 Item + Trigger。
3. **定时采集**：Zabbix 按 delay 配置向 openUBMC 设备发起 SNMP GET，轮询各监控项。
4. **告警判断**：触发器对采集值进行阈值/状态判断（如 last()=4 触发 critical），产生 event。
5. **可视化**：图表按 calc_fnc（avg/max）聚合历史数据，展示趋势。

## 5. 依赖关系

```
openUBMC 设备 (SNMP Agent)
    │
    │  SNMP v2c / v3
    ▼
zabbix_plugin (Zabbix Template XML)
    │
    │  XML Import
    ▼
Zabbix Server (3.4 / 4.0 / 5.0)
```

*本组件无内部组件依赖，完全自包含。运行依赖：openUBMC 设备已启用 SNMP Agent 并暴露私有 MIB；Zabbix Server 已安装且支持 SNMP 监控。*

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| {$SNMP_COMMUNITY} | openUBMC12#$ | string (Zabbix Macro) | SNMP 团体字/认证凭据 |
| {$SNMP_PORT} | 161 | integer (Zabbix Macro) | openUBMC 设备 SNMP Agent 端口 |
| 监控项 delay | 600s（大部分）/ 86400s（资产类） | interval | SNMP 轮询间隔，资产信息 24h 一次 |
| 历史保留 history | 90d（指标类）/ 30d（资产类） | duration | 详细历史数据保留时长 |
| 趋势保留 trends | 365d（数值类）/ 0（文本类） | duration | 趋势聚合数据保留时长 |

## 7. 已实现创新点

- **Zabbix 原生模板集成**：以标准 Zabbix XML Template 格式交付，无需额外安装 Agent 或插件代码，直接通过 Web UI 导入即可使用。
- **自动发现（LLD）**：通过 SNMP 表遍历自动发现 CPU、风扇、硬盘、内存、电源、RAID 等可扩展硬件资源，免去逐一手动配置。
- **分级健康状态模型**：统一采用 ok/minor/major/critical/absence/unknown 六级状态映射，与 openUBMC 硬件管理语义一致。
- **双文件分离**：主模板与值映射表分文件维护，方便值映射的独立升级和复用。

## 8. 设计局限与改进方向

- **仅支持 SNMP 协议**：未提供 Redfish / IPMI / HTTP Agent 等替代采集通道，在 SNMP 受限或安全要求较高的场景下可用性受限。
- **SNMP OID 硬编码为华为私有 MIB**：MIB 基础 OID `1.3.6.1.4.1.2011.2.235.1.1` 为华为企业号，若 openUBMC 适配其他厂商硬件需调整 OID 映射。
- **触发器阈值静态**：所有告警触发条件写死在 XML 中，不支持动态阈值或基线学习。
- **欠缺预处理**：所有 Item 的 `<preprocessing />` 节点为空，未使用 Zabbix 5.0+ 的预处理能力（如 JSONPath、正则提取、单位换算）。
- **无 Web 场景监控**：`<httptests />` 为空，未覆盖 BMC Web 可用性监控。
- **模板版本号管理**：版本号仅体现在文件名和 README 中，模板内部无 version 元数据字段，升级追溯不便。
