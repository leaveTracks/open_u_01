# 服务器上电流程

## 1. 触发入口

openUBMC 的服务器上电流程支持三种触发方式，统一收敛到 `fructrl` 组件的 `PowerCtrl` 接口。

### 1.1 电源按钮（面板短按）

面板物理按钮经 CPLD 检测后上报到 `ButtonEvt.GetPowerBtnEvt` 扫描器（Scanner 模式，硬件周期性写入寄存器），BMC 侧 `button_evt.lua` 通过 MDB 属性变更回调监听事件。

- 短按: 触发正常上电（若当前已下电）或正常下电（若当前已上电）
- 长按: 触发强制下电
- 屏蔽机制: 软件电源锁联动（`PwrOnLocked`/`PowerOffLocked` 为 true 时自动屏蔽）、面板按钮屏蔽（`PanelPowerButtonEnabled` 对应 CPLD `PowerBtnLock` 寄存器）、防误触（`PowerButtonShieldEnabled` 对应 `PowerBtnShield` 寄存器）

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\button_evt.lua` — 面板按钮事件处理器
- `E:\openUBMC2\fructrl\src\lualib\fructrl\pwr_button.lua` — 电源按钮驱动，写 CPLD `ShortPushButton`/`LongPushButton` 寄存器

### 1.2 IPMI Chassis Control 命令

北向通过标准 IPMI Chassis Control 命令（`Cmd=0x00`）向上/下电，经由 `ipmi_mgmt` 组件分发到 `fructrl` 的 IPMI 适配层。

```text
IPMI 请求 (ChassisControl)
  -> ipmi_mgmt (UDP 623, C++ 骨架)
  -> chassis_service:ipmi_chassis_control() (Lua 适配)
  -> ipmi_functions:ipmi_cold_reset() (Lua)
  -> powerapi:system_reset(ctx, 'On', 'ChassisControlCommand')
```

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\pwr_powerctrl_ipmi.lua` — IPMI 命令注册入口
- `E:\openUBMC2\fructrl\src\lualib\ipmi_functions.lua` — 标准命令实现（ColdReset/WarmReset/ForceReboot/GracefulShutdown/DiagnosticInterrupt）
- `E:\openUBMC2\chassis\src\lualib\chassis_service.lua:163` — IPMI GetPowerCmd/GetChassisCapabilities

### 1.3 通电开机策略（AC 恢复自动上电）

BMC 硬复位（hard_reset，由 AC 恢复/整机复位触发）后，`pwr_restore` 根据 `PowerOnStrategy` 属性自动执行通电开机策略。

三种策略:
- `AlwaysOn`: 无论上次状态，AC 恢复后自动上电
- `AlwaysOff`: AC 恢复后保持下电
- `LastState`: 根据 `PwrStateBeforeACLost` 恢复到 AC 掉电前状态

四种延迟模式:
- `DefaultDelay`: 机架服务器 2s 内随机延时；刀片按槽位延时
- `HalfDelay`: 随机选取一半服务器延时
- `FixedDelay`: 所有服务器固定延时
- `RandomDelay`: 0 到指定上限之间随机延时

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\pwr_restore.lua` — 通电开机策略引擎
- `E:\openUBMC2\fructrl\src\lualib\fructrl\fructrl.lua` — 策略配置读写与 `PwrStateBeforeACLost` 维护

### 1.4 Redfish / Web / CLI 北向调用

Redfish 的 `ComputerSystem.Reset` (PowerOn)、Web 界面的开机按钮、CLI 的 `power on` 命令，最终都通过 MDB/D-Bus 调用 `FruCtrl.PowerCtrl` 方法的 `On` 操作类型，由 `payload_app:register_rpc_methods()` 中注册的 `ImplFruCtrlSystemsFruCtrlPowerCtrl` 回调路由。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\payload_app.lua:102` — RPC 注册入口
- `E:\openUBMC2\fructrl\src\lualib\fructrl_obj_mgnt.lua` — 对象管理器，路由到具体 Host

---

## 2. 分阶段步骤

### 阶段 0: 触发与权限校验

```text
外部调用 -> fructrl_obj_mgnt:PowerCtrl() [fructrl_obj_mgnt.lua]
  -> system_power_ctrl:power_ctrl() [system_fructrl/power_ctrl.lua]
    -> check_before_poweron()  // 上电锁校验 + 升级中白名单检查
      -> pwr_on_lock:is_power_locked_by_upgrade()  // CLI/WEB 特殊处理
```

前置校验点:
1. **操作类型合法性**: `PowerCtrlType` 必须在 `m_enums.PowerCtrlType` 枚举内
2. **FruID 范围**: 仅接受 `GlobalDomain`(4) 或 `OS`(0)
3. **上电锁检查**: 若 `PwrOnLocked=true`，检查是否有 CLI/WEB 白名单通行权
4. **升级中拒绝**: 若上电锁原因为固件升级中（含 "DPU" 标识则仅记录日志不真正上电），拒绝上电
5. **状态校验**: 已是 ON/ONING 状态则直接返回不重复上电

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\powerapi.lua:33` — `execute_poweron()` 上电锁与权限校验
- `E:\openUBMC2\fructrl\src\lualib\system_fructrl\power_ctrl.lua:46` — `check_before_poweron()`
- `E:\openUBMC2\fructrl\src\lualib\fructrl\pwr_lock.lua` — 电源锁引擎，锁记录持久化与超时

### 阶段 1: 状态机启动与上电前广播

校验通过后，`powerapi:system_reset()` 设置 `CurrentRestartType=InitiatedByPowerUp` (2 秒后自动恢复为 None)，然后调用 `ctrlstate:send_powerctrl_event(CtrlPowerOn)` 向电源控制状态机协程注入事件。

```text
powerapi:system_reset() [powerapi.lua:199]
  -> set_CurrentRestartType(InitiatedByPowerUp)  // 供传感器生成 SEL 日志
  -> ctrlstate:send_powerctrl_event(CtrlPowerOn)  // 驱动状态机
```

状态机从 `NoAction` 状态跳转到 `Oning` 状态:

```text
NoAction + CtrlPowerOn ->
  state_oning:
    before_poweron()     // 上电前准备
      clear_therm_trip() // 清除 CPU 高温下电标记
      clear_record_fault() // 清除电源告警锁存
      wait_pwronlocked_unlock() // 等待所有上电锁释放
      // 广播 BeforePowerOnSignal(timeout=3s)
      // 其他 App (如 BIOS) 在收到信号后进行 pre-power-on 处理
      // 3 秒内等待上电锁解锁（供其他 App 加锁响应）
    hs:send_hotswap_event(FruInsertionCriteriaMet)  // 驱热插拔状态机 M1->M2
    poweron()  // 执行物理上电（重试最多 3 次）
```

关键点: 广播 `BeforePowerOnSignal` 的超时时间为 3 秒，供其他 App（如 BIOS 清除告警、IAM 鉴权加锁）响应。BIOS 组件订阅此信号以清除告警。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\state_machine\ctrl_state.lua:58` — `state_no_action()` 上电事件处理
- `E:\openUBMC2\fructrl\src\lualib\state_machine\ctrl_state.lua:186` — `pwr_action_noaction_oning()` 上电执行动作
- `E:\openUBMC2\fructrl\src\lualib\fructrl\fructrl.lua:94` — `before_poweron()` 上电前准备
- `E:\openUBMC2\fructrl\src\lualib\fructrl\fructrl.lua:142` — `poweron()` 物理上电执行
- `E:\openUBMC2\mdb_interface\json\intf\mdb\bmc\kepler\Systems\FruCtrl.json:242` — `BeforePowerOnSignal` 信号定义
- `E:\openUBMC2\bios\src\lualib\interface\signal.lua:155` — BIOS 订阅 `BeforePowerOnSignal`

### 阶段 2: PSU 使能（硬件层 - 南向）

PSU（电源模块）的使能由 CPLD 硬件逻辑处理。BMC 侧 `power_mgmt` 组件在此之前已完成:

1. **PSU 在位检测**: `psu_slot.lua` 通过 I2C 读取 PSU `Presence` 寄存器
2. **PSU 健康状态轮询**: `metric_collect.lua` 周期性（1 秒）读取 PSU 电压/电流/功率/温度
3. **上电锁等待**: 若 PSU 升级进行中，电源锁阻止上电操作

`power_mgmt` 对上电流程的关键约束: 若 `PowerConfiguration.MinAvailablePSUCountForUpgrade` 要求的最小健康 PSU 数量不满足，升级流程会拒绝执行，但不直接阻止正常上电。

涉及文件:
- `E:\openUBMC2\power_mgmt\src\lualib\psu_service.lua` — PSU 工作模式/休眠/复位/告警锁存
- `E:\openUBMC2\power_mgmt\src\lualib\device\psu.lua` — OnePower ORM 对象（PSU 属性读取与命令下发）
- `E:\openUBMC2\power_mgmt\src\lualib\device\power_configuration.lua` — 升级最小健康 PSU 数配置

### 阶段 3: 物理上电（南向硬件操作）

`fructrl:poweron()` 执行实际的硬件操作:

```text
poweron() [fructrl.lua:142]
  -> set_PowerState(ONING)  // 记录上电中状态
  -> sys_reset_queue: push_button_short()  // 串行化执行，防止并发
    -> pwr_button:push_button_short(fruid)  [pwr_button.lua:44]
      -> objs[FruID].ShortPushButton = 0  // 写 CPLD 寄存器：拉低
      -> sleep(100ms)
      -> objs[FruID].ShortPushButton = 1  // 写 CPLD 寄存器：拉高（触发脉冲）
```

硬件操作细节:
- 短按通过 D-Bus MDB 属性写入 CPLD `ShortPushButton` 寄存器，由 hwproxy Accessor 代理实际 I2C/GPIO 操作
- 先写 0 再写 1 形成一个正向脉冲（间隔 100ms），CPLD 检测到上升沿后执行上电时序
- 若上电超时（默认 `PowerOnTimeoutSeconds=10s`），自动转为长按操作 (`push_button_long()`)，再等待 5 秒

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\fructrl\pwr_button.lua:44` — `push_button_short()` 写寄存器
- `E:\openUBMC2\fructrl\src\lualib\fructrl\pwr_button.lua:60` — `push_button_long()` 强制长按
- `E:\openUBMC2\fructrl\src\lualib\fructrl\fructrl.lua:173` — 上电超时处理（超时转长按 + 故障标记）

### 阶段 4: PG 信号等待与电源状态更新

CPLD 控制上电时序完成后，`PowerGDState` 信号变为 1。`pg_signal.lua` 监听此属性变化:

```text
pg_signal:dealwith_power_gd_status(1) [pg_signal.lua:67]
  -> set_LastResetTime(os.time())  // 记录上电时间戳
  -> set_PwrStateBeforeACLost(true)  // 标记 AC 掉电前为上电状态
  -> set_PowerState(ON)  // 更新 MDB PowerState 属性为 ON
  -> finish_poweron()  // 通知 fructrl 上电完成
    -> set_poweron_fault_flag(false)  // 清除故障标记
    -> update_ctrl_fault()
    -> power_on_finished = true  // 解除上电等待阻塞
```

同时，整机层面的 `ChassisFruCtrl.PowerGDState` 也同步更新 `ChassisFruCtrl.PowerState`。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\fructrl\pg_signal.lua:67` — PG 信号监听与 `PowerState` 更新
- `E:\openUBMC2\fructrl\src\lualib\fructrl\fructrl.lua:135` — `finish_poweron()` 上电完成回调
- `E:\openUBMC2\fructrl\src\lualib\chassis_fructrl\power_ctrl.lua:81` — 整机 `PowerGDState` 监听

### 阶段 5: CPU 上电与 Memory 初始化（CPLD 硬件时序）

CPU 上电和 Memory 初始化由 CPLD 按照 Intel/AMD 平台标准时序自动完成，BMC 不直接参与此阶段。BMC 的职责仅限于:
- 上电前清除 CPU ThermalTrip 标记（防止高温保护阻止上电）
- 上电前清除电源告警锁存
- 读取 `PwrStateBeforeACLost` 确定是否因 AC 掉电导致的上电

### 阶段 6: BIOS POST

上电完成后，控制状态机收到 `CtrlFinished` 事件:

```text
state_oning + CtrlFinished ->
  state_no_action:
    pwr_action_oning_noaction() [ctrl_state.lua:217]
      -> hs:send_hotswap_event(FruActivatedCompleted)  // 驱动热插拔 M3->M4
```

热插拔状态机进入 M4（激活完成），此时 `HotswapState=M4`。

BIOS 组件在此期间通过以下机制跟踪 POST 进度:
- 监听 `FruCtrl.PowerState` 属性变化，状态转为 ON 时发起异步信息拉取
- 接收来自主机侧 BIOS 的 IPMI 命令: `SystemFirmwareProgress`（POST 进度）、`BaseOSBoot`（OS 启动事件）
- SMBIOS 数据采集: BIOS 通过 IMU 通信通道上报 SMBIOS 表数据

BIOS 在收到下电/重启信号时的初始化:
```text
bios/signal.lua:activate_bios_fw_callback() [signal.lua:568]
  -> PowerState == 'OFF':
    -> init_status()  // 清零 SystemStartupState, BiosBootStage, SmBiosStatus
    -> recover_device_status()  // 恢复外设状态
    -> pfr:try_unlock_forever()  // 解除 PFR 永久锁
  -> SysResetDetected == 1:
    -> lock_bmc()  // 升级期间防 BMC 误复位
    -> check_secure_boot_task()  // 安全启动验证
```

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\state_machine\ctrl_state.lua:217` — 上电完成后状态机收尾
- `E:\openUBMC2\fructrl\src\lualib\state_machine\hotswap_state.lua:136` — M3->M4 热插拔状态迁移
- `E:\openUBMC2\bios\src\lualib\interface\signal.lua` — BIOS 监听电源状态变化
- `E:\openUBMC2\bios\src\lualib\service\bios_service.lua` — BIOS POST 状态与版本上报
- `E:\openUBMC2\bios\src\lualib\pojo\boot\boot_progress.lua` — BIOS 启动选项进程标记

### 阶段 7: OS 启动

BIOS 完成 POST 后加载 OS Bootloader，通过 `BaseOSBoot` IPMI 事件通知 BMC。BMC 侧 `bios_service` 处理该事件，更新系统启动状态。最终整机进入正常运行状态。

---

## 3. 关键状态机

### 3.1 电源控制状态机（ctrl_state, 7 态协程）

```
       CtrlPowerOn
NoAction ──────────> Oning ──CtrlFinished──> NoAction (上电完成)
    │                   │
    │ CtrlPowerOff       │ CtrlPowerOff
    v                   v
Offing ───────────> OningWaitingOff
    │                   │
    │ CtrlPowerOn        │ CtrlFinished
    v                   v
OffingWaitingOn ──> WaitingOff ──CtrlFinished──> Offing ──CtrlFinished──> NoAction
```

状态枚举:
| 状态 | 值 | 说明 |
|------|-----|------|
| `PowerState_NoAction` | 0 | 空闲，无正在进行中的操作 |
| `PowerState_Oning` | 1 | 正在执行上电硬件操作 |
| `PowerState_Offing` | 2 | 正在执行下电硬件操作 |
| `PowerState_WaitingOn` | 3 | 等待再次上电（下电完成后衔接上电） |
| `PowerState_WaitingOff` | 4 | 等待再次下电（上电完成后衔接下电） |
| `PowerState_OningWaitingOff` | 5 | 上电中收到下电请求，先完成上电再下电 |
| `PowerState_OffingWaitingOn` | 6 | 下电中收到上电请求，先完成下电再上电 |

关键特性:
- 基于 Lua 协程实现，`coroutine.yield()` 阻塞等待事件，`coroutine.resume()` 注入事件
- 上电动作内部重试 3 次（`ctrl_state.lua:192`），沿用历史硬件容错策略
- 200ms 延时机制（`ctrl_state.lua:234`）用于等待状态稳定后自动推进

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\state_machine\ctrl_state.lua` — 全部 7 态状态机实现

### 3.2 热插拔状态机（hotswap_state, M0-M7 八态）

符合 IPMI FRU Hot Swap 模型:

```
M0(初始) ──FruPinMated──> M1(已插入)
                              │
              FruInsertionCriteriaMet (上电条件满足)
                              │
                              v
                           M2(待激活) ──FruDeactivated/ExtractionCriteriaMet──> M1
                              │
                    FruActivated (物理上电执行)
                              │
                              v
                           M3(已激活) ──FruDeactivated/PowerFailure──> M6(去激活中)
                              │
              FruActivatedCompleted (PG 信号确认)
                              │
                              v
                           M4(激活完成) ──Deactivated/PowerFailure──> M6(去激活中) ──> M1
                              │
                 FruExtractionCriteriaMet
                              │
                              v
                           M5(等待拔出)
```

在正常上电流程中的关键迁移:
- `M0 -> M1`: 对象分发完成时自动触发（`hs_state:init()` 发送 `FruPinMated`）
- `M1 -> M2`: 上电前准备完成、发送 `before_poweron()` 广播后，由 `ctrl_state` 发送 `FruInsertionCriteriaMet`
- `M2 -> M3 -> M4`: 物理上电执行过程中自动串联（`hs_action_m1_m2` 内自动发送 `FruActivated`）

每个状态迁移均写入 `FruCtrl.HotswapState` 属性并通过串口 `/dev/ttyS0` 打印。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\state_machine\hotswap_state.lua` — M0-M7 全状态实现

### 3.3 Chassis 整机电源状态聚合

`ChassisFruCtrl.PowerGDState` 属性反映整机 PG 信号状态，驱动 `ChassisFruCtrl.PowerState` 属性的更新。Chassis 层面的 `PowerState` 为 `ON/OFF` 二值，与 Host 层面 `PowerState`（含 `ONING/OFFING` 中间态）不同。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\chassis_fructrl\power_ctrl.lua:81` — 整机 PG 信号监听

---

## 4. 异常路径

### 4.1 Thermal Trip（CPU 高温下电）

CPU 温度超过硬件阈值时，CPLD 自动触发 ThermalTrip 信号并执行硬件级下电保护:

```
therm_trip:therm_trip_check() [therm_trip.lua:46]
  -> GetThermTrip 或 GetThermTrip2 (CPU1/CPU2) 信号变 1
  -> therm_flag 防重入
  -> execute_therm_trip_callbacks()
    -> 延时 TimeDelaySeconds 秒 (默认 300s)
    -> 若 Actions == PowerOn -> 调用 PowerCtrl.PowerCtrl(On) 自动恢复
    -> 若 Actions == NoAction -> 不做操作
  -> clear_therm_trip()  // 清除 CPLD 标记
```

两个 CPU 共享一个 `therm_flag` 全局标记，任一 CPU 触发均会导致下电。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\fructrl\therm_trip.lua` — ThermalTrip 检测与策略执行
- `E:\openUBMC2\fructrl\src\lualib\fructrl\fructrl.lua:354` — `create_therm_trip_obj()` 注册回调

### 4.2 PG Signal Timeout（上电超时）

正常流程中，CPLD 在收到 `ShortPushButton` 脉冲后应在 `PowerOnTimeoutSeconds`（默认 10s）内将 `PowerGDState` 拉高。若超时未响应:

```text
poweron() [fructrl.lua:173-201]
  while true:
    sleep(100ms)
    if power_on_finished: return true  // PG 信号正常到达
    tim -= 1
    if tim <= 0:
      -> push_button_long()  // 改为长按强制上电
      -> set_poweron_fault_flag(true)  // 标记上电故障
      -> update_ctrl_fault()
      -> sleep(500ms)
      if PowerState == ON: return true  // 长按成功
      else:
        -> log:error("Power on is over time! Power on fail!")
        -> log:maintenance(MLOG_ERROR, 'Fru0 power on failed.')
        -> return false  // 上电失败，需硬件修复
```

上电失败后，BMC 不会自动重试（3 次重试仅在硬件操作层面，针对偶然故障）；主板上电路故障需要 CPLD 超时标记清除或 AC 下电恢复。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\fructrl\fructrl.lua:173` — 上电超时循环与长按容错

### 4.3 Power Off Fault（下电失败故障标记）

`pg_signal:check_poweroff_fault()` [pg_signal.lua:56] 在下电过程中检查 ACPI 状态是否仍为上电，若仍为上电则标记 `poweroff_fault=true`，后续通过 `update_ctrl_fault()` 写入 `PowerCtrlFault=1`。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\fructrl\pg_signal.lua:56` — `check_poweroff_fault()`

### 4.4 上电过程中收到强制下电

`before_poweron()` 中通过检查 `self.last_act == 'P_OFF'` 判断是否在上电过程中收到了强制下电命令。若收到，则终止当前上电流程。`poweron()` 的 `sys_reset_queue` 串行化队列也保证不会与下电操作并发冲突。

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\fructrl\fructrl.lua:119` — 上电中断检查

### 4.5 BIOS Hang（POST 卡死）

BIOS POST 阶段若发生 Hang，BMC 通过以下机制感知:
- `BiosBootStage` 属性超时未更新（具体超时阈值由 `bios_service` 管理）
- 安全启动流程中 `check_secure_boot_verify()` 检测 SMBIOS 数据未按时写入（60 秒超时等待）
- 告警生成: `alarm_manager:recover()` 清除旧告警，新的告警在检测到异常时生成

BIOS Hang 的恢复: 通常需要外部干预（IPMI Chassis Control Cold Reset 或面板强制下电再上电）。

涉及文件:
- `E:\openUBMC2\bios\src\lualib\interface\signal.lua:552` — `check_secure_boot_task()` 安全启动验证
- `E:\openUBMC2\bios\src\lualib\service\bios_service.lua` — `SystemStartupState`/`BiosBootStage` 管理

### 4.6 PSU 故障/AC 掉电期间上电

- **PSU 故障**: `power_mgmt` 通过 `add_event.lua` 生成 `ServerPowerFailure` 事件，不影响已经进行中的上电流程
- **AC 掉电**: `log_service.lua` 通过 GPIO + 轮询双路径检测，记录 `AclostRecordTable`。上电流程中若 `PowerState` 变为 `OFF` 且非 BMC 主动操作，则标记 `PwrStateBeforeACLost=false`
- **AC 闪断（二级 AC 掉电）**: `board_power_drop` 标记在 `fructrl:set_ACLost(1)` 时设置，使 `PwrStateBeforeACLost` 保持为 true（避免 LastState 策略误判）

涉及文件:
- `E:\openUBMC2\power_mgmt\src\lualib\add_event.lua` — 电源故障事件生成
- `E:\openUBMC2\power_mgmt\src\lualib\log_service.lua` — AC 掉电检测与日志
- `E:\openUBMC2\fructrl\src\lualib\fructrl\pg_signal.lua:68` — PG 信号掉电判断（区分 BMC 主动 vs 外部掉电）

### 4.7 电源锁阻止上电

上电锁（`PwrOnLocked`）机制是异常的主动防御措施:
- 超时自动释放（正常范围 10-3600s）
- `0xFFFF` 特殊值代表永久锁（仅能显式解锁，如 IAM 鉴权未通过）
- 所有锁释放后自动清除 `PwrOnLocked` 标记
- BMC 复位后通过 `restart_task()` 恢复超时协程

涉及文件:
- `E:\openUBMC2\fructrl\src\lualib\fructrl\pwr_lock.lua` — 电源锁完整引擎

---

## 5. 涉及文件位置

### 核心组件

| 文件 | 行号范围 | 职责 |
|------|----------|------|
| `fructrl/src/lualib/payload_app.lua` | :102-133 | RPC 注册入口，将外部调用路由到 `fructrl_obj_mgnt` |
| `fructrl/src/lualib/fructrl_obj_mgnt.lua` | :36-80 | 对象管理器，按 `class_name` 路由分发，代理 Chassis/System/Host 三级操作 |
| `fructrl/src/lualib/system_fructrl/power_ctrl.lua` | :54-160 | System 级上下电入口，锁校验 + 路由到 `fructrl_proxy` |
| `fructrl/src/lualib/chassis_fructrl/power_ctrl.lua` | :106-237 | Chassis 整机级上下电，含全 Host 锁校验与策略广播 |
| `fructrl/src/lualib/powerapi.lua` | :33-56, :199-255 | 单 Host 上下电 API 分发器与锁/权限校验 |
| `fructrl/src/lualib/state_machine/ctrl_state.lua` | 全文 (305 行) | 电源控制 7 态状态机，协程实现 |
| `fructrl/src/lualib/state_machine/hotswap_state.lua` | 全文 (361 行) | 热插拔 M0-M7 八态状态机，协程实现 |
| `fructrl/src/lualib/fructrl/fructrl.lua` | :94-133, :142-201 | `before_poweron()` 上电前准备 + `poweron()` 物理上电执行 |
| `fructrl/src/lualib/fructrl/pwr_button.lua` | :44-58, :60-73 | 面板按钮短按/长按驱动，写 CPLD 寄存器 |
| `fructrl/src/lualib/fructrl/pg_signal.lua` | :67-101 | PG 信号监听，驱动 `PowerState` 更新 |
| `fructrl/src/lualib/fructrl/therm_trip.lua` | :46-81 | ThermalTrip 检测与延时恢复 |
| `fructrl/src/lualib/fructrl/pwr_lock.lua` | 全文 | 电源锁引擎，超时/持久化/恢复 |
| `fructrl/src/lualib/pwr_restore.lua` | 全文 (461 行) | 通电开机策略引擎（延迟/策略/例外） |
| `fructrl/src/lualib/ipmi_functions.lua` | :18-80 | IPMI 标准命令实现（ColdReset/WarmReset/ForceReboot 等） |
| `fructrl/src/lualib/pwr_powerctrl_ipmi.lua` | 全文 | IPMI 命令注册入口 |
| `fructrl/src/lualib/button_evt.lua` | 全文 | 面板按钮事件处理、屏蔽/防误触 |

### 关联组件

| 文件 | 行号范围 | 职责 |
|------|----------|------|
| `power_mgmt/src/lualib/device/psu.lua` | 全文 | OnePower ORM 对象，PSU 属性读取与命令下发 |
| `power_mgmt/src/lualib/device/psu_slot.lua` | 全文 | PSU 槽位 I2C 地址与在位检测 |
| `power_mgmt/src/lualib/psu_service.lua` | 全文 | PSU 操作服务（工作模式/休眠/复位） |
| `power_mgmt/src/lualib/log_service.lua` | 全文 | AC 掉电检测（GPIO + 轮询双路径） |
| `bios/src/lualib/interface/signal.lua` | :155-158, :568-622 | BIOS 监听 `BeforePowerOnSignal` 和 `PowerState` 变化 |
| `bios/src/lualib/service/bios_service.lua` | 全文 | BIOS 版本管理、POST 进度、IMU 通信 |
| `bios/src/lualib/pojo/boot/boot_progress.lua` | :17-47 | BIOS 启动配置进程标记 |
| `bios/src/lualib/service/pfr_service.lua` | 全文 | PFR 安全验证，下电后触发 Gold 包签名校验 |
| `bios/src/lualib/infrastructure/power_lock.lua` | 全文 | BIOS 侧电源锁（升级期间防意外上下电） |
| `chassis/src/lualib/chassis_service.lua` | :163 | IPMI GetPowerCmd 命令处理 |
| `chassis/src/lualib/chassis_app.lua` | :103-128, :171-243 | Chassis IPMI 注册与初始化 |
| `ipmi_mgmt/src/ipmi_mgmt.cpp` | 全文 | IPMI 协议栈 C++ 骨架，生命周期管理 |

### MDB 接口定义

| 文件 | 说明 |
|------|------|
| `mdb_interface/json/intf/mdb/bmc/kepler/Systems/FruCtrl.json` | FruCtrl 属性/方法/信号全量定义 |
| `mdb_interface/json/intf/mdb/bmc/kepler/Chassis/FruCtrl.json` | 整机 ChassisFruCtrl 接口定义 |
| `mdb_interface/json/intf/mdb/bmc/power_mgmt/OnePower.json` | PSU 接口定义 |
| `mdb_interface/json/intf/mdb/bmc/bios/Bios.json` | BIOS 接口定义 |

---

## 6. 上电流程总览

```text
触发入口 (power button / IPMI / Redfish / 通电开机策略)
    │
    ▼
[0] 权限校验: 上电锁检查 / PwrOnLocked / 升级中白名单
    │
    ▼
[1] 状态机启动: NoAction -> Oning
    ├── clear_therm_trip() + clear_record_fault()
    ├── wait_pwronlocked_unlock()
    ├── Broadcast: BeforePowerOnSignal(timeout=3s)  // BIOS 等组件清除告警
    └── 等待上电锁解锁 + 3s 超时窗口
    │
    ▼
[2] PSU 硬件就绪 (CPLD 管理)
    │
    ▼
[3] 物理上电执行:
    ├── set_PowerState(ONING)
    ├── power_button:push_button_short()  // 写 CPLD ShortPushButton 寄存器
    ├── 等待 PG 信号 (默认 10s 超时)
    │     ├── PG 到达 -> finish_poweron()
    │     └── 超时 -> push_button_long() / set_poweron_fault_flag()
    │
    ▼
[4] PG 信号处理:
    ├── set_LastResetTime()
    ├── set_PwrStateBeforeACLost(true)
    ├── set_PowerState(ON)
    └── update_ctrl_fault()
    │
    ▼
[5] CPU 上电 + Memory Init (CPLD 硬件时序)
    │
    ▼
[6] BIOS POST:
    ├── 系统上电 -> BIOS 代码运行
    ├── IPMI: SystemFirmwareProgress (POST 进度上报)
    ├── SMBIOS 数据采集 (IMU 通道)
    └── SecureBoot / PFR 验证 (60s 超时检查)
    │
    ▼
[7] OS Boot:
    ├── BIOS 加载 Bootloader
    ├── IPMI: BaseOSBoot (OS 启动事件通知)
    └── 整机进入运行态 (HotswapState=M4)
```
