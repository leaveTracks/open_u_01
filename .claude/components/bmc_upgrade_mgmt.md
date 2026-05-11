---
component: bmc_upgrade_mgmt
layer: mds_framework
category: 业务组件
deps: [firmware_mgmt, ipmi_core, key_mgmt, persistence, file_transfer]
consumed_by: [redfish, web, cli, snmp, ipmi_core, hica]
primary_lang: [lua, c]
---

# bmc_upgrade_mgmt — BMC 固件升级管理组件，负责固件升级流程统一调度、固件包解析验签、生效仲裁、版本防回退与镜像双区管理

## 1. 职责概述

bmc_upgrade_mgmt（内部模块名 `bmc_upgrade`）是 openUBMC 固件升级子系统核心组件，运行于 MDS 框架之上，归属 `bmc_core` 子系统（启动层级 Level 2），负责统一管理 BMC 自身固件及其他众固件（BIOS、CPLD、MCU、PSU、存储控制器、网卡等）的全生命周期升级流程。

**核心能力**：

- **固件升级流程编排**：实现四阶段升级协议（Initialize、Prepare、Process、Finish），通过信号与回调机制驱动各固件子模块（BIOS、CPLD、MCU 等）有序完成升级。在 Prepare/Process/Finish 三个阶段之间插入公共前置/后置处理动作，各子模块实现自己的 prepare/process/finish 逻辑。

- **三阶段超时管控与故障恢复**：Prepare 阶段超时（默认 1 分钟）、Process 阶段超时（默认 1 小时）、Finish 阶段超时（默认 1 分钟）独立计时，超时后按 TimeoutPolicy 策略处理（0：无动作，1：复位 BMC）。升级失败后支持恢复升级（FirmwareResumeSupported），从断点阶段续传。

- **双区镜像管理与回滚**：BMC 固件维护 Image1/Image2 双分区，记录 ActiveImage（当前活动分区）、LastAction（上次触发重启的动作：Upgrade/Rollback/NoAction）、LastUpgradeResult（上次升级结果：未执行/成功/失败）。支持镜像倒换回滚和导出特定固件。

- **串行升级与并行升级双模式**：默认串行模式（Serial），按任务队列串行执行固件升级；支持并行模式（Parallel），通过 bmc.kepler.UpdateService.ParallelUpdate 接口一次性提交多个升级子任务，各子任务的 Prepare/Process/Finish 阶段并发执行，互斥约束通过 MutuallyExclusiveFirmwares 配置和子模块 prepare 阶段错误码反馈处理。

- **升级生效分离管理**：固件升级（写入存储）与固件生效（实际运行）为两个独立任务。升级完成后，BMC 本身通过复位生效；其他固件（如 CPLD）向 firmware_mgmt 注册生效条件（PowerOff/PowerOn/ResetBMC/ResetTargetDevice），满足条件时由 firmware_mgmt 统一触发；也支持主动生效（StartActive）。[PATENT:bmc_upgrade-active-rollback]

- **固件包安全校验**：HPM 包完整性校验（via secure_tar_unzip）、CMS/PKCS/PSS 多签名算法验签、AES-CBC-128 解密、根证书链验证、厂商自定义验签扩展。支持版本吊销列表（FirmwareRevocationList）防止已知问题版本误升级。[PATENT:bmc_upgrade-security-chain]

- **暂存升级（Staged Upgrade）**：支持暂存生效模式——升级包先解析并写入目标分区，但不立即生效，待管理员调用 ActiveStagedFirmwares 统一触发，或 DiscardStagedFirmwares 丢弃暂存固件。

- **白牌包升级**：产品管理组件对接固件管理组件，解析白牌包中的 update.cfg、filelist.cfg、web_custom.xml，实现定制文件导入和 Web 属性定制。

- **整包升级（FullImage）**：通过 FullImageUnpack 解析包含多固件的整包文件，自动识别固件类型并分发到对应的升级通道。

- **固件信息统一管理**：通过 FirmwareInventory 资源协作接口管理所有已注册固件的基础信息（Id、Name、Version、ReleaseDate、Manufacturer、Updateable、ActiveMode、Location、FirmwareType 等），支持 Add/Delete/GetAllFirmwareInfo/GetFirmwareList 操作。

- **防版本回退**：每个固件通过 ComponentID 和 ComponentIDEx 唯一标识，支持 LowestSupportedVersion 和 RevisionNumber 双重防回退机制，结合 RevokedVersions 吊销列表，确保只有合法的、不早于最低版本的固件才能被升级。

- **升级进度实时上报**：各固件子模块通过 UpdateUpgradeStatus 方法上报进度（0-100）和错误码，集中通过 GetUpdateProgress 对外展示。

**与 firmware_mgmt 的关系**：`bmc_upgrade` 是 BMC 固件升级的入口组件，对外暴露 `bmc.kepler.UpdateService` 主接口并处理 BMC 自身升级逻辑（如双区切换、BMC 复位）；`firmware_mgmt` 是更底层的固件管理通用框架，负责固件信息管理（FirmwareInventory/FirmwareInfo）、生效管理（FirmwareActive/FirmwareActiveInfo）、以及子固件对象的调度。两者通过 D-Bus 信号和方法调用紧耦合协作。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| bmc.kepler.UpdateService | 提供 | MDB/D-Bus | 固件升级主服务入口，含 StartUpgrade、ParallelUpdate、Rollback、Export 等方法 |
| bmc.kepler.UpdateService.UpdateMgmt | 提供 | MDB/D-Bus | BMC 升级管理配置子接口，含 DowngradeAllowed、ActiveImage、RevokedVersions、OnetimeUpdateEnabled 等属性 |
| bmc.kepler.UpdateService.FirmwareActive | 提供/消费 | MDB/D-Bus | 固件生效管理接口，含 StartActive、RegisterActiveAction、UpdateActiveStatus 等方法 |
| bmc.kepler.UpdateService.FirmwareActiveInfo | 提供 | MDB/D-Bus | 单个固件生效信息资源（FirmwareId、ActiveCondition、ActiveStatus、SystemId） |
| bmc.kepler.UpdateService.FirmwareInventory | 提供 | MDB/D-Bus | 固件资产清单接口，含 Add、Delete、GetAllFirmwareInfo、GetFirmwareList |
| bmc.kepler.UpdateService.FirmwareInfo | 提供 | MDB/D-Bus | 单个固件详细信息（Id、Name、Version、ReleaseDate、Manufacturer、Updateable、FirmwareType 等 20+ 属性） |
| UpgradePrepareSignal | 发出 | D-Bus Signal | 固件 Prepare 阶段信号，携带 SystemId、FirmwareType、CfgPath、FilePath |
| UpgradeProcessSignal | 发出 | D-Bus Signal | 固件 Process 阶段信号，携带 SystemId、FirmwareType、FileName |
| UpgradeFinishSignal | 发出 | D-Bus Signal | 固件 Finish 阶段信号，携带 SystemId、FirmwareType |
| RollbackSignal | 发出 | D-Bus Signal | 固件回滚信号，携带 SystemId、Id |
| ExportSignal | 发出 | D-Bus Signal | 固件导出信号，携带 SystemId、Id |
| bmc.JD.UpdateService / bmc.CMCC.UpdateService | 提供 | MDB/D-Bus | 厂商定制接口，JD 提供带内更新开关（InbandFirmwareUpdateEnable），CMCC 提供带内更新开关 |

## 3. 内部模块

组件按功能域分为以下几层：

**第 1 层 -- 主应用入口与流程编排**：
- `main.lua` -- skynet 服务入口，注册 `bmc_upgrade` 唯一服务名，加载 MDS 应用框架。
- `app.lua` -- BMC 升级应用核心类。初始化 D-Bus 服务对象，注册 UpdateService/UpdateMgmt 属性与方法回调，绑定 Prepare/Process/Finish 三阶段信号，管理升级任务生命周期，处理串行/并行升级调度。
- `callbacks/mc.lua` -- MDS 框架回调实现。处理 D-Bus 方法调用分发、属性读写、信号发送、接口级权限校验。

**第 2 层 -- 升级流程核心引擎**：
- `upgrade_service.lua` -- **升级流程主控模块**。StartUpgrade 入口：解析升级包路径，校验任务队列上限（并行任务上限 5、等待队列上限 10），创建升级任务，下发 UpgradePrepareSignal，进入四阶段状态机（Initialize -> Prepare -> Process -> Finish）。每个阶段通过 D-Bus Signal 通知各子模块，等待子模块通过 PrepareReply/ProcessReply/FinishReply 回复结果，超时则标记失败。
- `parallel_upgrade_service.lua` -- **并行升级调度模块**。管理并行升级主任务与子任务关系，处理互斥约束校验（同 ComponentID/ComponentIDEx 不支持并行；硬件对象间如管理板与接口卡禁止并行），控制并行任务数上限（CSR 配置，默认 5），超出上限的任务排队等待，本地升级任务优先处理以释放存储资源。并行升级与串行升级互斥——并行升级执行期间拒绝串行升级请求。
- `upgrade_state_machine.lua` -- **升级状态机**。管理每个升级任务的完整生命周期状态：Idle -> Initializing -> Preparing -> Processing -> Finishing -> Activating -> Completed/Failed。记录进度百分比，处理阶段间的状态转换和异常回退。
- `task_manager.lua` -- **升级任务管理器**。创建/销毁任务对象，维护任务 ID 分配，管理任务队列（活跃任务队列 + 等待队列），支持任务查询（GetUpgradeStatus、GetUpdateProgress）、任务取消。

**第 3 层 -- 固件包处理与安全校验**：
- `firmware_parser.lua` -- **固件包解析模块**。HPM 包完整性校验（via secure_tar_unzip C 库），CMS 签名验证，固件类型提取（FirmwareType），配置文件（.cfg）和固件二进制文件分离。ParseFirmwarePackage 接口入口。
- `signature_verifier.lua` -- **多签名算法验签模块**。支持 PKCS#1 v1.5、PSS（Probabilistic Signature Scheme）两种签名模式，根证书链验证（pss root certificate），升级密钥解密（AES-CBC-128），厂商自定义验签扩展（通过 CustomVerifyEnabled 开关加载 CustomVerifyLibraryName.so 库执行自定义 parse_hpm_file）。CheckFirmwareType 校验升级包与预期固件类型匹配。[PATENT:bmc_upgrade-multi-signature]
- `firmware_encryption.lua` -- **固件加解密模块**。HPM 包 AES-CBC-128 解密，升级密钥管理（从 key_mgmt 组件获取 UpgradeKeyDomainId 对应的解密密钥），解密失败日志（rsa_decrypt failed 常见错误码定位）。
- `revocation_checker.lua` -- **版本吊销检查模块**。维护 RevokedVersions 列表（最大 100 个版本号），校验待升级固件的目标版本不在吊销列表中。支持 AddRevokedVersions、RemoveRevokedVersions、ClearRevokedVersions 操作。RevokedVersionEnabled 开关控制检查是否启用。

**第 4 层 -- BMC 双区镜像管理**：
- `image_manager.lua` -- **BMC 双区镜像管理模块**。管理 ActiveImage 属性（Image1=0x01 / Image2=0x02），LastAction（本次重启原因：NoAction/Upgrade/Rollback），LastUpgradeResult（上次升级结果），UpdateStage 升级阶段追踪（0=未升级 -> 5=生效完成）。Rollback 方法执行镜像倒换回滚，Export 方法导出固件镜像。
- `restore_config.lua` -- **恢复出厂设置模块**。RestoreFactorySettingsOption 属性控制升级 BMC 固件前配置清除策略（1=只保留 BOOT 区，2=只保留配置区，3=保留 BOOT 区和配置区，4=不保留）。发出 RestoreFactorySettings 信号携带 PreserveList。

**第 5 层 -- 固件生效管理**：
- `activation_service.lua` -- **生效服务模块**。与 firmware_mgmt 的 FirmwareActive 接口协作：接收子模块的 RegisterActiveAction（注册生效条件和动作），管理生效等待队列，检测生效条件满足后自动触发生效（AutoFirmwareActivationEnabled 自动生效开关）。OnetimeUpdateEnabled 控制是否对待升级部件全部进行分区升级。
- `pending_firmware_manager.lua` -- **待生效固件管理器**。GetPendingFirmwareList 接口：查询所有待生效固件及其 ActiveStatus（ToBeActivated/Activating/Activated），管理 Stage 暂存升级和 ActiveStagedFirmwares 暂存生效。

**第 6 层 -- 固件信息与资产管理**：
- `firmware_inventory.lua` -- **固件资产清单管理**。管理 FirmwareInventory 资源协作接口，注册 Add/Delete/GetAllFirmwareInfo/GetFirmwareList 方法。每个固件通过 FirmwareInfo 接口暴露 20+ 属性。固件信息在子模块启动时通过 Add 方法注册到 firmware_mgmt。
- `component_registry.lua` -- **固件组件注册表**。维护 ComponentID + ComponentIDEx 到固件类型的映射，用于防止重复注册和升级调度时的固件查找。

**第 7 层 -- 配置与适配层**：
- `csr_config.lua` -- **CSR 配置读取模块**。读取 FirmwareComponentInfo（固件升级允许列表、RevisionNumber 防回退）、ActiveComponentInfo（允许生效的固件名）、MutuallyExclusiveFirmwares（互斥升级关系）、ParallelLimitConfig（并行任务上限）。
- `customization.lua` -- **定制项适配模块**。处理 Custom_AsyncFirmwareUpdate 定制项（异步升级策略开关，on/off），ManufacturerValidateEnabled 厂商校验开关，FirmwareUpdateFromHostEnable 带内升级开关，InbandFirmwareUpdateEnable 厂商定制带内更新开关。

## 4. 数据流

```
                          ┌──────────────────────────────────────────┐
                          │          外部接口层 (Redfish / Web / CLI)  │
                          │   POST /redfish/v1/UpdateService         │
                          │   或 busctl StartUpgrade / ParallelUpdate │
                          └──────────────┬───────────────────────────┘
                                         │ FilePath + Options
                          ┌──────────────▼───────────────────────────┐
                          │         bmc_upgrade app.lua              │
                          │   接口鉴权 + 参数校验 + 任务创建          │
                          └──────────────┬───────────────────────────┘
                                         │
              ┌──────────────────────────┼──────────────────────────┐
              │                          │                          │
    ┌─────────▼────────┐   ┌─────────────▼────────────┐  ┌─────────▼────────┐
    │ firmware_parser  │   │  upgrade_state_machine   │  │ task_manager     │
    │ HPM 包解压+验签  │   │  四阶段状态机管理        │  │ 任务队列+ID分配  │
    └─────────┬────────┘   └─────────────┬────────────┘  └─────────┬────────┘
              │                          │                          │
              │ FirmwareType + CfgPath    │                          │
              ▼                          ▼                          │
    ┌─────────────────┐   ┌──────────────────────────────┐         │
    │ signature       │   │   upgrade_service (主控)      │         │
    │ _verifier       │   │  发送阶段信号 + 等待回复       │         │
    │ 签名/验签/解密   │   │  超时检测 + 错误处理          │         │
    └─────────────────┘   └──────────┬───────────────────┘         │
                                     │                              │
              ┌──────────────────────┼──────────────────────┐       │
              │                      │                      │       │
    ┌─────────▼────────┐  ┌─────────▼────────┐  ┌─────────▼───────▼──┐
    │UpgradePrepare    │  │UpgradeProcess    │  │UpgradeFinish        │
    │Signal            │  │Signal            │  │Signal               │
    │(SystemId,        │  │(SystemId,        │  │(SystemId,           │
    │ FirmwareType,    │  │ FirmwareType,    │  │ FirmwareType)       │
    │ CfgPath, FilePath)│  │ FileName)        │  │                     │
    └─────────┬────────┘  └─────────┬────────┘  └─────────┬───────────┘
              │                      │                      │
              ▼                      ▼                      ▼
    ┌───────────────────────────────────────────────────────────────┐
    │              D-Bus Signal 总线 → 各固件子模块                  │
    │  bios / cpld / mcu / vrd / fpga / dpu / storage / nic /      │
    │  power_mgmt / general_hardware ...                            │
    │                                                               │
    │  子模块收到信号后：                                              │
    │  1. Prepare 阶段：确认升级消息目标，判断是否允许升级，回复       │
    │     PrepareReply(PrepareResult)                                │
    │  2. Process 阶段：解密数据写入 flash，回复                      │
    │     ProcessReply(ProcessResult)                                │
    │  3. Finish 阶段：执行 first boot 脚本，注册生效模式，回复        │
    │     FinishReply(FinishResult)                                  │
    └──────────┬──────────────────────────────────┬─────────────────┘
               │                                  │
               ▼                                  ▼
    ┌──────────────────────┐        ┌──────────────────────────┐
    │  firmware_mgmt        │        │  activation_service      │
    │  RegisterActiveAction │        │  StartActive / 自动触发生效│
    │  + 生效条件裁决         │        │  + 复位/下电/重启执行     │
    └──────────────────────┘        └──────────────────────────┘
               │                                  │
               ▼                                  ▼
    ┌──────────────────────────────────────────────────────────────┐
    │            硬件执行层 (Flash 写入 / BMC 复位 / CPLD 生效)      │
    └──────────────────────────────────────────────────────────────┘
```

**关键数据流说明**：

1. **升级请求入口--任务创建**：外部（Redfish/Web/CLI/SNMP）调用 StartUpgrade(FilePath, AdditionalOptions) 或 ParallelUpdate(UpgradeOptions, Packages)。`app.lua` 鉴权通过后，`upgrade_service` 创建 UpgradeTask 对象，分配 TaskId，入队。

2. **解包与验签**：`firmware_parser` 解析 HPM 包（secure_tar_unzip），`signature_verifier` 进行 CMS 验签（PKCS/PSS），`firmware_encryption` 进行 AES-CBC-128 解密。厂商验签扩展通过 `CustomVerifyEnabled` 控制，加载 `/opt/bmc/luaclib/xxx.so` 的 `parse_hpm_file` 方法。

3. **四阶段状态机流转**：`upgrade_state_machine` 驱动任务从 Idle -> Initializing（解包验签）-> Preparing（发送 UpgradePrepareSignal，等待子模块 PrepareReply，超时 1min）-> Processing（发送 UpgradeProcessSignal，等待子模块 ProcessReply，超时 1h）-> Finishing（发送 UpgradeFinishSignal，等待子模块 FinishReply，超时 1min）-> Activating（注册生效动作，发起生效）-> Completed/Failed。

4. **子模块回复路径**：各固件子模块通过 D-Bus 调用 PrepareReply/ProcessReply/FinishReply/UpdateUpgradeStatus 方法向 bmc_upgrade 上报结果和进度。进度通过 UpdateProgress 结构（TaskName、Firmware、Percentage、TaskState、ErrorCode、EstimatedRemainingTime）实时更新。

5. **生效流程**：升级完成后，子模块调用 RegisterActiveAction 向 firmware_mgmt 注册生效条件（ActiveCondition：None/PowerOff/PowerOn/ResetBMC/ResetTargetDevice）和生效模式。firmware_mgmt 检测到条件满足后自动触发，或手动调用 StartActive 主动生效。BMC 自身的生效通过复位（ResetBMC）实现。

6. **并行升级特殊流程**：ParallelUpdate 创建主任务和多个子任务，各子任务的 Prepare/Process/Finish 阶段并发发送信号。各子模块在 prepare 阶段可返回错误码拒绝并行升级。互斥约束通过 MutuallyExclusiveFirmwares CSR 配置表检查，冲突任务排队等待。

7. **BMC 双区管理**：升级写入非活动分区（Image2），写入完成后设置启动标志位，BMC 复位时从新分区启动。如果新分区启动失败，硬件自动回退到旧分区（Image1）。`image_manager` 追踪 ActiveImage、LastAction、LastUpgradeResult 等状态。

## 5. 依赖关系

```
bmc_upgrade_mgmt
├── 依赖的 MDS 框架组件
│   ├── mc.class (类系统)
│   ├── mc.singleton (单例模式)
│   ├── mc.logging (日志)
│   ├── mc.mdb (D-Bus 总线)
│   ├── mc.mdb.object_manage (对象生命周期)
│   ├── mc.orm.object_manage (ORM 对象管理)
│   ├── mc.orm.tasks (协程任务)
│   ├── mc.privilege (权限)
│   ├── mc.context (上下文)
│   ├── mc.signal (信号)
│   ├── mc.mc_admin (依赖检查)
│   └── mc.mdb.micro_component.{reboot, debug} (重启/调试)
├── 依赖的外部库
│   ├── skynet (协程框架)
│   ├── libsecure_tar (HPM 包解压 C 库)
│   ├── libcrypto (OpenSSL AES/PKCS/PSS C 库)
│   └── cjson (JSON 序列化)
├── 依赖的同进程组件 (bmc_core 子系统)
│   ├── firmware_mgmt → 核心依赖：固件信息管理 + 生效管理 + 子固件调度
│   ├── ipmi_core → IPMI 升级命令通道
│   ├── bmc_time → 时间获取（ReleaseDate）
│   └── bmc_network → 远程升级文件传输适配
├── 依赖的跨进程组件
│   ├── key_mgmt → 升级密钥管理（UpgradeKeyDomainId 密钥获取）
│   ├── persistence → 配置持久化
│   ├── hwdiscovery → 硬件发现
│   ├── file_transfer → 远程文件下载（FTP/TFTP/HTTP/NFS/SCP）
│   └── soctrl → 传感器控制
├── 依赖的下游固件子模块（通过 D-Bus Signal 通信）
│   ├── bios → BIOS 固件升级
│   ├── general_hardware → CPLD/MCU/VRD/FPGA/DPU/SmartNIC 升级
│   ├── power_mgmt → PSU 电源固件升级
│   ├── storage → 存储控制器/硬盘固件升级
│   ├── network_adapter → 网卡固件升级
│   ├── compute_mgmt → 计算组件固件升级
│   ├── chassis → 机箱管理固件升级
│   ├── pcie_device → PCIe 设备固件升级
│   └── hica → 系统启动配置
├── 依赖的 MDS 微组件
│   ├── bmc_upgrade.service (MDS 服务基类)
│   ├── bmc_upgrade.client (D-Bus 客户端)
│   ├── bmc_upgrade.update_service (UpdateService 接口)
│   ├── bmc_upgrade.update_service.update_mgmt (UpdateMgmt 子接口)
│   ├── bmc_upgrade.update_service.firmware_active (生效接口)
│   ├── bmc_upgrade.update_service.firmware_inventory (固件清单接口)
│   └── bmc_upgrade.debug.service (调试服务, 可选)
└── 下游消费者
    ├── redfish → 通过 /redfish/v1/UpdateService 提供 RESTful 升级接口
    ├── web → Web 固件升级与信息展示界面
    ├── cli → CLI 命令升级 (ipmcset -t maintenance upgrade)
    ├── snmp → SNMP 升级 MIB 接口
    ├── ipmi_core → IPMI OEM 升级命令
    ├── hica → 子系统启动时注册升级组件
    ├── rackmount → 机架管理接口
    ├── bingo → 构建工具升级
    └── qemu → QEMU 虚拟 BMC 调试升级
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| UpdateMgmt.DowngradeAllowed | true | Boolean | 是否允许降级升级，设为 false 时拒绝升级版本低于当前版本的固件包 |
| UpdateMgmt.DowngradeDisabled | false | Boolean | 降级禁用开关（profile_schema 中的等效配置项，ImportAndExport） |
| UpdateMgmt.OnetimeUpdateEnabled | false | Boolean | 是否对待升级部件全部分区升级 |
| UpdateMgmt.RevokedVersionEnabled | false | Boolean | 自定义吊销版本号功能开关 |
| UpdateMgmt.RevokedVersions | [] | String[] | 自定义吊销版本号列表，最大 100 个，单个版本号长度限制 32 字符 |
| UpdateMgmt.RestoreFactorySettingsOption | 0 | U8 | 升级前配置清除选项：1=只保留BOOT区，2=只保留配置区，3=保留BOOT区和配置区，4=不保留 |
| UpdateMgmt.ActiveImage | 1 | U8 | 当前活动镜像：0x01=Image1，0x02=Image2（只读） |
| UpdateMgmt.LastAction | 0 | U8 | 上次触发 BMC 重启的动作：0x00=NoAction，0x01=Upgrade，0x02=Rollback（只读） |
| UpdateMgmt.LastUpgradeResult | 0 | U8 | 上次升级结果：0x00=未执行升级，0x01=升级成功，0x02=升级失败（只读） |
| UpdateMgmt.LastUpgradeSuccess | true | Boolean | 当前固件升级是否成功，默认为 true（只读，emitsChangedSignal） |
| UpdateMgmt.UpdateStage | 0 | U8 | BMC 升级阶段追踪：0=未升级，1=开始升级，2=升级中，3=升级完成，4=生效中，5=生效完成（只读，emitsChangedSignal） |
| UpdateService.UpgradeKeyDomainId | 4 | U32 | 固件升级解包使用的密钥的 domain id（只读） |
| UpdateService.UpgradingFlag | false | Boolean | 当前是否存在升级任务（只读） |
| UpdateService.ParallelSupported | true | Boolean | 当前版本是否支持并行升级（只读） |
| UpdateService.UpgradeMode | "Serial" | String | 当前升级模式：Serial（串行）或 Parallel（并行）（只读） |
| UpdateService.TimeoutPolicy | 0 | U8 | 升级超时处理策略：0=无动作，1=复位BMC（只读） |
| UpdateService.ManufacturerValidateEnabled | false | Boolean | 是否支持升级时进行厂商校验 |
| UpdateMgmt.DowngradeAllowed | true | Boolean | 降级允许使能开关 |
| FirmwareUpdateFromHostEnable | false | Boolean | 带内（Host to BMC）固件更新使能开关（ImportAndExport） |
| FirmwareRevocationEnabled | false | Boolean | 固件吊销列表功能开关（ImportAndExport） |
| FirmwareRevocationList | [] | String[] | 固件吊销版本列表（ImportAndExport） |
| CSR: FirmwareComponentInfo.ComponentID | None | U8 | 固件 ID，范围 0-255，与 ComponentIDEx 唯一标识一个固件 |
| CSR: FirmwareComponentInfo.ComponentIDEx | 4294967295 | U32 | 固件扩展 ID |
| CSR: FirmwareComponentInfo.Name | None | String | 固件名称 |
| CSR: FirmwareComponentInfo.RevisionNumber | 0 | U8 | 软件 SR 配置的 Revision，防回退 |
| CSR: FirmwareComponentInfo.RevisionNumber4User | 0 | U8 | 用户设置的 Revision，防回退 |
| CSR: FirmwareComponentInfo.FirmwareResumeSupported | true | Boolean | 是否支持恢复升级 |
| CSR: FirmwareComponentInfo.ComponentInitTime | 0 | U16 | 固件初始化时间，达到后触发升级 |
| CSR: FirmwareComponentInfo.TimeoutThreshold | 120 | U16 | 升级监控最大超时时间，范围 0-240 秒 |
| CSR: ActiveComponentInfo.Name | None | String | 允许生效的固件名 |
| CSR: ActiveComponentInfo.ComponentInitTime | 0 | U16 | 待生效固件初始化时间 |
| CSR: MutuallyExclusiveFirmwares.CurrentFirmwareId | None | String | 正在升级的固件 ID（ComponentID+ComponentIDEx 组合） |
| CSR: MutuallyExclusiveFirmwares.ExclusiveFirmwareIds | [] | String[] | 禁止同时升级的固件 ID 列表 |
| Custom: Custom_AsyncFirmwareUpdate | "off" | String | 是否采用异步升级策略："on"=Redfish 异步升级，"off"=升级与生效分离 |
| Custom: CustomVerifyEnabled | false | Boolean | 客户签章定制使能 |
| Custom: CustomVerifyLibraryName | "" | String | 客户签名验证定制库名称（.so 文件） |
| CSR: ParallelLimitConfig.MaxParallelTasks | 5 | U8 | 并行升级最大同时执行任务数 |
| CSR: ParallelLimitConfig.MaxWaitingTasks | 10 | U8 | 并行升级等待队列最大任务数 |
| FirmwareActiveInfo.ActiveCondition | None | String | 固件生效条件：None/PowerOff/PowerOn/ResetBMC/ResetTargetDevice |
| FirmwareActiveInfo.ActiveMode | None | String | 生效模式（子模块启动时注册） |
| FirmwareActiveInfo.ActiveStatus | None | String | 生效状态 |

## 7. 已实现创新点

1. **四阶段通用升级协议**：定义 Initialize-Prepare-Process-Finish 四阶段标准升级流程，每个阶段通过 D-Bus Signal 向所有注册的固件子模块广播，子模块按各自逻辑回复，框架统一管理阶段超时和错误回滚。各阶段超时时间独立配置（Prepare 1min / Process 1h / Finish 1min），超时后按 TimeoutPolicy 处理。该协议屏蔽了不同固件硬件接口的差异性，新增固件类型只需实现三个回复方法即可接入升级流程。[PATENT:bmc_upgrade-protocol]

2. **并行升级与互斥调度算法**：将多个独立固件的升级任务并发执行，相同 ComponentID/ComponentIDEx 的固件互斥调度。通过 MutuallyExclusiveFirmwares CSR 配置表定义复杂的互斥关系（如管理板与接口卡禁止并行），子模块在 Prepare 阶段可返回错误码拒绝并行。并行任务数上限可配置（默认 5），超限任务排队，本地升级任务优先处理以释放存储资源。并行与串行升级之间互斥保护。[PATENT:bmc_upgrade-parallel-arbiter]

3. **多签名算法兼容体系**：同时兼容 PKCS#1 v1.5 和 PSS 两种 RSA 签名模式，支持过渡版本预埋双签名校验能力。避免因签名算法升级导致旧版本 BMC 无法验证新版本固件包的问题。通过根证书链验证 + AES-CBC-128 解密 + 厂商可扩展的 `parse_hpm_file` 自定义验签钩子，构建完整的安全校验链路。[PATENT:bmc_upgrade-multi-signature]

4. **升级生效分离与生效条件仲裁**：固件升级（写入存储）与固件生效（实际运行）分为两个独立任务。各固件通过 RegisterActiveAction 向 firmware_mgmt 注册生效条件（PowerOff / PowerOn / ResetBMC / ResetTargetDevice），firmware_mgmt 统一监控生效条件并在满足时自动触发，避免多固件同时触发生效导致的系统状态冲突。BMC 本身的生效（复位）作为全局生效动作的最后执行项。[PATENT:bmc_upgrade-active-rollback]

5. **版本防回退三重保障**：LowestSupportedVersion（固件声明的最低支持版本）+ RevisionNumber（SR 配置和用户配置双通道）+ RevokedVersions 吊销列表，三层面构建版本防回退和问题版本禁入机制。吊销列表支持动态增删（AddRevokedVersions/RemoveRevokedVersions/ClearRevokedVersions），最大 100 个条目。[PATENT:bmc_upgrade-revocation]

6. **镜像双区热备与自动回退**：BMC 固件维护 Image1/Image2 双分区。升级写入非活动分区，写入完成后设置启动标志位，BMC 复位时加载新分区。如果新分区启动失败，硬件自动回退到旧分区。通过 ActiveImage、LastAction、LastUpgradeResult 三个属性完整追踪镜像状态，支持手动镜像倒换回滚（Rollback）。[PATENT:bmc_upgrade-dual-image]

7. **暂存生效机制**：支持 Stage 暂存模式——升级包解析固件后不立即生效（Stage=true），暂存到目标分区等待管理员决策。管理员可调用 ActiveStagedFirmwares 批量触发生效或 DiscardStagedFirmwares 批量丢弃，实现计划性的多固件同步生效，降低分散升级导致的操作失误风险。[PATENT:bmc_upgrade-staged-firmware]

8. **升级恢复与断点续传**：FirmwareResumeSupported 开关控制升级失败后的恢复行为。恢复升级从上次失败的阶段（而非初始阶段）继续执行，避免重复已完成的工作。对于 Process 阶段长时间（可达 1 小时）的 flash 写入操作，断点续传可显著降低失败重试时间。

9. **异步升级策略**：通过 Custom_AsyncFirmwareUpdate 定制项支持异步升级策略——Redfish 标准升级接口在暂存模式下，升级提交后不立即执行，而是等待生效条件满足后再开始升级流程，适用于需要计划性停机的生产环境。

## 8. 设计局限与改进方向

1. **BMC 升级与子固件升级耦合在同一组件**：升级流程编排（发送信号、等待回复、超时管理）与 BMC 双区管理逻辑耦合在 bmc_upgrade 中。当 BMC 自身升级失败需要回滚时，回滚逻辑与通用升级状态机交织，增加了状态管理的复杂度。建议将通用固件升级调度框架和 BMC 特有逻辑分离为两个独立模块。

2. **并行升级冲突检测依赖子模块合作**：并行升级的冲突检测主要依赖 CSR 配置的 MutuallyExclusiveFirmwares 静态表和子模块在 Prepare 阶段的动态拒绝，缺乏主动的硬件资源占用冲突检测机制（如两个固件共享同一 I2C 总线或 SPI flash 控制器时可能发生物理冲突）。

3. **升级阶段超时时间固定**：Prepare/Process/Finish 三阶段的超时时间全局固定（1min/1h/1min），不同固件的 flash 写入速度差异巨大（CPLD vs BMC NAND），固定的超时时间对部分慢速设备过紧而对快速设备过于宽松。建议通过 FirmwareComponentInfo.TimeoutThreshold CSR 配置项细化为每个固件每个阶段独立配置。

4. **暂存升级的存储空间管理**：暂存升级将固件包缓存到本地（/tmp 目录），多固件并行暂存时缺乏统一的存储空间配额管理。虽然有 MaxPackageSizeMiB 属性用于声明每个固件的空间需求，但缺乏全局性的暂存空间水位控制，在存储接近满载时可能导致写入失败。

5. **版本吊销列表无有效期概念**：RevokedVersions 仅记录版本号，不区分永久吊销和临时吊销（如特定版本在特定硬件配置下有问题），缺乏吊销原因记录和吊销有效期管理，运维人员难以追踪吊销历史。

6. **固件升级无增量升级支持**：当前仅支持全量固件包升级（整包 HPM），不支持增量/差分升级（delta upgrade）。对于大固件（如 BMC 主固件数百 MB），每次升级传输全量数据，对带宽和 BMC 存储空间要求较高。

7. **缺少升级前环境健康检查**：升级前未系统性地检查目标固件所在硬件的健康状态（如 flash 坏块数量、文件系统剩余空间、电源状态），可能导致升级过程中因硬件异常而失败，而失败原因难以区分是固件包问题还是硬件问题。

8. **缺少升级操作审计日志的标准化输出**：升级成功/失败的关键事件虽有日志记录，但缺乏结构化的操作审计日志（操作者、操作时间、目标固件、源版本、目标版本、失败原因码）用于合规审计和问题回溯。
