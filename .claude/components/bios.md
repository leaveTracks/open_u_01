---
component: bios
layer: mds_framework
category: business
deps: [bios.client, bios.ipmi.ipmi, bios.ipmi.ipmi_message, bios.json_types.SystemControl, bios.service, bios.smbios, bios.types.enums, bios_manufacture_app, certificate.core, cjson]
consumed_by: [bmc.kepler.system_manager, mds_config_manage, reboot_manage]
primary_lang: [lua]
---

# bios — BIOS 固件全生命周期管理组件

## 1. 职责概述

bios 是 openUBMC 中负责 BIOS 固件全生命周期管理的核心业务组件，基于 MDS 框架构建。它覆盖了从 BIOS 版本管理、配置导入导出、固件升级（含 SPI Flash/通道升级）、启动选项管理、SMBIOS 信息采集、Secure Boot 证书管理、系统信息上报到 PFR 安全验证回滚的完整链路。

组件通过 MDB/D-Bus 对外暴露 `Bios`、`SmBios`、`BootOptions`、`SecureBootOptions`、`BiosUpgradeService`、`SystemFirmwareProgress`、`BaseOSBoot` 等标准接口，同时通过 IPMI 命令集与主机侧 BIOS 进行双向通信（版本上报、文件读写、告警上报、配置同步等）。

内部采用工厂模式 (`bios_factory`) 统一管理 20+ 个服务实例的生命周期与依赖注入；升级子系统基于责任链 (`chain`) 和状态机 (`upgrade_state_machine`) 实现多阶段升级流程编排；配置子系统使用注册表/设置双层模型 (`registry`/`setting`) 管理 BIOS 属性元数据与用户配置值，支持 JSON/XML 格式的导入导出。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| Bios | 提供 | MDB/D-Bus | BIOS 资源核心接口：版本、启动状态、配置路径、CMOS清除 |
| SmBios | 提供 | MDB/D-Bus | SMBIOS 表信息接口：SKU、Family、版本 |
| BootOptions | 提供 | MDB/D-Bus | 启动选项接口：启动模式、启动顺序、一次性启动 |
| SecureBootOptions | 提供 | MDB/D-Bus | 安全启动接口：证书导入/重置/查询 |
| BiosUpgradeService | 提供 | MDB/D-Bus | 固件升级服务接口：升级包上传、激活、导出 |
| Status | 提供 | MDB/D-Bus | SystemFirmwareProgress：POST 进度上报 |
| IPMIEvent | 提供 | MDB/D-Bus | BaseOSBoot：OS 启动事件上报 |
| app_bios | 内部导出 | Lua Module | 应用主类，继承 `bios.service`，生命周期入口 |
| bios_factory | 内部导出 | Lua Module | 服务工厂，全局 IOC 容器 |
| bios_service | 内部导出 | Lua Module | BIOS 核心服务：版本管理、配置读写、文件传输 |
| upgrade_service | 内部导出 | Lua Module | 固件升级服务：升级流程编排、HPM 升级 |
| boot_options_service | 内部导出 | Lua Module | 启动选项服务：启动模式/标志/设备管理 |
| smbios_service | 内部导出 | Lua Module | SMBIOS 服务：SMBIOS 数据采集与持久化 |
| export_import_engine | 内部导出 | Lua Module | 导入导出引擎：BIOS 配置的 JSON/XML 序列化 |

## 3. 内部模块

```
src/
├── lualib/
│   ├── bios_app.lua              # 应用主入口，对象生命周期、IPMI/RPC 注册
│   ├── bios_def.lua              # 错误码、启动选项常量定义
│   ├── factory/
│   │   └── bios_factory.lua      # IOC 容器：服务注册/查询/卸载
│   ├── handler/
│   │   ├── bios_prop_handler.lua # BIOS 属性读写处理器
│   │   ├── config_handler.lua    # 配置导入导出格式处理
│   │   ├── config_util.lua       # 配置属性值解析工具
│   │   ├── customize_cfg.lua     # 自定义配置导入导出
│   │   ├── effective_time_handler.lua  # 有效期策略（无/一次/永久）
│   │   ├── error_engineer.lua    # 配置校验错误引擎
│   │   ├── export_import_engine.lua    # 导入导出核心引擎
│   │   ├── mode_handler.lua      # BIOS 模式策略（Legacy/UEFI）
│   │   ├── retirement_handler.lua # 数据清退处理器
│   │   └── start_option_handler.lua   # 启动选项策略
│   ├── infrastructure/
│   │   ├── chain.lua             # 责任链：升级流程步骤编排
│   │   ├── event.lua             # 事件生成工具
│   │   ├── file_util.lua         # 文件解压/拷贝工具
│   │   ├── firmware_upgrade.lua  # HPM 固件升级封装
│   │   ├── fructl.lua            # FruCtrl 接口封装（电源锁/状态查询）
│   │   ├── imu.lua               # IMU 通信管理（单/多主机消息收发）
│   │   ├── m3_verify.lua         # M3 签名校验
│   │   ├── power_lock.lua        # 电源锁：防并发升级保护
│   │   ├── privilege_check.lua   # 操作权限校验
│   │   └── reset_lock.lua        # BMC 复位锁：防升级期间误复位
│   ├── interface/
│   │   ├── signal.lua            # 升级信号监听：电源状态变化触发升级
│   │   └── mdb/                  # MDB 多主机固件/krun 固件接口
│   ├── ipmi/
│   │   └── peripherals_ipmi.lua  # 外设状态 IPMI 命令（KBC/Video）
│   ├── macros/                   # 常量/枚举定义
│   ├── pojo/                     # 数据对象（BIOS/Boot/SmBios/File/Firmware 等）
│   │   ├── bios_object.lua       # BIOS 属性对象（单例）
│   │   ├── bios_object_mutihost.lua # 多主机 BIOS 异步信息拉取
│   │   ├── boot_object.lua       # 启动配置对象
│   │   ├── boot_options_object.lua   # 启动选项 DB 对象
│   │   ├── config/basic/         # 配置元数据模型（Attribute/Menu/Dependency）
│   │   ├── config/file/          # 注册表/设置文件模型
│   │   └── boot/                 # Boot 子对象（Flag/Valid/Progress 等）
│   ├── service/                  # 核心服务层
│   │   ├── bios_service.lua      # BIOS 核心业务（版本/配置/文件传输/告警）
│   │   ├── boot_service.lua      # 启动聚合服务
│   │   ├── boot_options_service.lua  # 启动选项业务逻辑
│   │   ├── boot_config_activate_service.lua # 启动配置生效定时任务
│   │   ├── smbios_service.lua    # SMBIOS 业务逻辑
│   │   ├── secure_boot_options_service.lua # Secure Boot 证书管理
│   │   ├── upgrade_service.lua   # 固件升级编排
│   │   ├── upgrade_state_machine.lua  # 升级状态机（READY/PREPARE/PROCESS/FINISH）
│   │   ├── pfr_service.lua       # PFR 安全验证与 Gold 回滚
│   │   ├── krun_service.lua      # Krun 固件升级管理
│   │   ├── bdf_service.lua       # BDF（PCIe 设备地址）写入服务
│   │   ├── kmc_client.lua        # 密钥管理客户端
│   │   ├── registry_service.lua  # 注册表服务：属性依赖校验/值更新
│   │   ├── setting_service.lua   # 设置服务：用户配置持久化
│   │   ├── file_service.lua      # 配置文件导入导出
│   │   └── file/                 # 文件操作策略（菜单/CLP/SecureBoot 等）
│   ├── domain/                   # 领域模型层
│   │   ├── alarm/                # 告警管理（Alarm/AlarmManager）
│   │   ├── bios_firmware/        # 固件包模型
│   │   │   ├── package/          # Package/PackageCfg/PackageSnapshot/PackageValidator
│   │   │   │   ├── channel/      # 升级通道（SPI Flash/Hisport/IPMB）
│   │   │   │   ├── executors/    # 升级执行器链（Back/Cache/PackageCheck/PowerLock/SpiDriver）
│   │   │   │   └── spi_driver/   # SPI 驱动封装（DriverBase/MtdDriver）
│   │   │   └── gold/             # Gold 包管理（安全验证与回滚）
│   │   ├── config/               # BIOS 配置树模型（Config/MenuNode）
│   │   ├── mapping/              # 组件映射（ComponentInfo/ComponentManager/ComponentVersion）
│   │   ├── policy_config/        # IPMI 策略配置传输格式
│   │   ├── system_info/          # 系统信息块（BlockInfo/CharacterInfo/SystemInfo）
│   │   └── transport/            # 传输层门面（IMU 通信/组件升级/确认/同步）
│   └── util/                     # 工具层
│       ├── base_util.lua         # IPMI 请求校验/数据结构序列化
│       ├── db_util.lua           # DB 数据编解码
│       ├── json_util.lua         # JSON 文件读写
│       ├── xml_util.lua          # XML 构造与解析
│       ├── check/                # 配置校验策略（String/Enum/Integer/Boolean/Password）
│       └── operator/             # 值比较策略（Equal/Greater/Less）
├── lualib-src/
│   └── mtd_api.c                 # MTD SPI Flash 底层 C API
└── service/
    └── main.lua                  # skynet 服务入口：启动 BIOS 应用实例
```

## 4. 关键设计意图

### 4.1 应用入口（bios_app.lua）

`app_bios` 是整个 BIOS 组件的生命周期管理者。它继承自 `bios.service`，在 `init()` 中以异步 fork 方式依次初始化所有子服务、注册 RPC 方法（BIOS/Boot/Retirement 三组）、注册 40+ 条 IPMI 命令、绑定 MDB 对象增删回调。其核心职责是作为"胶水层"将各个独立服务组装成完整应用，同时处理多主机模式下对象同步上树。

### 4.2 工厂模式（bios_factory.lua）

`bios_factory` 实现了一个轻量级 IOC 容器。所有业务服务（bios_service、boot_service、upgrade_service 等）在初始化时注册到工厂的 `bean_factory` 表中，其他模块通过 `get_service(name)` 按名获取，避免了全局变量污染和循环依赖。同时支持数据库连接的注册和获取。

### 4.3 升级状态机（upgrade_state_machine.lua）

`UpgradeStateMachaine` 管理固件升级的完整生命周期：`READY → PREPARE_START → PREPARE_FINISH → PROCESS_START → PROCESS_FINISH → FIRMWARE_FINISHING → READY`。每个状态转换通过 `run(event, firmware_type)` 触发，配合互斥锁（`lock/unlock`）防止并发升级冲突。

### 4.4 升级信号驱动（signal.lua）

`UpgradeSignal` 监听 FruCtrl 的 `PowerState` 属性变化，在检测到关机时自动触发缓存的 BIOS 固件升级。实现了 `prepare → process → finish` 三阶段回调链，支持热升级（host 在线升级）和冷升级（下电升级）两种模式，是多固件协同升级的核心调度器。

### 4.5 导入导出引擎（export_import_engine.lua）

实现 BIOS 配置的 JSON/XML 双向序列化。`import()` 方法支持 custom 和 full 两种导入类型，通过 `service_map` 将不同 class_name 的配置分发到对应的服务处理器（BootOption/SmBios/UpdateService/BootOptionService）。`export()` 方法聚合所有注册服务的配置数据，生成标准格式输出。

### 4.6 责任链（chain.lua）

`chain` 实现了经典的责任链模式。每个 `executor` 拥有 `execute(ctx, chain)` 方法，在完成自身逻辑后调用 `chain:execute(ctx)` 将控制权传递给下一个执行器。升级流程中的 BackExecutor → CacheExecutor → PackageCheckExecutor → PowerLockExecutor → SpiDriverkExecutor 即通过此模式串联。

### 4.7 BIOS 服务（bios_service.lua）

`bios_service` 是 BIOS 核心业务逻辑的汇聚点。它管理 BDF 写入、文件传输（读/写/变更检测）、BIOS 版本上报、POST 状态更新、BIOS 配置项的 IPMI 读写、CMOS 清除、BIOS 密码修改、告警上报等功能，通过队列（`skynet_queue`）串行化并发请求。

### 4.8 电源锁（power_lock.lua）

`power_lock` 提供细粒度的电源互斥控制。支持 `lock(time)`、`lock_until_success(time, is_prolong, reason)`、`lock_forever()` 三种锁定策略，在固件升级期间阻止意外上下电，支持锁定时长自动续期（`prolong_lock_time`）。

### 4.9 PFR 服务（pfr_service.lua）

`PfrService` 实现 Platform Firmware Resilience 规范的安全验证流程。核心逻辑 `pfr_verify()` → `start_verify()` 在系统下电后自动触发 Gold 包签名校验，校验失败时通过 `GoldPackage:recover_from_gold()` 回滚到出厂安全版本，支持 Secure Boot 验证与恢复。

### 4.10 策略模式（handler 子模块）

多个 handler 模块使用策略模式实现可扩展的行为：
- **effective_time_handler**: `t_effective_none_handler` / `t_effective_once_handler` / `t_effective_forever_handler` 分别处理"不生效"/"一次生效"/"永久生效"三种启动选项有效期
- **mode_handler**: `t_legacy_handler` / `t_uefi_handler` 处理 Legacy/UEFI 两种启动模式
- **start_option_handler**: `t_option_handler` 处理 PXE/HDD/CD/DVD/Floppy/BiosSetup 等启动设备选项
- **config_check**: `TStringCheck` / `TEnumCheck` / `TIntegerCheck` / `TBooleanCheck` / `TPasswordCheck` 实现不同数据类型的配置值校验策略

## 5. 数据流

```
┌─────────────────────────────────────────────────────────────────┐
│                     BIOS 组件数据流                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  [主机侧 BIOS]                                                   │
│       │ IPMI 命令                                                │
│       ▼                                                         │
│  ┌──────────────┐     ┌─────────────────┐     ┌──────────────┐  │
│  │ IPMI 命令层   │────▶│ bios_app 路由    │────▶│ Service 层    │  │
│  │ (40+ 命令)   │     │ (IPMI→方法映射)  │     │ (业务逻辑)    │  │
│  └──────────────┘     └─────────────────┘     └──────┬───────┘  │
│                                                       │         │
│                         ┌─────────────────────────────┤         │
│                         ▼                             ▼         │
│               ┌──────────────┐            ┌──────────────┐      │
│               │  POJO 数据层  │            │ Domain 领域层  │      │
│               │ (bios_object  │            │ (Package/     │      │
│               │  boot_object  │            │  Config/      │      │
│               │  smbios_obj   │            │  Alarm)       │      │
│               └──────┬───────┘            └──────┬───────┘      │
│                      │                           │              │
│                      ▼                           ▼              │
│               ┌──────────────────────────────────────┐         │
│               │        Infrastructure 基础设施层       │         │
│               │  chain | imu | fructl | power_lock    │         │
│               │  reset_lock | privilege_check | event │         │
│               └──────────────────────────────────────┘         │
│                      │                           │              │
│         ┌────────────┴───────────┐     ┌─────────┴────────┐    │
│         ▼                        ▼     ▼                   ▼   │
│  ┌──────────┐           ┌──────────────┐          ┌──────────┐ │
│  │ 本地 DB   │           │ MDB / D-Bus  │          │ 文件系统   │ │
│  │ (sqlite) │           │ (对外接口)     │          │ (JSON/XML │ │
│  └──────────┘           └──────────────┘          │  /tar.gz) │ │
│                                                   └──────────┘ │
│                                                                 │
│  [升级数据流]                                                     │
│  hpm.tar.gz → PackageCfg → PackageBuilder → PackageValidator     │
│  → UpgradeScenarios → Chain(executors) → SpiFlashChannel        │
│  → MtdDriver → /dev/mtdX                                        │
│                                                                 │
│  [配置导入导出数据流]                                              │
│  JSON/XML ←→ export_import_engine ←→ file_service               │
│  ←→ registry_service/setting_service ←→ Config/MenuNode         │
│  ←→ /data/opt/{registry,setting,currentvalue}.json              │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## 6. 依赖关系

```
bios (本组件)
├── ▶ bios.client              (MDB 客户端，访问 BIOS/SmBios/BootOptions 等对象)
├── ▶ bios.ipmi.ipmi           (IPMI 命令注册)
├── ▶ bios.ipmi.ipmi_message   (IPMI 请求/响应消息体定义)
├── ▶ bios.json_types.SystemControl (系统控制 JSON 类型)
├── ▶ bios.service             (服务基类，app_bios 的父类)
├── ▶ bios.smbios              (SMBIOS 协议定义)
├── ▶ bios.types.enums         (BIOS 枚举类型：启动状态/启动模式等)
├── ▶ bios_manufacture_app     (可选：制造模式下的特殊处理)
├── ▶ certificate.core         (Secure Boot 证书管理核心)
├── ▶ cjson                    (JSON 解析库)
│
内部依赖（子模块间调用）:
├── domain.alarm.alarm                  (告警事件生成)
├── domain.alarm.alarm_manager          (告警池管理)
├── domain.bios_firmware.defs           (固件升级枚举)
├── domain.bios_firmware.gold.gold_package    (Gold 包安全验证)
├── domain.bios_firmware.package.*      (升级包模型与通道)
├── domain.config.*                     (BIOS 配置树)
├── domain.mapping.*                    (组件映射与版本管理)
├── domain.policy_config.*              (IPMI 策略配置)
├── domain.system_info.*                (系统信息块模型)
├── domain.transport.*                  (IMU 传输门面)
├── factory.bios_factory                (服务工厂)
├── handler.*                           (配置/导入导出/有效期/错误处理)
├── infrastructure.*                    (链/事件/文件/IMU/电源锁/权限)
├── interface.signal                    (升级信号监听)
├── interface.mdb.*                     (MDB 固件接口)
├── ipmi.peripherals_ipmi               (外设 IPMI 命令)
├── macros.*                            (常量/枚举定义)
├── pojo.*                              (数据对象模型)
├── service.*                           (核心业务服务)
├── util.*                              (工具类)
└── lualib-src/mtd_api.c                (SPI Flash 驱动)
```

## 7. 配置项（关键子集）

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| Bios.FlashNum | 1 | U8 | 基础板上 Flash 芯片个数 |
| Bios.FlashSize | 32 | U8 | 可升级 BIOS bin 包大小 (MB) |
| Bios.FlashChannel | 0 | U8 | Flash 通道访问开关 |
| BiosFwInfoTable.Version | None | String | 当前 BIOS 固件版本 |
| BiosFwInfoTable.SoftwareId | None | String | 固件软件标识 |
| BiosBootTable.BootSourceOverrideMode | None | String | 启动源覆盖模式 (Legacy/UEFI) |
| BiosBootTable.BootSourceOverrideTarget | None | String | 一次性启动目标设备 |
| BiosBootTable.BootOrder | None | String | 持久化启动顺序 |
| BiosUpdateCfgTable.PackageType | None | U32 | 升级包类型（安全/低安全） |
| BiosUpdateCfgTable.EffectiveFlag | None | U32 | 固件生效标志 |
| BiosFirmwareCustomConfig.CMSSignEnable | True | Boolean | CMS 签名校验开关 |
| CachedBiosUpgradeTable.BiosActiveCondition | PowerOff | String | 缓存 BIOS 激活条件 |
| AllowedBiosUpgradeTable.AllowedPackageType | None | U8 | 允许升级的包类型 |
| BiosInfoTable.BiosLogPrintEnabled | None | U8 | BIOS 日志打印开关 |
| SmBiosInfoTable.SmBiosStatus | 4 | U8 | SMBIOS 数据状态 |
| SPIRate.Rate | 0 | U8 | SPI Flash 时钟速率 (MHz) |

（完整配置项列表共 100+ 项，详见骨架文件 6. 配置项节）

## 8. 已实现创新点

- **多主机架构支持**：通过 `bios_object_mutihost` 和 `BIOSMultihostConfig`，一套代码同时支持单主机和多主机（多 Slot）场景，对象增删回调中自动识别主/从 BIOS 并选择上树策略
- **升级流程责任链**：将固件升级拆解为 Back → Cache → PackageCheck → PowerLock → SpiDriver 五个可组合的执行器节点，每个节点独立可测试、可替换
- **SPI Flash 多通道抽象**：通过 `channel_selector` + `driver_base`/`mtd_driver`/`spi_driver_builder` 三级抽象，屏蔽不同 SPI Flash 硬件差异，支持运行时切换通道
- **缓存升级与条件激活**：支持将 BIOS 固件缓存到本地，在满足激活条件时（下电/下次重启）自动触发升级，减少业务中断窗口
- **PFR 安全验证与 Gold 回滚**：实现 Platform Firmware Resilience 规范，掉电后自动校验固件签名，失败时回滚到出厂 Gold 版本
- **配置注册表-设置双层模型**：`registry`（元数据+依赖+枚举）与 `setting`（用户值）分离，支持配置完整性校验与依赖联动更新
- **IMU 通信门面**：封装所有 IMU 交互（写固件/信息查询/确认/激活）为统一接口，内部分发到各子组件处理器

## 9. 设计局限与改进方向

- **bios_app 职责过重**：`init()` 中直接初始化 15+ 个服务和注册 40+ 条 IPMI 命令，缺乏模块化的生命周期管理。建议引入更细粒度的子模块初始化器或声明式配置
- **错误处理不够统一**：IPMI 命令响应中部分直接返回错误码，部分通过 `error()` 抛出异常，缺乏统一的错误码→标准响应映射层
- **升级状态机缺少持久化**：状态机状态存储在内存中，BMC 重启后状态丢失，可能导致升级流程中断后无法恢复
- **配置导入无事务性**：JSON/XML 导入过程中，部分属性写入 DB 后若后续失败，已写入数据不会回滚，可能导致配置部分生效
- **IMU 重试机制简单**：`component_communicate` 的重试发送（`retry_send_and_receive_msg`）使用固定次数重试，缺乏退避策略和超时动态调整
- **多主机同步依赖 MDB 回调**：主机间配置同步完全依赖 MDB 对象增删回调链，缺乏主动健康检查和状态对账机制
- **文件路径硬编码**：`/data/opt/`、`/data/upgrade/` 等路径散落在各模块中，缺乏统一的路径管理模块
