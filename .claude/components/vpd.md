---
component: vpd
layer: mds_framework
category: 工具/适配
deps: []
consumed_by: [所有需要硬件配置信息的BMC组件]
primary_lang: [JSON, Python]
---

# vpd -- 重要产品数据（Vital Product Data）静态配置仓库

## 1. 职责概述

vpd 是 openUBMC 项目中的核心静态配置数据组件，承载整机硬件 PSR（Product Specification Record）、CSR（Configuration Structured Record）、机型差异化软件配置、北向接口映射、白牌定制、事件定义、监控指标定义等全部静态描述信息。

vpd 本身不含运行时逻辑代码，所有数据以结构化记录（.sr 为 JSON 格式，.dds 为 JSON 格式）存储在 `vendor/` 目录下，按厂商/芯片/产品型号的多级目录树组织。构建时由 `conanfile.py` 根据 `board_name` 选项选定目标产品，通过 `profile.txt` 声明该产品所需的全部 SR 文件清单，经拷贝、合并、转换后生成运行时所需的配置包。

核心设计原则是 **数据与逻辑分离**：硬件拓扑、传感器、告警、FRU、温度策略等全部以声明式 JSON 描述，各业务组件在运行时按需引用这些配置数据，避免硬编码机型差异。

当前支持的产品型号：`openUBMC`（通用参考平台）、`S920H20`（鲲鹏系列）、`S920X20`（鲲鹏系列）等。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `opt/bmc/*.sr` 目录下的结构化配置文件 | 产出（构建时生成） | JSON/SR格式文件 | 运行时各组件通过 MDS 框架加载 SR 数据，获取传感器定义、硬件拓扑、告警配置等 |
| `opt/bmc/apps/event/ibmcevents.json` | 产出（构建时生成） | Redfish EventRegistry JSON | 事件服务注册表，由 `registry.py` 从 `event_def.json` + 产品 `eventDefList.txt` 自动生成 |
| `opt/bmc/profile_schema/product/*.json` | 产出（构建时生成） | JSON Schema | 产品差异化装备定制Schema，覆盖 `profile_schema` 仓的默认Schema |
| `opt/bmc/metric/metrics.json` | 产出（构建时生成） | JSON | 监控指标定义，描述各组件可采集的指标名称、类型、缓存策略 |
| `opt/bmc/conf/event_def.json` | 产出（构建时生成） | JSON | 产品事件定义（按产品过滤后的子集） |
| `opt/bmc/soc/kvm/*.jpeg` | 产出（构建时生成） | JPEG 图片 | KVM 垫片图片（无信号/关机画面） |
| `opt/bmc/apps/remote_console/dft_data/*.dat` | 产出（构建时生成） | 二进制 | 虚拟控制台 DFT 测试数据 |
| `etc/logrotate.d/frame` / `etc/logrotate.d/nginx` | 产出（构建时生成） | 配置文件 | 日志轮转配置 |
| `include/vendor/` | 产出（仅 `common` 包） | 完整厂商目录 | 作为公共特性包时产出全量 vendor 目录供上层定制组件引用 |

## 3. 内部模块

### 文件树

```
vpd/
├── conanfile.py                 # 构建打包脚本（从profile.txt驱动文件拷贝、事件生成等）
├── registry.py                  # 事件注册表生成器（event_def.json → ibmcevents.json）
├── mds/
│   └── service.json             # MDS组件元数据（type: configuration, board_name选项）
├── dist/
│   └── permissions.ini          # 打包文件权限声明
├── vendor/                      # ★核心：厂商-芯片-产品三级配置数据树
│   ├── event_def.json           # 全局事件定义
│   ├── Huawei/                  # 华为厂商分支
│   │   ├── BMCSoC/hi1711/       # BMC SoC固件相关静态资源（KVM图片、DFT数据、日志轮转）
│   │   ├── Nic/hi1822/          # 华为网卡芯片配置
│   │   ├── Raid/                # 华为RAID卡配置
│   │   ├── Server/              # 整机级配置
│   │   │   ├── Kunpeng/         # 鲲鹏产业
│   │   │   │   ├── openUBMC/    # 通用参考平台
│   │   │   │   │   ├── PSR/     # 整机硬件强相关配置（传感器、FRU、调速策略等）
│   │   │   │   │   ├── platform/# 整机纯软件配置（SNMP开关、网络、NAND等）
│   │   │   │   │   ├── root.sr / root.dds  # I2C拓扑、总线、连接器
│   │   │   │   │   ├── profile.txt         # ★该产品需要的SR文件清单
│   │   │   │   │   ├── schema/             # 产品差异化JSON Schema
│   │   │   │   │   ├── event/              # 产品事件清单过滤
│   │   │   │   │   └── metric/             # 产品监控指标定义
│   │   │   │   ├── S920H20/    # 鲲鹏S920H20机型
│   │   │   │   └── S920X20/    # 鲲鹏S920X20机型
│   │   │   └── public/         # 公共配置
│   │   └── TianChi/            # 天池组件（BCU/EXU/PSU/IEU/SEU/CLU等标准模块）
│   ├── Mellanox/Nic/           # Mellanox CX-4/5/6/7系列网卡
│   ├── Nvidia/Nic/             # Nvidia(CX6-DX等)网卡
│   ├── Intel/Nic/              # Intel E810/XXV710网卡
│   ├── Broadcom/Nic,Raid/      # Broadcom网卡/RAID卡
│   ├── AMD/Gpu/                # AMD GPU
│   ├── Emulex/Nic/             # Emulex光纤卡
│   ├── QLogic/Nic/             # QLogic光纤卡
│   ├── Netswift/Nic/           # 网迅科技网卡
│   ├── YUSUR/Nic/              # 云脉网卡
│   └── ...                     # 其他厂商（MooreThreads GPU, Iluvatar GPU, MetaX GPU等）
└── docs/                       # 设计文档
```

### 模块详情

**3.1 vendor 数据树 (核心模块)**

`vendor/` 目录以 `厂商/组件/芯片` 三级层次组织所有硬件配置数据，每个 SR 文件以 `{BomId}_{BoardId}.sr` 命名（如 `14140130_15b31017_19e5d120.sr`），其中 BomId 标识部件编码，BoardId 标识具体板卡型号。`_soft.sr` 后缀文件为生产烧录用配置，原则与 BMC 包携带版本一致但归档周期较慢。

SR 文件内容为声明式 JSON，遵循版本化的格式规范（FormatVersion/DataVersion），核心对象类型包括：
- **ManagementTopology**：I2C/GPIO/JTAG 总线拓扑、Connector 连接器、Chip 器件关联
- **Component/Entity**：组件/实体对象（在位状态、健康状态、FRU 信息、GroupId 等）
- **Sensor**：传感器对象（阈值、扫描周期、关联器件）
- **Connector**：连接器对象（Bom 编号、Slot 位置、在位检测方式 IdentifyMode、总线绑定）
- **Scanner**：周期性扫描任务（周期、关联器件、采集值表达式）
- **Accessor**：寄存器读写代理（关联器件、数据宽度）
- **DFT/DftXxx**：可测试性设计对象（DFT 测试项配置）
- **FruData**：FRU 数据源配置（EEPROM/文件存储）

设计意图：通过声明式 JSON 统一描述多机型、多厂商的全部硬件差异化信息，避免业务代码中散落硬件常量。3 种 Connector 识别模式（IdentifyMode）是核心抽象——天池标准组件（mode 3）、BoardId 上报型（mode 2）、BoardId 可读型（mode 1）覆盖了不同代际硬件自发现能力。

**3.2 profile.txt 驱动构建 (conanfile.py)**

`conanfile.py` 中的 `package()` 方法是构建入口。流程为：
1. 根据 `board_name` 选项定位 `vendor/Huawei/Server/{产业}/{board_name}/` 目录
2. 读取该目录下的 `profile.txt`，逐行解析要包含的 SR 文件相对路径
3. 在 vendor 树中定位各 SR 文件并拷贝到 `opt/bmc/` 对应子目录（按扩展名分发）
4. 同时拷贝产品差异化的 schema（`cp_product_schema()`）、事件（`cp_product_event_json()`）、指标（`metrics.json`）

设计意图：通过 `profile.txt` 声明式文件组合实现 **多机型共包发布**，不同机型只需维护各自的 profile 清单，构建时按需选取 SR 文件，BMC 不必为每款机型维护单独的代码分支。

**3.3 事件注册表生成器 (registry.py)**

`registry.py` 定义 `Registry` 类，将统一事件定义 JSON（`event_def.json`，包含 EventDefinition 和 EventDescription 两张表）转换为 Redfish 标准 MessageRegistry 格式（`ibmcevents.json`）。核心功能：
- 按 EventType 映射严重等级：系统事件(0)/装备事件(3) 的 minor/major 映射为 Warning，critical 映射为 Critical；维护事件(1)/运行事件(2) 的 info 映射为 OK，warning 映射为 Warning，error 映射为 Critical
- 解析消息格式字符串中的 `%1`~`%N` 占位符，生成参数类型数组
- 替换消息/建议/影响/原因字段中的 `@#AB;` 分隔符为空格
- 合并 Redfish 标准事件（ResourceUpdated/ResourceStatusChanged/ResourceAdded/ResourceRemoved）到输出注册表

设计意图：事件定义与注册表生成完全分离，`vendor/event_def.json` 以统一结构管理全量事件，各产品通过 `event/eventDefList.txt` 声明所需事件子集，构建时自动生成标准 Redfish 格式输出。

**3.4 产品差异化 Schema (schema 目录)**

`vendor/Huawei/Server/{产业}/{board_name}/schema/` 目录存放产品差异化 JSON Schema 文件（如 `thermal_mgmt.json` 描述散热策略可配置项）。构建时通过 `cp_product_schema()` 拷贝到 `opt/bmc/profile_schema/product/`，运行时 **覆盖** 公共 `profile_schema` 仓的默认 Schema 定义。支持 `CustomDefault` 字段指定产品默认值。

设计意图：openUBMC 的配置模板机制采用两层 Schema 架构——公共仓提供普适默认值，产品仓提供机型差异化覆盖，构建时通过文件合并实现配置的层层叠加。

**3.5 监控指标定义 (metric/metrics.json)**

按组件类型（Disk/Memory/System/Fan/PSU/Chassis/CPU/OpticalModule）分类，描述每个指标的名称 (Name)、类型 (MetricType，如 Temperature/Performance Indicator/Health Status Indicator/Log)、单位 (Unit)、缓存间隔 (CacheIntervalInSec) 及缓存时长 (CacheDurationInHour)。当前共定义了约 60 个指标对象。

设计意图：将监控指标采集策略和元数据从采集器代码中解耦，统一在 vpd 中声明，便于新机型调整采集周期和缓存策略。

## 4. 数据流

### 4.1 构建时数据流

```
┌────────────────────────────────────────────────────────────────────┐
│                         BUILD TIME                                 │
│                                                                    │
│  board_name ──────────────────────────────────────────────────┐    │
│  (conan option)                                                │    │
│       │                                                        │    │
│       ▼                                                        │    │
│  ┌──────────┐     ┌──────────────┐    ┌───────────────────┐    │    │
│  │ profile  │────>│ 文件定位/拷贝 │───>│ opt/bmc/*.sr      │    │    │
│  │ .txt     │     │ (vendor树中)  │    │ (各组件运行时加载)   │    │    │
│  └──────────┘     └──────────────┘    └───────────────────┘    │    │
│                                                  │              │    │
│  ┌──────────────┐  ┌──────────────────┐          │              │    │
│  │ schema/*.json│─>│ cp_product_schema│──────────┤              │    │
│  └──────────────┘  └──────────────────┘          ▼              │    │
│                                        ┌───────────────────┐    │    │
│  ┌────────────────┐  ┌──────────────┐  │ opt/bmc/profile_  │    │    │
│  │ event_def.json │  │              │  │ schema/product/   │    │    │
│  │ eventDefList   │─>│ registry.py  │  └───────────────────┘    │    │
│  │ .txt           │  │              │          │              │    │
│  └────────────────┘  └──────────────┘          ▼              │    │
│                                        ┌───────────────────┐    │    │
│                                        │ opt/bmc/apps/     │    │    │
│                                        │ event/ibmcevents  │    │    │
│                                        │ .json             │    │    │
│                                        └───────────────────┘    │    │
└────────────────────────────────────────────────────────────────────┘
```

### 4.2 配置加载顺序（运行时）

```
platform.sr (优先级: 00)  ──> 纯软件配置（SNMP开关、网络类等）
        │
        ▼
root.sr / root.dds (优先級: 01)  ──> I2C拓扑、总线绑定、Connector定义
        │
        ▼
PSR/*.sr (硬件配置) ──> 传感器定义、FRU数据、扫描器、DFT等
        │
        ▼
产品差异化 Schema (override)  ──> 覆盖公共Schema默认值
```

设计约束：platform.sr、root.sr、PSR 按 position 顺序叠加加载，后加载的数据覆盖先加载的同名对象，确保 per-product 精细化配置覆盖通用默认值。

### 4.3 组件自发现流程 (Connector 模型)

```
硬件在位信号 (Presence Scanner)
        │
        ▼
   ┌─────────┐
   │在位检测  │ ← IdentifyMode 决定识别方式
   └────┬────┘
        │
   ┌────┴────┬──────────────┬────────────────┐
   ▼         ▼              ▼                ▼
Mode 1:   Mode 2:        Mode 3:
BoardId   BoardId        天池标准组件
可读型    不可读(上报)型   (标准Bom/Slot/总线)
   │         │              │
   ▼         ▼              ▼
读取EEPROM 硬件主动上报   根据Bom/Slot
获取BoardId BoardId       匹配SR配置
   │         │              │
   └─────────┴──────────────┘
              │
              ▼
       触发组件对象实例化、SR配置匹配
```

## 5. 依赖关系

```
vpd (静态配置数据)
 │
 ├─ 不依赖其他 openUBMC 组件（纯静态数据仓）
 │
 └─[产出供以下类别消费者使用]─────────────────────────────────────
    │
    ├── MDS 框架 (运行时加载所有 SR 配置，构建对象图)
    │      └── 所有 .sr 文件通过 MDS 的配置加载器解析为属性对象
    │
    ├── SMC / 硬件代理 (传感器、扫描器、DFT 配置)
    │      └── PSR 中的 Sensor、Scanner、Accessor、DFT 对象定义
    │
    ├── 事件服务 (event_mgmt)
    │      └── ibmcevents.json (Redfish MessageRegistry)
    │      └── event_def.json (产品事件定义子集)
    │
    ├── 散热管理 (thermal_mgmt)
    │      └── schema/thermal_mgmt.json (策略可配项 + 产品默认值)
    │      └── platform.sr 中的 NandFlash/FanConfig 等对象
    │
    ├── FRU/资产服务 (fru)
    │      └── FruData、Eeprom 对象（FRU 存储位置、格式定义）
    │
    ├── 网络服务 (network/snmp)
    │      └── platform.sr 中的 SNMP 开关、IPv4/IPv6 自发现对象
    │
    ├── 串口管理 (serial_management)
    │      └── platform.sr/PSR 中的 SerialManagement ID 分配表
    │
    ├── 监控指标服务 (telemetry/metricreport)
    │      └── metrics.json (指标定义及缓存策略)
    │
    ├── Redfish 数据映射
    │      └── vendor/Huawei/Server/{board}/redfish/ 目录
    │
    ├── WEB 后台
    │      └── vendor/Huawei/Server/{board}/web_backend/ 目录
    │
    └── 远程控制台 (remote_console)
           └── KVM 垫片图片、VCE DFT 数据
```

*vpd 的下游消费者本质上是 openUBMC 的全部业务组件——各类 BMC 功能模块在运行时通过 MDS 框架加载 vpd 产出的 SR 配置来获得硬件相关的差异化参数。*

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `board_name` (构建选项) | `"common"` | 枚举字符串 | 目标产品型号，可选值：`common`(公共包)、`openUBMC`、`S920H20`、`S920X20` 等。`common` 仅产出公共 vendor 目录供上层引用，不生成产品特定 SR |
| `profile.txt` (产品级) | 各产品目录下 | 文本清单 | 每行一个 SR 文件相对路径（如 `Huawei/Server/Kunpeng/openUBMC/PSR/14100513_Sensor_0.sr`），声明该产品需要的全部配置 SR 文件 |
| `FormatVersion` / `DataVersion` (SR 文件内) | `"3.00"` | 版本号字符串 | SR 数据格式版本，用于向前兼容解析 |
| `event/eventDefList.txt` (产品级) | 各产品目录下 | 事件 ID 清单 | 每行一个 EventKeyId，从全量事件定义中过滤该产品所需的事件子集 |
| `schema/*.json` (产品级) | 各产品目录下 | JSON Schema | 产品差异化装备定制 Schema，覆盖公共仓默认值，支持 `CustomDefault` 指定产品默认值 |
| Scanner 扫描周期 | 按类别固定 (见 README) | 整数 (ms) | 19 种 Scanner 类别各有固定周期规范，新增 Scanner 必须按分类配置，新增分类需 subPC 评审。如：PowerGood 告警 100ms、业务关键状态 400ms、硬盘扫描 5s、光模块温度 10s 等 |
| permissions.ini | `dist/permissions.ini` | 权限清单 | 打包文件权限声明，格式 `path type mode uid gid` |
| SmcDfxInfo 配置 | 各 SR 文件中定义 | JSON 对象 | SMC(系统管理控制器)DFX 调试配置，包含 Chip/Offset/Size/Period/SmcVersion 及 Config/Mapping/Context 字典 |

## 7. 已实现创新点

**[PATENT:vpd-hierarchical-vendor-tree]** 多级厂商-芯片-产品配置树：以 `vendor/厂商/产业/芯片/机型` 的层级目录组织所有硬件配置数据，支持华为/Intel/AMD/Nvidia/Mellanox/Broadcom/Emulex/QLogic 等十余家厂商、数十款芯片的三方硬件 VPD 统一管理，通过 `profile.txt` 声明式文件清单实现多机型共包发布的按需组合。

**[PATENT:vpd-connector-identify-mode]** 三级 Connector 识别模式抽象：通过 IdentifyMode 属性统一建模不同代际硬件的自发现能力——Mode 1(BoardId可读型)通过 I2C 读取 EEPROM 获取 BoardId、Mode 2(BoardId不可读/上报型)由多样化硬件主动上报、Mode 3(天池标准组件型)走标准 Bom/Slot/总线匹配逻辑。以单一 Connector 对象承载三种不同代际的自发现策略，避免了为每种硬件代际单独实现组件发现逻辑。

**[PATENT:vpd-soft-sr-dual-channel]** 软/硬 SR 双通道配置体系：每个板卡同时维护硬件 SR（BMC包携带）和软 SR（`_soft.sr`后缀，生产烧录）两套配置，遵循相同的数据格式和版本管理规范，但通过不同的发布通道（BMC 版本 vs 生产烧录）分发，解决了 BMC 版本快速迭代与生产烧录周期较慢之间的节奏差异问题。

**[PATENT:vpd-declarative-hardware-model]** 声明式硬件建模语言：以结构化 JSON（SR/CSR 格式）完整描述 I2C/GPIO/JTAG 总线拓扑、传感器阈值/扫描策略、DFT 测试项、FRU 数据源、Connector 在位逻辑等全部硬件管理对象，支持同步语法（`<=/Path.To.Value`）、引用语法（`#/Path.To.Object`）、替换语法（`${GroupId}`）等表达式，实现了硬件描述与业务逻辑的彻底分离。

**[PATENT:vpd-event-registry-generator]** 事件注册表自动生成器：`registry.py` 将统一事件定义 JSON（EventDefinition + EventDescription 两张关系表）按产品 `eventDefList.txt` 过滤后自动转换为 Redfish 标准 MessageRegistry JSON，并自动计算严重等级映射、解析占位符参数类型、合并 Redfish 标准事件，避免了手工维护 Redfish 事件注册表的大量重复工作。

**[PATENT:vpd-schema-overlay]** 产品差异化 Schema 覆盖机制：通过两层 Schema 架构——公共 `profile_schema` 仓提供普适默认值、vpd 中产品 `schema/` 目录提供机型差异化覆盖（支持 `CustomDefault`、`AttributeType` 等扩展字段），构建时合并为最终配置，使同一套业务代码在不同产品上表现出不同的默认行为和可配置范围。

**[PATENT:vpd-scanner-classification]** Scanner 周期分类规范体系：将全部周期性扫描任务按业务影响程度划分为 19 个固定类别（PowerGood 100ms、业务关键状态 400ms、硬盘 5s、纽扣电池 10s 等），新增 Scanner 必须归类到已有类别或经 subPC 评审新增类别，避免了各模块随意定义扫描周期导致的系统资源争抢和时序混乱。

## 8. 设计局限与改进方向

**局限 1：SR 文件命名语义弱**
当前 SR 文件以 `{BomId}_{BoardId}.sr` 命名，BoardId 为纯数字/十六进制编码，如 `14140130_15b31017_19e5d120.sr`。缺乏对文件用途、适用条件（如 OCP slot vs PCIe slot）的语义化描述，新增硬件适配时需要查表建立 BoardId 与实际板卡的对应关系。
改进方向：引入 SR 文件元数据头（类似 MDS model.json）或在文件名/目录结构中增加厂商型号注解，降低三方开发者添加新硬件的认知负担。

**局限 2：配置版本管理依赖人工**
`profile.txt` 文件清单和 `eventDefList.txt` 事件过滤清单均需人工维护，新增硬件或事件时容易出现遗漏。
改进方向：提供自动化校验工具，在 CI 中执行 SR 文件完整性检查（profile.txt 中声明但对应的 SR 文件不存在、SR 文件存在但未被任何 profile 引用等）。

**局限 3：SR 格式解析逻辑分散**
SR 文件中的同步语法（`<=/Path`）、引用语法（`#/Path`）、替换语法（`${Var}`）的解析由下游各组件自行实现，缺乏统一的 SR 语法解析库。
改进方向：将 SR 表达式求值逻辑沉淀为 MDS 框架的公共服务，避免各组件重复实现且存在行为差异。

**局限 4：多机型共包配置冲突风险**
当多款机型共用一个 BMC 包发布时，SR 文件中若存在同名的对象定义，后加载的产品 PSR 会覆盖前一个机型的配置，而构建系统缺乏对这类跨产品配置冲突的静态检测。
改进方向：增加构建时冲突检测器，对多机型的同名对象值做差异比较，在发现非预期的歧义时给出警告。

**局限 5：三方厂商 VPD 数据覆盖度不均**
华为自有组件（Hi182x 网卡、SDI 网卡、RAID 卡等）的 SR 配置包含告警定义、DFT 测试项、传感器等完整信息；但部分三方厂商（摩尔线程、天数智芯、瀚博等）目前仅包含基础的 PCIe VPD 信息（VID/DID/SubVID/SubDID 映射）。
改进方向：建立三方厂商 VPD 数据提交规范模板和自验checklist，推动社区贡献者提交更完整的硬件描述数据。

**局限 6：registry.py 仅生成 Redfish 事件注册表**
`registry.py` 目前仅生成 `ibmcevents.json`（Redfish 格式），不支持其他告警通道（如 SNMP Trap、Syslog）的事件格式生成。
改进方向：扩展 registry.py 的多格式输出能力，从同一份 `event_def.json` 生成多种协议的事件映射表。
