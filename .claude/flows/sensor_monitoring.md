# openUBMC 传感器监控与告警全链路流程

> 追踪从硬件采集到告警分发的完整数据管道，覆盖 sensor、sensor_mgmt、devmon、event_mgmt、thermal_mgmt 五个组件。

## 1. 触发入口

### 1.1 周期轮询（定时采集）

- **devmon 驱动层**：`component_drivers` 的 `.so` 插件通过 `Scanner`/`Accessor` 对象执行 I2C/GPIO/PWM 周期扫描，将原始读值写入 MDB 对象属性 `ThresholdSensor.Reading`(U8)、`ReadingStatus`(U8)、`OriginalReading`(I8) 及 `DiscreteSensor.EventDir`(U8)。入口参见 `devmon/include/devmon/driver_abi.h:43-53`（`device_driver_t` 结构体）、`devmon/src/device/driver.cpp:46-57`（`dlopen`/`dlsym` 加载）。
- **thermal_mgmt 数据采集**：`threshold_sensor_data_keeping.lua` 通过 D-Bus 属性监听获取温度读数，以 1s 周期送入 PID C 库 (`cooling_mgmt.lua` → `cooling_pid_intf.lua:cooling_send_temp_to_pid()`)。
- **sensor 组件入口**：`sensor_instance` 在 `init_mdb_listen()` 中注册 `property_changed` 信号监听，任何外部写入 `Reading`/`ReadingStatus`/`OriginalReading` 均触发事件处理链路（`sensor_instance.lua:995-1037`）。

### 1.2 事件驱动（硬件中断 / D-Bus 信号）

- **devmon 热插拔**：`topology_discovery` 监听 `InterfacesAdded`/`InterfacesRemoved` 信号（`topology_discovery.cpp:55-63`），设备插入触发 `add_device`。
- **Entity 状态联动**：`entity_instance:listen()` 监听 `PowerState`/`Presence` 变化，联动更新关联传感器的扫描使能（`entity_instance.lua:77-92`）。
- **SmBios 门控**：`software_event_mgmt:register_smbios_signal()` 三路信号监听，连续 3 次 `SmBiosStatus==3`（总计 18s）后触发 CSR 故障告警判断。

---

## 2. 分阶段数据流

### 阶段 1：硬件读取

```
[硬件芯片] ──I2C/GPIO/PWM──> cbus::read / cchip::read (devmon/src/haslib/)
    └── component_drivers (.so via dlopen)
         └── MDB 属性写入: Reading(Raw U8), ReadingStatus(U8), EventDir(U8)
```

### 阶段 2：数据归一化

`sensor_instance` 监听到属性变化后进入 `threshold_listen()`（`sensor_instance.lua:995-1037`），分三种路径：

```
[ReadingStatus 变更] → update_sensor_reading_status()
    ├─ SCAN_PRE_FAILURE: 标记 disable_access_error (sensor_instance.lua:653-657)
    ├─ SCAN_FAILURE: 产生 Management Health SEL (SensorType=0x28, ReadingType=0x6F)
    └─ SCAN_NORMAL: fork_once 补偿读值 + 重新检测事件 (sensor_instance.lua:670-674)

[OriginalReading 变更] → linear_sensor_update()
    └─ 非线性传感器 (Linearization >= 0x70):
       根据 OriginalReading 动态计算 M/B 系数 (sensor_instance.lua:693-730)

[Reading 变更] → update_sensor_reading()
    ├─ 更新共享内存: shm_data_mgmt.update_sensor_prop()
    ├─ 归一化: convert_raw_to_normal() 支持 11 种 IPMI 方程
    │   (Linear/ln/log10/log2/e/exp10/exp2/1-x/sqr/cube)  (sensor_common.lua:127-154)
    └─ 触发事件比较: update_sensor_event()
```

### 阶段 3：门限比较

`update_sensor_event()` 是核心入口（`sensor_instance.lua:600-618`），受 `exec_queue`（skynet.queue 串行化）保护：

```
遍历 event_handlers (按 AssertMask/DeassertMask 按需注册，sensor_instance.lua:846-859)

[assert 处理] (sensor_instance.lua:750-793)
    compare(Unit, Threshold, Reading) 为真 AND assert_state 对应位=0
    ├─ assert_noncritical_lgl: reading <= LNC
    ├─ assert_critical_lgl:    reading <= LCR
    ├─ assert_nonrecoverable_lgl: reading <= LNR
    ├─ assert_noncritical_ugh: reading >= UNC
    ├─ assert_critical_ugh:    reading >= UCR
    └─ assert_nonrecoverable_ugh: reading >= UNR
    → process_threshold_event(dir=ASSERT, offset)

[deassert 处理] (sensor_instance.lua:795-844)
    deassert 门限 = 原始门限 ± 迟滞量 ± 1 (滞回区间防抖)
    Upper: threshold = UpperThreshold - PositiveHysteresis - 1
    Lower: threshold = LowerThreshold + NegativeHysteresis + 1
    → process_threshold_event(dir=DEASSERT, offset)
```

**迟滞量效果**：读数升高 assert at UCR=85；读数降低 deassert at UCR-PH-1=82，形成 82→85 滞回区间，防止门限附近抖动引发事件震荡。

### 阶段 4：事件生成

`process_event()` 触发三级级联（`sensor_instance.lua:541-565`）：

```
process_event(sel)
    ├─ update_sel_list(sel) → sel_event 内存 SEL 消息集增删 (sel_event.lua:61-99)
    │    ├─ ASSERT: add_sel_msg(), 离散事件先查 SEL 去重 (sensor_instance.lua:265-270)
    │    └─ DEASSERT: remove_sel_msg(), 连续事件模糊匹配 EventData2=0xFF, EventData3=0xFF
    │
    ├─ update_assert_state(sel) → AssertStatus 位域更新 + SHM 同步 (sensor_instance.lua:293-319)
    │
    ├─ update_sensor_health(dir, level)
    │    按 Minor/Major/Critical 三级计数器管理，优先级 Critical>Major>Minor>Normal
    │    (sensor_instance.lua:344-383)
    │
    ├─ update_entity_health() → entity_sigs.update
    │    → entity_instance:update_health() 四级计数器聚合 (entity_instance.lua:36-75)
    │
    ├─ update_global_health() → global_sigs.update
    │    → global_management:update_global() 全局四级计数器聚合 (global_management.lua:100-119)
    │
    └─ sel_sigs.post:emit(msg, generator_id_h, generator_id_l)
         └─ 进入 sel_management:post_sel_msg() 持久化+分发 (见阶段5)
```

### 阶段 5：告警分发

`sel_management:post_sel_msg()` 执行四路分发（`sel_management.lua:452-476`）：

```
[1] 平台事件发送
    query_sel_filter(SensorType, EventType, EventData1) 匹配过滤 → send_platform_msg()
    构造 IPMI Platform Event Message, ipmi.request (SMM 通道) (sel_management.lua:431-450)

[2] SEL 持久化到 SQLite
    add_sys_sel() → save_sel() (sel_management.lua:595-644)
    ├─ save_sel_queue 串行化
    ├─ CurRecordId >= 2000 → 策略切换: CLEAR_AFTER_FULL(清空) / ROLLING(环形覆盖)
    ├─ save_sel_record(): 先删后插保证 RecordId 唯一
    ├─ save_sel_info(): SHM 同步 + AlmostFull(90%)/Full(99%)检测
    └─ dump_sel(): 满模式实时转储到备份表

[3] PEF 平台事件过滤 (sensor_mgmt 侧)
    pef_management:get_filter_data() 按 SensorType/EventTrigger/OffsetMask 匹配
    匹配成功 → Action: PowerOff/Reset/PowerCycle/Alert (pef_management.lua:227-236)

[4] 软件告警 (event_mgmt 侧)
    ├─ event_mgmt:check_oam_err_pkt_cnt_alarm() → JSON 指纹去重 → MDB AddEvent_PACKED
    │   + SQLite t_network_adapter_reset 持久化
    └─ software_event_mgmt:generate_tc_conn_csr_failure_event()
        → event 仓四维匹配 → 按 state 决策 assert/deassert
```

---

## 3. 关键状态机

### 3.1 传感器扫描状态机

传感器状态由 8 位 `reading_state` 位域编码（`sensor_instance.lua:861-874`）：

| bit | 字段 | 含义 |
|-----|------|------|
| 0 | disable_scanning | 全局扫描禁用 |
| 1 | disable_all | 完全禁用 |
| 2 | disable_scanning_local | Entity 级局部扫描禁用 |
| 3 | disable_override | IPMI SetSensorEventEnable 覆盖 |
| 4 | disable_access_error | 访问异常 (SCAN_FAILURE) |
| 5 | initial_update_progress | 读值更新完成 (UPDATE_END / IN_PROGRESS) |
| 6-7 | auto_rearm / ignore_if_disable | 自动重装备 / 禁用忽略 |

`get_scan_enabled()` 判定逻辑（`sensor_common.lua:75-98`）：
`disable_all==0 AND disable_scanning_local==0 AND disable_scanning==0 AND (dumped时 access_error==0 AND progress==COMPLETE)`

**状态跃迁**：Entity PowerState/Presence=0 → `disable_scanning_local=1`；Scanner SCAN_FAILURE → `disable_access_error=1`；SCAN_NORMAL 恢复时 fork_once 补偿读值。

### 3.2 门限事件状态机

```
NORMAL (无告警, assert_state=0)
    │ 读数越过门限 (compare==true)
    ▼
ASSERTED (告警中, assert_state=1, 产生SEL+健康级联)
    │ 读数回到安全区 (compare with hysteresis==true)
    ▼
DEASSERTED (恢复, deassert_state=1, 恢复SEL+健康减1)
    │ auto_rearm=1 时 assert_state 自动清零
    ▼
(可再次进入 ASSERTED)
```

`process_threshold_event` 中新 assert 前先以 DEASSERT 方向恢复旧事件，保证同一门限不重复（`sensor_instance.lua:575-598`）。

### 3.3 离散事件状态机

`discrete_event_update()`（`sensor_instance.lua:179-227`）支持两种监听模式：
- **独立侦听 (SINGLE_MODE)**：监听 EventDir 属性，方向直接取自属性值
- **组合侦听 (COMBO_MODE)**：监听 Property 属性(U32)，方向取自 bit[31:24]，数据取自 bit[23:0]
- **Conversion 翻转**：低 4bit=1 时方向反转，支持负逻辑硬件
- **InvalidReading 过滤**：`InvalidReadingIgnore=1 AND value==InvalidReading` 时跳过
- **数字离散互斥 (DiscreteType=1)**：同一传感器仅允许一个事件 assert，新事件自动恢复旧事件（`remove_mutex_event`, `sensor_instance.lua:279-291`）

### 3.4 SEL 存储策略状态机

```
sel_unfull_management (mode_type=0, 未满/清空模式)
    │ CurRecordId >= max_count(2000)
    ├── CLEAR_AFTER_FULL: 清空所有SEL + 生成Cleared事件 + 重置CurRecordId
    └── ROLLING: 切换到 sel_full_management (mode_type=1)
                 查询时处理 RecordId 回绕(两段拼接)
                 实时转储到备份表 (dump_sel)
```

策略表定义在 `sel_management.lua:81-181`，策略切换触发在 `save_sel()` 第 610-627 行。

### 3.5 三层防抖机制

| 层级 | 机制 | 实现位置 |
|------|------|---------|
| 门限传感器 | 迟滞防抖 (hysteresis): deassert=threshold ± hysteresis + 1 | `sensor_instance.lua:797-843` |
| OAM 光模块 | 持续型防抖 (DEBOUNCED_CONT), 可配次数 (3~15) | `om_event_handler.lua` |
| CSR 故障告警 | SmBios 门控: 连续3次 Status==3, 间隔6s, 总计18s | `software_event_mgmt.lua` |

---

## 4. 异常路径

### 4.1 传感器读取失败

- **SCAN_PRE_FAILURE**：标记 `disable_access_error=1`，传感器仍可读但标记异常
- **SCAN_FAILURE**：除标记外产生 Management Health SEL（SensorType=0x28），向 BMC 管理健康传感器写入故障状态（`sensor_instance.lua:620-647`）
- **恢复为 SCAN_NORMAL**：清除 `disable_access_error`，fork_once 补偿读值，若上次为 SCAN_FAILURE 则产生恢复 SEL
- **下游影响**：`get_scan_enabled(_, true)` 返回 false → thermal_mgmt 触发异常补偿策略（提升正常风扇转速）→ web/redfish 显示 'na'

### 4.2 读值超时

Scanner 长时间未更新 → `initial_update_progress` 保持 `UPDATE_IN_PROGRESS` → `get_scan_enabled(_, true)` 返回 false。等待首次有效读数后标记 `UPDATE_END`。

### 4.3 门限迟滞异常

- **迟滞量为 0**：deassert 门限与 assert 门限重合 → 事件震荡 → SEL 被重复事件淹没
- **迟滞量过大**：恢复门槛过高 → 告警难以恢复
- **门限校验一致性**：`set_sensor_threshold` 六个门限自上而下校验，中间门限被跳过时校验逻辑复杂（`sensor_instance.lua:1332-1550`）

### 4.4 SEL 持久化异常

- **SensorSelInfo 未注册**：事件暂存 `cached_sel_data`，待 `handle_cached_sel()` 批量回放（`sel_management.lua:597-601, 647-653`）
- **reset_flag=true**（平滑重启中）：拒绝保存，防止破坏数据
- **SHM 与 DB 无事务保证**：SEL 写入 sensor.db 和 shm 同步为两个独立操作，中途崩溃可导致不一致
- **先删后插无重试**：`save_sel_record()` 插入失败则记录丢失

### 4.5 event_mgmt 告警恢复异常

- BMC 重启后 `event_mgmt:init()` 从 SQLite `t_network_adapter_reset` 恢复 `alarm_states`，已持久化告警不会重复上报
- **alarm_states 无淘汰机制**：长期运行内存表只增不减，告警 key 持续变化时可能内存膨胀

---

## 5. 涉及文件位置

### 核心数据流文件（按调用顺序）

| 文件 | 行号 | 功能 |
|------|------|------|
| `devmon/include/devmon/driver_abi.h` | 43-53 | C-ABI 驱动契约结构体 |
| `devmon/src/device/driver.cpp` | 46-57 | dlopen/dlsym 加载驱动 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 600-618 | `update_sensor_event()` 门限比较核心 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 750-859 | assert/deassert 事件处理器注册与执行 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 995-1037 | `threshold_listen()` 属性变化入口 |
| `sensor/src/lualib/sensor/sensor_common.lua` | 75-98 | `get_scan_enabled()` 扫描使能判定 |
| `sensor/src/lualib/sensor/sensor_common.lua` | 127-154 | `convert_raw_to_normal()` 11 种方程归一化 |
| `sensor/src/lualib/sensor/sensor_common.lua` | 64-73 | `compare()` 有符号/无符号比较 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 541-565 | `process_event()` 事件级联编排 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 344-403 | 健康计数 + Entity/Global 级联 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 293-319 | assert/deassert 状态位域更新 |
| `sensor/src/lualib/entity/entity_instance.lua` | 36-75 | Entity 健康聚合 |
| `sensor/src/lualib/global/global_management.lua` | 76-119 | Global 健康聚合 |
| `sensor/src/lualib/sel/sel_event.lua` | 61-99 | SEL 内存消息增删查 |
| `sensor/src/lualib/sel/sel_management.lua` | 452-476 | `post_sel_msg()` 告警分发入口 |
| `sensor/src/lualib/sel/sel_management.lua` | 595-644 | `save_sel()` 持久化 + 策略切换 |
| `sensor/src/lualib/sel/sel_management.lua` | 431-450 | `send_platform_msg()` 平台事件发送 |
| `sensor/src/lualib/sel/sel_management.lua` | 81-181 | 双模式 SEL 存储策略表 |
| `sensor/src/lualib/pef/pef_management.lua` | 227-236 | `get_filter_data()` PEF 过滤 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 649-691 | `update_sensor_reading_status()` 扫描异常处理 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 693-730 | 非线性系数自动计算 |
| `sensor/src/lualib/sensor/sensor_management.lua` | 370-415 | SensorNumber 动态分配 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 279-291 | 数字离散互斥 |
| `sensor/src/lualib/sensor/sensor_instance.lua` | 98-227 | 离散事件监听与处理 |
| `sensor/src/lualib/shm_data_management.lua` | 83-195 | 共享内存读写 |

### 跨组件消费方

| 组件 | 文件 | 消费方式 |
|------|------|---------|
| thermal_mgmt | `cooling_mgmt.lua` | 1s 策略扫描 + 2s PWM 控制，通过 `data_keeping` 获取温度读数 |
| thermal_mgmt | `exception_policy.lua` | 温度传感器不可达 → 异常补偿策略（提升正常风扇转速） |
| event_mgmt | `event_mgmt.lua`, `software_event_mgmt.lua` | OAM 错包告警 / CSR 故障告警，MDB AddEvent_PACKED |
| web/redfish | - | 通过 Sensors 接口查询传感器列表和 SEL 事件 |

---

## 6. 数据流全景图

```
                         ┌─ devmon Scanner (I2C/GPIO 轮询) ─┐
                         │  D-Bus 属性写入 (external input) │
                         │  Entity 状态 (在位/上下电)        │
                         └──────────────┬───────────────────┘
                                        │
         ┌──────────────────────────────▼──────────────────────────────┐
         │               sensor_instance (事件引擎)                     │
         │                                                             │
         │  threshold_listen() / discrete_event_update()               │
         │   ├─ [归一化] convert_raw_to_normal() 11种方程               │
         │   ├─ [比较]   compare(Unit, Reading, Threshold)              │
         │   │           + hysteresis debounce 迟滞防抖                  │
         │   ├─ [判决]   process_event() → assert/deassert              │
         │   │    ├─ update_sel_list() → sel_event (内存 SEL 消息集)     │
         │   │    ├─ update_sensor_health() → Minor/Major/Critical 计数 │
         │   │    ├─ update_assert_state() → AssertStatus + SHM         │
         │   │    ├─ update_entity_health() → Entity 聚合              │
         │   │    └─ update_global_health() → Global 聚合              │
         │   └─ sel_sigs.post:emit(msg) ──────────────────────────────┐│
         └────────────────────────────────────────────────────────────┼┘
                                                                      │
         ┌────────────────────────────────────────────────────────────▼┐
         │            sel_management (持久化 + 分发)                     │
         │                                                             │
         │  post_sel_msg(data)                                         │
         │   ├─ send_platform_msg() → IPMI Platform Event (sel_filter)  │
         │   ├─ save_sel() → SQLite (策略切换: Unfull↔Full)            │
         │   │    ├─ save_sel_record() 先删后插                          │
         │   │    └─ save_sel_info() SHM 同步 + AlmostFull/Full 检测     │
         │   ├─ PEF 过滤 → PowerOff/Reset/PowerCycle/Alert              │
         │   └─ D-Bus PropertiesChanged → RecordSeq++                  │
         └──────────────────────────┬──────────────────────────────────┘
                                    │
              ┌─────────────────────┼─────────────────────┐
              ▼                     ▼                     ▼
       thermal_mgmt            event_mgmt           web/redfish
       (温度→PID→PWM)         (OAM/CSR告警)        (SEL展示/查询)
```
