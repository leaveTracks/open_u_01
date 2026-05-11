# BMC 固件升级流程

## 1. 触发入口

固件升级有四个入口渠道，最终汇聚到 `firmware_mgmt`（`bmc.kepler.firmware_mgmt` 服务）的统一编排：

| 入口 | 触发方式 | 关键文件 |
|------|---------|---------|
| Web UI | `POST /api/upgrade` 上传 `.hpm` 包 | `rackmount/interface_config/web_backend/plugins/orchestrator/firmware_update.lua:33-61` |
| Redfish | `POST /redfish/v1/UpdateService` SimpleUpdate/ParallelUpdate actions | `rackmount/interface_config/redfish/plugins/orchestrator/update_service.lua:53-80` |
| IPMI | IPMI firmware update command via `syssdm` orchestrator | `hica/apps/syssdm/src/lualib/syssdm_app.lua:49-76` |
| auto-update | DTS / OBS 自动推送 + `AutoFirmwareActivationEnabled` 属性 | `FirmwareActive` 接口 (`storage/gen/storage/json_types/FirmwareActive.lua:684`) |

**入口校验**：
- Redfish/Web UI 层校验 `.hpm` 扩展名、传输协议（`TransferProtocol` 与 ImageURI 前缀一致性）、本地文件存在性与权限（`update_service.lua:82-155`）
- `ForceUpdate`/`Stage`/`Targets` 参数转换为 `AdditionalOptions` 字典下发
- `syssdm` 通过 `cmd_service/router.lua` 的 D-Bus 信号方式将命令路由到各子系统的 `UpgradePrepareSignal` / `UpgradeProcessSignal` / `UpgradeFinishSignal`

## 2. 升级四阶段流程

全流程由 `firmware_mgmt` 统一编排，通过 D-Bus 信号广播给各组件，组件按 `FirmwareType` 过滤自己的类型后执行。四个信号依次为：

```
firmware_mgmt
  │
  ├─(1) UpgradePrepareSignal(system_id, firmware_type, cfg_path, hpm_path, parameters)
  │   └─→ 组件: on_upgrade_prepare() → PrepareReply()
  │
  ├─(2) UpgradeProcessSignal(system_id, firmware_type, file_path, parameters)  
  │   └─→ 组件: on_upgrade_process() → ProcessReply()
  │
  ├─(3) UpgradeFinishSignal(system_id, firmware_type, parameters)
  │   └─→ 组件: on_upgrade_finish() → FinishReply()
  │
  └─(4) ActiveProcessSignal(system_id, firmware_type)  [仅需生效的固件类型]
      └─→ 组件: on_active_process() → ActiveProcessReply()
```

### 2.1 Prepare 阶段（准备）

**目标**：校验前置条件、解析固件配置文件、记录升级前版本号。

**通用流程**：
1. 按 `FirmwareType` 过滤（如 `Drive`、`Raid`、`Nic`），不匹配则直接返回
2. 检查升级互斥：`is_xxx_upgrading == true` 则返回 `IN_UPGRADING(36)`
3. `chown` 配置文件与 HPM 包到 `secbox` 用户（UID/GID=104）
4. 解析 `update.cfg` 获取各 Firmware 段的 `ComponentID`/`ComponentIDEx`/`Model`
5. 记录升级前固件版本号（`before_upgrade_version`）
6. 设置 `is_xxx_upgrading = true` 阻止并发
7. 调用 `PrepareReply(system_id, firmware_type, version_str, ret_code, parameters)` 回复

**各组件差异**：

| 固件类型 | FirmwareType | 组件 | 额外前置检查 |
|---------|-------------|------|------------|
| 硬盘 | `Drive` | storage | OS 上电（SMBIOS=3, power=ON）、在位硬盘存在、加下电锁（`fructrl_handle:93-185`） |
| RAID 控制器 | `Raid` | storage | SMBIOS 就绪 + 电源 ON、OOB 支持的控制器存在（`controller_upgrade.lua:51-73`） |
| 网卡 | `Nic` | network_adapter | 网卡固件对象存在、电源状态检查、加上电锁（`network_adapter_upgrade.lua:66-80`） |
| VRD/MCU/FPGA/SR | 各类型 | general_hardware | 各子系统自定 |

**关键文件与行号**：
- `storage/src/lualib/upgrade/drive_upgrade.lua:256-317` -- drive prepare
- `storage/src/lualib/upgrade/controller_upgrade.lua:95-136` -- controller prepare
- `network_adapter/src/lualib/upgrade/network_adapter_upgrade.lua:83-127` -- nic prepare
- `storage/src/lualib/upgrade/parser_cfg.lua:51-77` -- cfg 解析
- `storage/src/lualib/upgrade/fructrl_handle.lua:70-91` -- 下电锁
- `storage/src/lualib/upgrade/upgrade_defs.lua:13-18,20-47` -- 常量

### 2.2 Process 阶段（刷写/烧录）

**目标**：解压固件包，将固件写入目标设备，上报进度，完成后 `ProcessReply`。

**硬盘固件升级** (`drive_upgrade.lua:390-436`)：
1. 解析 `file_path` → dir + firmware_name
2. 根据 `Targets`（Redfish URI 列表）或 `model` 匹配获取目标硬盘列表
3. `secure_tar_unzip` 解压（限制 100M）
4. 逐个串行升级：`sml.pd_upgrade_firmware(drive.RefControllerId, drive.device_id, firmware_path)`
   - 每块盘前检查 OS 电源状态
   - 进度在 [20%, 90%] 区间按完成数/总数线性映射（`update_progress_range`）
5. 全部成功才返回 OK；任一失败返回 ERR 并 `clear_drive_upgrade_resource`

**RAID 控制器固件升级** (`controller_upgrade.lua:253-296`)：
1. 解析 `update.cfg` + 解压 `packet_raid.img`
2. 通过 `controller_firmware_mgmt` 获取匹配 ComponentID/ComponentIDEx 且 OOB 支持的控制器列表
3. 并行升级：创建 `parallel_scheduler`（容量=`RAIDParallelUpgradeCount`，默认 2）
   - 每个控制器 `fork` 一个协程，`scheduler:wait()` 获取槽位
   - 执行 `sml.upgrade_ctrl_process(ctrl_id, dir)`
   - 完成后 `scheduler:signal()` 释放槽位
4. 进度在 [20%, 90%] 区间映射
5. 全部成功才返回 OK；否则 ERR

**网卡固件升级** (`upgrade_flash.lua:102-147`, `upgrade_process.lua:200-224`)：
1. 系统上电时：缓存 `nic.hpm` 到 `/data/backup/nic/up_cfg/` ，直接返回 OK（flash 操作推迟到生效阶段下电时执行）
2. 系统下电时：解压 `nic.bin` → 加载 SPI 驱动（`sfc0_drv.ko`）→ 设置芯片路由 → 打开 `/dev/mtd0` → `mtd_api.erase` + `mtd_api.write` → `mtd_api.read` 回读校验 → 卸载驱动恢复路由

**进度上报**：
所有组件通过 `UpdateUpgradeStatus(system_id, firmware_type, result_code, progress, 'Running', parameters)` 实时推送进度（0-100）

**并行调度器** (`parallel_scheduler.lua:1-79`)：
- 基于协程 + 计数器 + `skynet.wait/wakeup` 的信号量模型
- `wait()`: 容量满则挂起当前协程到等待队列
- `signal()`: 释放一个槽位，唤醒等待队列中的下一个协程

### 2.3 Finish 阶段（完成/注册生效对象）

**目标**：清理升级上下文，注册待生效对象（ActiveAction），回复 `FinishReply`。

**硬盘固件** (`drive_upgrade.lua:439-523`)：
1. 构建 `ActiveAction` KeyValueTable：`FirmwareType=Drive`、`ActiveCondition=ResetTargetDevice`、`ActiveMode=None`、`ActiveStatus=Idle`、`TargetVersion`、`ComponentID` 等
2. 调用 `PFirmwareActiveFirmwareActiveRegisterActiveAction` 注册生效对象
3. 将升级成功的硬盘名持久化到 `local_db.UpgradedDrivesPendingActive` 表（防 BMC 重启丢失）
4. `clear_drive_upgrade_resource` 解锁下电锁

**RAID 控制器固件** (`controller_upgrade.lua:299-309`)：
- 直接清理资源，`FinishReply` OK

**网卡固件** (`upgrade_process.lua:227-275`)：
- 检查缓存目录是否有 `nic.hpm`
- 注册生效对象：`FirmwareType=Nic`、`ActiveCondition=PowerOff`、`ActiveMode=None`
- 网卡固件生效需系统下电时执行 flash 写入

### 2.4 Active 阶段（生效）

**目标**：在满足 ActiveCondition 时执行固件实际生效。

只有支持生效分离的固件类型（`Drive`、`Nic`）需要此阶段。

**硬盘固件生效** (`drive_upgrade.lua:539-628`)：
1. `firmware_mgmt` 下发 `ActiveProcessSignal`
2. 更新生效状态为 `Apply`（"Running"）
3. 从 `local_db.UpgradedDrivesPendingActive` 读取待生效硬盘列表
4. 遍历列表：对每块盘执行 `sml.pd_active_firmware(ctrl_id, device_id)`
5. 全部成功后更新状态为 `Ready`（"Completed"）并清空数据库记录
6. 调用 `FirmwareActiveFirmwareActiveActiveProcessReply`

**网卡固件生效** (`active_process.lua:149-180`)：
1. 更新状态为 `Apply`
2. 查找 `/data/backup/nic/up_cfg/` 下缓存的 `nic.hpm`
3. 加上电锁防系统中途上电
4. 解包 → 解析 `update.cfg` → 执行 `upgrade_flash.network_adapter_upgrade_flash`
5. 清理缓存文件与解压目录
6. 解锁上电锁

**生效状态机**：

| ActiveStatus | Redfish 映射 | 说明 |
|-------------|-------------|------|
| `Idle` | `Pending` | 待生效 |
| `Apply` | `Running` | 正在生效 |
| `Ready` | `Completed` | 生效完成 |
| `Exception` | `Exception` | 生效异常 |

## 3. 关键状态机

### 3.1 升级 FSM（固件管理侧）

```
                    StartUpgrade / ParallelUpdate
                           │
                           ▼
                    ┌──────────────┐
                    │   Pending    │
                    └──────┬───────┘
                           │ ParseFirmwarePackage
                           ▼
                    ┌──────────────┐
                    │  Preparing   │ ──→ UpgradePrepareSignal → 各组件 on_upgrade_prepare
                    └──────┬───────┘
                           │ PrepareReply(OK)
                           ▼
                    ┌──────────────┐
                    │  Processing  │ ──→ UpgradeProcessSignal → 各组件 on_upgrade_process
                    └──────┬───────┘
                           │ ProcessReply(OK)
                           ▼
                    ┌──────────────┐
                    │  Finishing   │ ──→ UpgradeFinishSignal → 各组件 on_upgrade_finish
                    └──────┬───────┘
                           │ FinishReply(OK)
                           ▼
                    ┌──────────────┐
                    │  Completed   │ (ActiveAction 注册完毕)
                    └──────────────┘
                           │
              StartActive / 满足 ActiveCondition
                           │
                           ▼
                    ┌──────────────┐
                    │  Activating  │ ──→ ActiveProcessSignal → 各组件 on_active_process
                    └──────┬───────┘
                           │ ActiveProcessReply(OK)
                           ▼
                    ┌──────────────┐
                    │   Active     │ (ActiveStatus=Ready)
                    └──────────────┘
```

### 3.2 组件侧升级互斥

每个组件内部维护 `is_xxx_upgrading` 标志：
- `drive_upgrade`: `self.is_drive_upgrading` -- `drive_upgrade.lua:163`
- `controller_upgrade`: `self.is_controller_upgrading` -- `controller_upgrade.lua:46`
- `network_adapter_upgrade`: `self.is_network_adapter_upgrading` + `self.is_network_adapter_activing` -- `network_adapter_upgrade.lua:43-44`

**互斥态错误码**：返回 `upgrade_defs.RET.IN_UPGRADING = 36`

**清理时机**：
- prepare 失败 → 立即调用 `clear_xxx_upgrade_resource` 清理标志
- process 成功或失败 → process 完成后清理标志
- finish 完成后清理标志
- Drive upgrade 任意失败路径都会 `clear_drive_upgrade_resource` 并解锁下电锁

### 3.3 Flash 分区管理（网卡）

网卡固件使用 SPI NOR Flash 进行固件存储：

| 参数 | 值 | 来源 |
|------|-----|------|
| SPI 驱动 | `/lib/modules/hibmc/sfc0_drv.ko` | `upgrade_defs.lua:24` |
| 设备路径 | `/dev/mtd0` | `upgrade_defs.lua:25` |
| SPI 时钟 | 4 MHz | `upgrade_defs.lua:27` |
| Flash 起始地址 | 0 | `upgrade_defs.lua:28` |
| Flash 大小 | 由固件对象 `FlashSizeKiB` 属性定义 | `upgrade_flash.lua:79` |
| 打开模式 | `O_SYNC_RDWR` (4098) | `upgrade_defs.lua:30` |

Flash 写入流程 (`upgrade_flash.lua:45-100`)：
1. 安装驱动前检查 `/dev/mtd0` 是否已存在（防止 BIOS 占用时误写）
2. 切换到 FirmwareRoute 路由于 `insmod_driver` 加载驱动
3. `mtd_api.erase(device_fd, 0, FlashSizeKiB)` 全片擦除
4. `mtd_api.write(device_fd, 0, data, write_length)` 写入
5. `mtd_api.read` 回读并与写入数据逐字节比对校验
6. `rmmod_driver` 卸载驱动 + 恢复 DefaultRoute

### 3.4 硬盘/控制器固件升级（通过 SML）

硬盘和 RAID 控制器固件升级通过 SML（Storage Management Layer）下发到硬件：

- **硬盘升级**：`sml.pd_upgrade_firmware(ref_controller_id, device_id, firmware_path)` -- `drive_upgrade.lua:328`
- **控制器升级**：`sml.upgrade_ctrl_process(ctrl_id, dir)` -- `controller_upgrade.lua:168`
- **硬盘生效**：`sml.pd_active_firmware(ref_controller_id, device_id)` -- `drive_upgrade.lua:578`

SML 调用链路：`sml/init.lua` → `skynet.call(.smld)` → C++ `l_sml_adapter` → 厂商库（LSI/PMC/Histore）→ 硬件

## 4. 异常路径

### 4.1 校验失败

**固件签名/完整性校验**（`firmware_mgmt` 层）：
- Redfish `FirmwareIntegrity` 提供 Certificate 和 CRL 校验（`update_service.lua:369-394`）
- 校验失败在 `firmware_mgmt` 内部拦截，不进入组件侧流程

**Model 匹配失败**（硬盘）：
- `get_upgrade_target_drives` 遍历所有在位硬盘，仅 `Model` 匹配 + `test_controller_vendor(HUAWEI)` 为真者进入升级列表
- 若 `#target_drives == 0` 则返回 `ERR` -- `drive_upgrade.lua:38-73`

**ComponentID 匹配失败**（控制器/网卡）：
- `controller_firmware_mgmt:find_upgradable_raid_firmware_obj(component_id, component_idex)` 需 ComponentID、ComponentIDEx 均匹配且 `OOBSupport == 1` -- `controller_firmware_object.lua:109-134`

**网卡读取校验失败**：
- `read_bin_file_data`：写入长度超过 `flash_size` 则报错 -- `upgrade_flash.lua:59`
- `write_file_to_flash`：写入后回读比对，不匹配则报错 -- `upgrade_flash.lua:85-87`

### 4.2 刷写阶段异常

**硬盘刷写失败**：
- 单块盘 `pd_upgrade_firmware` 失败 → 仅该盘标记失败（`log:running(RLOG_ERROR, ...)`），不阻断流程
- 但最终判定：`#upgraded_drives_success != #target_drives` → 返回 ERR -- `drive_upgrade.lua:385-386`
- 任何返回 ERR → `clear_drive_upgrade_resource(self)` 清理资源 + 解锁下电锁

**控制器刷写失败**：
- 单个控制器 `sml.upgrade_ctrl_process` 失败 → 仅标记该控制器失败
- 并行调度下：`success_count_ref.count < upgrade_times` → 返回 ERR -- `controller_upgrade.lua:246-249`

**网卡 Flash 异常**：
- SPI 驱动安装失败 → 直接返回 ERR -- `upgrade_flash.lua:122-128`
- `mtd_api.open` 失败 → pcall 内异常捕获
- erase/write/read 任一失败 → pcall 捕获后卸载驱动恢复路由 -- `upgrade_flash.lua:89-92`
- 任何失败后都执行 `close_remove_driver_and_reset_route` 尝试清理 -- `upgrade_flash.lua:94-100`

### 4.3 电源状态变化

**升级期间 OS 下电**：
- 硬盘升级：prepare 阶段加 `POWER_OFF_LOCK_REASON='DriveFirmwareUpgrading'` 下电锁（超时 600s），process 每块盘前检查 `check_os_power_state`，OS 掉电则返回 ERR
- 控制器升级：prepare 阶段检查 `power_state == 'ON'`，不满足则返回 ERR

**升级期间 OS 上电（网卡）**：
- 网卡 prepare 阶段：检测到 `power_state == 'ON'` 加上电锁（`LOCK_FOREVER=0xffff`，约 18 小时），锁成功后再次检查电源；若此时已是 ON 则解锁，本次不走 flash 写改为缓存
- 网卡 process 阶段：若 ON 状态则缓存 `nic.hpm` 返回 OK；若 OFF 则直接写 flash

**下电锁机制** (`fructrl_handle.lua:1-93`)：
- 通过 FRU 控制器 `SetPowerOffLock(locked, timeout, app_name, reason)` 实现
- 获取锁对象带重试：最多 5 次（`GET_OBJ_RETRY_COUNT=5`），每次间隔 `skynet.sleep(100)`
- 设置锁也带重试：最多 5 次（`MAX_RETRY_COUNT=5`）
- `set_power_off_lock_until_success`: 封装了获取对象 + 设置锁的完整重试流程

### 4.4 生效阶段异常

**硬盘生效失败** (`drive_upgrade.lua:539-628`)：
- 从 `local_db` 恢复待生效列表（支持 BMC 重启恢复）
- 单块盘 `pd_active_firmware` 失败不阻断，但记录 `active_success_count`
- 最终判定：`active_success_count != #records` → ERR
- 无论成功与否，清空 `UpgradedDrivesPendingActive` 表
- SMBIOS 状态变化（OS 下电）时：主动清理待生效对象并 `DeleteActiveAction` -- `drive_upgrade.lua:662-668`

**网卡生效失败** (`active_process.lua:149-178`)：
- 缓存文件丢失 → ERR
- 解包/解析 cfg 失败 → ERR
- `upgrade_flash` 失败 → ERR
- 无论成败，清理缓存文件与解压目录

### 4.5 掉电场景

1. **升级中掉电**（BMC 重启前）：
   - `firmware_mgmt` 超时未收到 reply → 标记失败
   - 组件侧心跳超时自然终止（协程不再运行）
2. **升级中掉电**（OS 下电但 BMC 存活）：
   - 硬盘升级：下电锁阻止 OS 下电（10min 窗口）
   - 网卡升级：process 阶段每块盘前检查 OS 电源状态
3. **生效前 BMC 重启**（硬盘）：
   - `UpgradedDrivesPendingActive` 表持久化在 `local_db` 中
   - BMC 重启后 active 阶段从 DB 恢复待生效列表 -- `drive_upgrade.lua:546-552`
4. **生效前 BMC 重启**（网卡）：
   - 缓存文件在 `/data/backup/nic/up_cfg/nic.hpm`，BMC 重启后生效阶段主动查找 -- `active_process.lua:37-53`

### 4.6 回滚机制

MDB `UpdateService` 接口定义了 `Rollback(system_id, id)` 方法 -- `UpdateService.lua:815-906`，信号为 `RollbackSignal(system_id, id)`。

固件升级失败后的回滚由 `firmware_mgmt` 统一管理，各组件在失败路径（prepare/process/finish/active）返回 ERR 后：
- 组件侧：调用 `clear_xxx_upgrade_resource` 恢复本地状态（解锁电源锁、清空 cfgs/upgrade_list、复位标志位）
- 版本仅在有新成功 record 时更新为 `before_upgrade_version`

## 5. 涉及文件清单

### 5.1 编辑侧升级组件

| 文件 | 行数 | 说明 |
|------|------|------|
| `storage/src/lualib/upgrade/drive_upgrade.lua` | 671 | 硬盘固件：prepare/process/finish/active 四阶段全生命周期 |
| `storage/src/lualib/upgrade/controller_upgrade.lua` | 332 | RAID 控制器固件：prepare/process/finish + 并行调度 |
| `storage/src/lualib/upgrade/parallel_scheduler.lua` | 79 | 协程信号量并发控制 |
| `storage/src/lualib/upgrade/fructrl_handle.lua` | 92 | 下电锁管理（带重试） |
| `storage/src/lualib/upgrade/parser_cfg.lua` | 78 | update.cfg 解析（ComponentID/ComponentIDEx/Model） |
| `storage/src/lualib/upgrade/upgrade_defs.lua` | 48 | 升级常量（错误码、secbox UID/GID、组件标识、状态值） |
| `storage/src/lualib/controller_firmware/controller_firmware_object.lua` | 165 | 控制器固件索引（匹配 ComponentID、OOB 支持判断） |
| `network_adapter/src/lualib/upgrade/network_adapter_upgrade.lua` | 299 | 网卡固件：信号入口 + 生命周期管理 |
| `network_adapter/src/lualib/upgrade/upgrade_process.lua` | 277 | 网卡：prepare/process/finish 逻辑实现 |
| `network_adapter/src/lualib/upgrade/upgrade_flash.lua` | 148 | 网卡：SPI Flash 驱动加载、擦除、写入、回读校验 |
| `network_adapter/src/lualib/upgrade/active_process.lua` | 180 | 网卡：生效阶段（缓存文件查找、解包、flash 写入） |
| `network_adapter/src/lualib/upgrade/upgrade_defs.lua` | 35 | 网卡升级常量（SPI 驱动路径、MTD 设备、协议标识） |

### 5.2 编辑侧应用入口

| 文件 | 行号 | 说明 |
|------|------|------|
| `storage/src/lualib/storage_app.lua` | 177-181 | 创建 `drive_upgrade`、`controller_upgrade`、`controller_firmware` 实例 |
| `storage/src/lualib/storage_app.lua` | 60-61 | require upgrade 模块 |

### 5.3 北向接口层

| 文件 | 行数 | 说明 |
|------|------|------|
| `rackmount/interface_config/redfish/plugins/orchestrator/update_service.lua` | 614 | Redfish UpdateService actions（SimpleUpdate/ParallelUpdate/Active/Stage/Rollback） |
| `rackmount/interface_config/web_backend/plugins/orchestrator/firmware_update.lua` | 203 | Web UI upgrade API 参数处理 |
| `hica/apps/syssdm/src/lualib/syssdm_app.lua` | 80 | 升级编排命令入口（UpgradePrepare/UpgradeProcess/UpgradeFinish/Reply） |
| `hica/apps/syssdm/src/lualib/cmd_service/router.lua` | 188 | D-Bus 信号路由（sender/replier 模式） |

### 5.4 MDB 接口定义（自动生成）

| 文件 | 关键方法 |
|------|---------|
| `storage/gen/storage/json_types/UpdateService.lua` | StartUpgrade, ParallelUpdate, PrepareReply, ProcessReply, FinishReply, UpdateUpgradeStatus, Rollback, GetUpdateProgress |
| `storage/gen/storage/json_types/FirmwareActive.lua` | StartActive, StartActiveWithPolicy, RegisterActiveAction, UpdateActiveStatus, ActiveProcessReply, DeleteActiveAction |

### 5.5 硬件适配层（升级相关）

| 文件 | 说明 |
|------|------|
| `storage/src/lualib/sml/init.lua` | Lua 侧 SML 入口：`sml.pd_upgrade_firmware`、`sml.upgrade_ctrl_process`、`sml.pd_active_firmware` |
| `storage/src/lualib/lualib-src/l_sml_adapter.h/cpp` | C++ 适配器：将 Lua SML 调用路由到厂商库 |

### 5.6 SML 厂商库

| 路径 | 说明 |
|------|------|
| `storage/src/lualib/lualib-src/sml/sml_lsi/` | LSI/Broadcom MegaRAID 厂商实现 |
| `storage/src/lualib/lualib-src/sml/sml_pmc/` | PMC Adaptec 厂商实现 |
| `storage/src/lualib/lualib-src/sml/sml_histore/` | 华为自研 Histore RAID 实现 |

### 5.7 其他固件类型（general_hardware 组件）

| 文件 | 说明 |
|------|------|
| `general_hardware/src/lualib/sr_upg_service/sr_upg_service.lua` | SR FPGA 升级服务 |
| `general_hardware/src/lualib/sr_upg_service/class/sr_upgrade.lua` | SR FPGA 升级实现 |
| `general_hardware/src/lualib/mcu/upgrade/upgrade_service/upgrade_service_vrd.lua` | VRD 升级 |
| `general_hardware/src/lualib/mcu/upgrade/upgrade_service/upgrade_service_mcu.lua` | MCU 升级 |
| `general_hardware/src/lualib/unit_manager/class/logic_fw/signal.lua` | 通用固件升级信号处理 |
| `general_hardware/src/lualib/independent_vrd/upgrade/pmbus_vrd_upgrade.lua` | PMBus VRD 升级 |
| `general_hardware/src/lualib/independent_vrd/upgrade/smc_vrd_upgrade.lua` | SMC VRD 升级 |

### 5.8 测试文件

| 文件 | 说明 |
|------|------|
| `storage/test/unit/test_upgrade/test_drive_upgrade.lua` | 硬盘升级单测 |
| `storage/test/unit/test_upgrade/test_controller_upgrade.lua` | 控制器升级单测 |
| `storage/test/unit/test_upgrade/test_controller_firmware_obj.lua` | 控制器固件对象单测 |
| `network_adapter/test/unit/test_upgrade/test_upgrade_process.lua` | 网卡升级流程单测 |
| `network_adapter/test/unit/test_upgrade/test_upgrade_flash.lua` | 网卡 flash 单测 |
| `network_adapter/test/unit/test_upgrade/test_upgrade_defs.lua` | 网卡升级常量单测 |
| `network_adapter/test/unit/test_upgrade/test_parser_cfg.lua` | 配置解析单测 |

### 5.9 设计文档

| 文件 | 说明 |
|------|------|
| `storage/docs/26.03/openUBMC 支持带外升级自研RAID卡管理的硬盘.md` | 硬盘升级详设 |
| `storage/docs/26.03/openUBMC 支持Raid卡固件升级详细设计说明书.md` | 控制器升级详设 |
| `storage/docs/26.06/openUBMC 支持Raid卡并行固件升级详细设计说明书.md` | 并行升级详设 |
| `storage/docs/26.03/openUBMC 支持redfish接口指定硬盘进行升级.md` | Redfish 指定硬盘升级详设 |
| `storage/docs/26.03/openUBMC 支持北向接口显示硬盘固件版本信息.md` | 固件版本展示详设 |
