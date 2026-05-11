---
component: openubmc_profiles
layer: mds_framework
category: configuration
deps: []
consumed_by: [rackmount, profile_schema]
primary_lang: [json]
---

# openubmc_profiles -- Redfish 互操作性规范配置文件集

## 1. 职责概述

openubmc_profiles 是 openUBMC 发布的 Redfish 互操作性规范（Interoperability Profile）配置文件集，版本 1.0.0（2026-04-28），归属 sig-interface 维护。组件本身不含运行时代码，纯 JSON 配置，为 Redfish 接口实现者和一致性测试工具提供标准化的资源需求声明。

当前包含 1 份规范：

- **openUBMC_UBManagementBaseline v1.0.0**：灵衢总线（Unified Bus）管理基线规范，定义 LCN（Local Compute Node）设备、Fabric 交换网络、Chassis OEM 扩展等资源的 Redfish 互操作性要求。

规范基于 DMTF RedfishInteroperabilityProfile v1.6.0 Schema，要求 Redfish 协议最低版本 1.20.1，并规定了 FilterQuery（Recommended）、OnlyQuery（Mandatory）、ExpandQuery（Recommended）等协议能力的要求等级。

## 2. 对外接口

本组件为纯配置规范集，不提供运行时 API。其"对外接口"即为规范本身，供以下两类消费者使用：

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| openUBMC_UBManagementBaseline.v1_0_0 | 发布 | JSON (DMTF Profile Schema) | 灵衢总线管理互操作性基线规范 |
| （更多 domain 规范） | 发布 | JSON (DMTF Profile Schema) | 待后续版本扩展 |

## 3. 内部模块

```
E:\openUBMC2\openubmc_profiles\
    ├── mds/
    │   └── service.json                  # 组件元数据（名称/类型/版本/依赖）
    ├── profiles/
    │   └── UnifiedBus/
    │       └── openUBMC_UBManagementBaseline.v1_0_0.json  # 灵衢总线管理基线规范
    ├── CHANGELOG.md
    └── README.md
```

**模块详情：**

- **mds/service.json**：声明组件名为 `openubmc_profiles`，类型为 `configuration`，版本 1.0.0，无运行时依赖项。
- **profiles/UnifiedBus/openUBMC_UBManagementBaseline.v1_0_0.json**：灵衢总线管理基线规范，按域目录组织（UnifiedBus），遵循 DMTF RedfishInteroperabilityProfile v1.6.0 Schema，覆盖 12 类 Redfish 资源。

## 4. 数据流

```
┌─────────────────────────────────────────────┐
│  DMTF RedfishInteroperabilityProfile Schema │  ← 规范 Schema 标准
│  (v1.6.0)                                    │
└──────────────────┬──────────────────────────┘
                   │ 符合
                   ▼
┌─────────────────────────────────────────────┐
│  openubmc_profiles (本组件)                  │
│  - openUBMC_UBManagementBaseline.v1_0_0     │  ← 声明资源需求和读写要求等级
└──────────────────┬──────────────────────────┘
                   │ 导入/参考
                   ▼
┌─────────────────────────────────────────────┐
│  rackmount (Redfish REST API 实现)           │  ← 按规范实现 Redfish URI 和属性
│  profile_schema (配置 Schema 校验)           │  ← 按规范校验 BMC 配置合规性
│  CI 一致性测试 (poison/ipmi_check)          │  ← 按规范验证实现是否符合基线
└─────────────────────────────────────────────┘
```

数据流说明：本组件作为上游规范源，定义"应该暴露哪些资源、哪些属性、各自读写要求等级"。下游组件（rackmount 等）在 Redfish 接口实现中参考本规范；CI 流水线（poison 检查、IPMI 检查）用本规范验证产品实现的合规性。

## 5. 依赖关系

```
openubmc_profiles (纯配置，无运行时依赖)
            ↑
            │ 导入/参考/校验
            │
    ┌───────┼───────────────┐
    │       │                │
    ▼       ▼                ▼
rackmount  profile_schema   CI pipeline
(Redfish   (Schema校验)     (poison/ipmi)
 REST API)
```

本组件无代码依赖项，原因：
- 纯 JSON 规范文件，不包含可执行代码。
- CI 配置中 `build: false`、`dependency_check: false`，确认无编译或链接依赖。

下游消费者：
- **rackmount**：Redfish/CLI/SNMP/Webrest 接口映射配置，实现 Redfish 服务时需遵循本规范定义的资源/属性要求。
- **profile_schema**：openUBMC 配置 Schema 组件，负责校验组件导入导出配置的 Schema 合规性，引用本规范作为校验依据。
- **CI 流水线**：openubmc-ci 配置了 `poison: true`、`ipmi_check: true`、`sca: true`、`codecheck: true`，自动化验证实现是否满足规范要求。

## 6. 配置项

本组件自身无动态配置项，其主要内容即为规范定义的资源要求。以下为 openUBMC_UBManagementBaseline 规范覆盖的核心资源及关键要求：

| 资源 | URI 模式 | 最低版本 | 关键属性要求 |
|------|----------|----------|-------------|
| LCNService | `/redfish/v1/Oem/openUBMC/LCNService` | 1.0.0 | MaxNumberSupported（Mandatory 读）、LCNDevices（Mandatory 读） |
| LCNDevice | `/redfish/v1/Oem/openUBMC/LCNService/LCNDevices/{Id}` | 1.0.0 | SlotNumber/Status/ManagedByBMC/EventRecieveEnabled（Mandatory 读写），支持 ExportLog/Reset/ResetToDefaults 动作 |
| SubCardCollection | `/redfish/v1/Oem/openUBMC/LCNService/LCNDevices/{Id}/SubCards` | - | Members@odata.count（Mandatory 读） |
| SubCard | `.../SubCards/{SubCardId}` | 1.0.0 | SlotNumber（Mandatory 读），含 LogicDevices 嵌套对象 |
| FabricCollection | `/redfish/v1/Fabrics` | - | Members@odata.count（Mandatory），Members MinCount=1 |
| Fabric | `/redfish/v1/Fabrics/{FabricId}` | 1.4.0 | Status（Mandatory 读） |
| SwitchCollection | `/redfish/v1/Fabrics/{FabricId}/Switches` | - | Members/Members@odata.count（Mandatory 读） |
| Switch | `.../Switches/{SwitchId}` | 1.1.2 | Status（Mandatory 读） |
| PortCollection | `.../Switches/{SwitchId}/Ports` | - | Members/Members@odata.count（Mandatory 读） |
| Port | `.../Ports/{PortId}` | 1.17.0 | Location（Recommended 读）/Ethernet.LLDPReceive（IfImplemented）/SFP/Oem.openUBMC.UnifiedBus |
| PortMetrics | `.../Ports/{PortId}/Metrics` | 1.7.0 | RXBytes/TXBytes/RXErrors/TXErrors/Transceivers/Oem（含 UB Flits/CRC/FEC 指标） |
| Chassis | `/redfish/v1/Chassis/{ChassisId}` | 1.26.0 | Mandatory 读，含 Oem.openUBMC.SuperPodEnabled/SuperPodLabel（含 UBMDeployMode/IsUBFabricMode 等） |

## 7. 已实现创新点

- **DMTF 标准对齐**：严格遵循 DMTF RedfishInteroperabilityProfile v1.6.0 Schema，确保规范的可交换性和工具链兼容性。
- **灵衢总线专有扩展**：在 Redfish 标准框架内通过 Oem.openUBMC 命名空间定义 Unified Bus 特有指标（RXFlits/TXFlits/RXCRCErrors/RXFECErrors/CreditBackPressure 等），实现标准协议的领域自适应扩展。
- **LCN 设备全生命周期管理规范**：覆盖 LCN 设备的属性阅读（17 个属性）、动作控制（ExportLog/Reset/ResetToDefaults）、子卡层级（SubCard/LogicDevices），形成完整的设备管理互操作性基线。
- **Fabric 多层级建模**：从 Fabric -> Switch -> Port -> PortMetrics 四层逐级定义资源需求，每层均有独立的属性级别和版本要求，支持灵活的实现策略。

## 8. 设计局限与改进方向

- **规范覆盖域有限**：当前仅含 UnifiedBus 一个 domain 的基线规范，后续需按业务域（如 Storage、Thermal、Power）逐步补充更多互操作性规范文件。
- **版本管理机制待完善**：目前版本号在 service.json 和 profile 本身各自声明，缺乏版本共存与迁移的明确策略，建议建立规范版本生命周期管理流程。
- **消费者集成尚浅**：rackmount 和 profile_schema 对规范的引用方式无明确代码级声明（CI dependency_check 为 false），建议后续建立显式的规范引用与校验集成点。
- **缺少结构化校验工具**：当前依赖 CI 流水线的 poison 和 ipmi_check 进行合规性验证，缺少专用的 Profile 合规性校验工具，建议引入 DMTF 标准校验器或自研一致性测试框架。
