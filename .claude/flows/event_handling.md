# openUBMC 事件处理全链路文档

## 概述

本文档描述 openUBMC 事件处理从触发源到用户可见告警的完整生命周期，涵盖事件检测、产生、去重、严重等级分配、本地持久化、SEL 存储、告警分发、北向通知的全链路流程。

---

## 1. 触发入口

openUBMC 的事件触发来源分为四大类：

### 1.1 传感器阈值越界

| 触发源 | 触发条件 | 检测组件 | 代码位置 |
|--------|----------|----------|----------|
| OAM 错包计数 | `oamErrPktCnt > 0` | `handler_eth_statistics` | `network_adapter/` |
| OAM 链路丢失 | `link_state == 1` | `handler_eth` | `network_adapter/` |
| 光模块电气异常 | TxPower/RxBias/RxPower/Temp 超出阈值 | `om_event_handler` | `network_adapter/src/lualib/infrastructure/om_event_handler.lua:148` |
| MCU 故障码 | MCU 主动上报错误码 | `add_event.generate_mcu_error_code` | `general_hardware/src/lualib/add_event.lua:18` |

### 1.2 硬件错误

| 触发源 | 触发条件 | 检测组件 | 代码位置 |
|--------|----------|----------|----------|
| PCIe 设备 CSR 故障 | 天池 Connector 加载异常 + 标卡不在位 | `software_event_mgmt` | `pcie_device/src/lualib/software_event_mgmt.lua:130` |
| 通用硬件故障码 | 任何硬件模块上报通用错误码 | `add_event.generate_error_code` | `general_hardware/src/lualib/add_event.lua:41` |
| BIOS 硬件告警 | 内存链路异常 / 电源链路异常 / VR 异常 | `domain.alarm.Alarm` | `bios/src/lualib/domain/alarm/alarm.lua:141` |

### 1.3 系统状态变更

| 触发源 | 触发条件 | 检测组件 | 代码位置 |
|--------|----------|----------|----------|
| SmBios 就绪 | 连续 3 次扫描 `SmBiosStatus == 3` | `software_event_mgmt` | `pcie_device/src/lualib/software_event_mgmt.lua:172` |
| Connector 属性变更 | `Presence` / `LoadStatus` 变化 | `software_event_mgmt` | `pcie_device/src/lualib/software_event_mgmt.lua:149` |

### 1.4 外部事件

| 触发源 | 触发条件 | 检测组件 | 代码位置 |
|--------|----------|----------|----------|
| BIOS POST 事件 | BIOS 启动过程中检测到电源/内存异常 | `domain.alarm.Alarm:alarm` | `bios/src/lualib/domain/alarm/alarm.lua:141` |
| BIOS 恢复 | BMC 启动后需要消除上次遗留告警 | `alarm_manager:recover` | `bios/src/lualib/domain/alarm/alarm_manager.lua:154` |

---

## 2. 分阶段步骤

### 2.1 事件检测 (Event Detection)

事件检测在数据采集路径中通过轮询驱动（BMA handler 模式）或事件驱动（MDB 属性变化回调模式）：

**轮询模式** (BMA handler):
```
handler_eth_statistics 周期性采集 OAM 统计数据
  └── check_oam_err_pkt_cnt(callback)
      └── 解析出 cnt, device_name, port_id
      └── 调用 event_mgmt:check_oam_err_pkt_cnt_alarm(cnt, device_name, port_id)
```
代码: `network_adapter/src/lualib/event/event_mgmt.lua:60`

**事件驱动模式** (MDB 回调):
```
business_connector 注册回调:
  pcie_device.client:OnConnectorPropertiesChanged(function(values, path, interface)
      └── 过滤 interface == 'bmc.kepler.Connector' 且 path 匹配
      └── 检查 Presence / LoadStatus 是否变化
      └── 调用 software_event_mgmt:update_state_task()
  end)
```
代码: `pcie_device/src/lualib/software_event_mgmt.lua:151`

**防抖检测模式** (光模块告警):
```
c_om_event_handler:scan_raw_value()
  └── 遍历 self.debounce_vals (每个 event_key → debounce 对象)
  └── trigger_fun_map[event_key](om_obj) 判断当前原始值是否应触发
  └── v:get_debounced_val(1/0) 防抖处理
  └── debounce_event_list[event_key] = 防抖后值
```
代码: `network_adapter/src/lualib/infrastructure/om_event_handler.lua:203`

### 2.2 事件创建 (Event Creation)

所有事件最终通过 MDB Events 对象的 `AddEvent_PACKED` 方法写入事件仓。参数结构固定为 8-9 字段：

| 字段 | 含义 | 示例值 |
|------|------|--------|
| `ComponentName` | 组件标识 | `"Port1"`, `"BMC"`, `"Memory"` |
| `State` | 告警状态 | `"true"` (assert) / `"false"` (deassert) |
| `EventKeyId` | 事件键值（全限定名） | `"Port.PortOAMErrorPackage"` |
| `MessageArgs` | JSON 编码的参数列表 | `'["adapter1","","Port 1"]'` |
| `SystemId` | 系统 ID | `"1"` 或 `""` |
| `ManagerId` | 管理器 ID | `"1"` 或 `""` |
| `ChassisId` | 机箱 ID | `"1"` 或 `""` |
| `NodeId` | 节点 ID | `"OpticalModule_..."` 或 `""` |
| `SubjectType` | 告警主体类型 | `"0x29"`, `"0x1A"` |
| `LedFaultCode` (可选) | LED 故障码 | 硬件相关 |
| `AdditionalInfo` (可选) | 附加信息 | 硬件相关 |

底层事件引擎实现：
```
network_adapter/src/lualib/infrastructure/event.lua:21-42
  add_event(param):
    1. client:ForeachEventsObjects 获取路径 == '/bmc/kepler/Systems/1/Events' 的唯一对象
    2. pcall(event_obj:AddEvent_PACKED(context.new(), param):unpack())
    3. 成功: RecordId 非 '0' → log notice
    4. 失败: pcall 异常或 RecordId == '0' → 进入重试
```

**重试机制**：不同组件使用不同重试策略：

| 组件 | 最大重试次数 | 重试间隔 | 代码位置 |
|------|-------------|----------|----------|
| network_adapter | 10 | 50ms | `network_adapter/src/lualib/infrastructure/event.lua:44-53` |
| general_hardware | (委托 network_adapter 的 infrastructure/event) | 同 | `general_hardware/src/lualib/infrastructure/event.lua` |
| bios | 2 | 50ms | `bios/src/lualib/infrastructure/event.lua:44-53` |

### 2.3 去重与过滤 (Filtering & Dedup)

openUBMC 实现了两级去重机制：

**第一级：内存态快速去重 (O(1))**

```
event_mgmt:check_oam_err_pkt_cnt_alarm (line 60-85)
  1. 生成唯一 key = cjson.encode({device_name, '', 'Port '..(port_id+1)})
  2. assert = (cnt > 0)
  3. if not assert == not alarm_states[args] then return end  -- 状态未翻转，跳过
  4. 状态翻转时才继续生成事件
```

`alarm_states` 是一个 Lua 表，以 JSON 编码的消息参数为 key，boolean 为 value。这种方式利用字符串哈希实现 O(1) 去重判断，避免了每次查询 MDB event 仓的开销。
代码: `network_adapter/src/lualib/event/event_mgmt.lua:24, 63`

**第二级：事件仓全量匹配去重**

```
software_event_mgmt:generate_tc_conn_csr_failure_event (line 83-124)
  1. get_alarm_list_matched(bus, 'BMC', nil, '0x1A000055', cjson.encode(msg_args))
  2. 调用 Event.get_latest_alarm_list(bus) 获取当前全量活跃告警
  3. 逐一按 ComponentName / EventName / EventCode / MessageArgs 四维匹配
  4. state == false 且 alarm_exist → deassert
  5. state == true 且 not alarm_exist → assert
```

四维匹配支持任意维度为空时跳过该维度。
代码: `pcie_device/src/lualib/software_event_mgmt.lua:33-68`

**光模块告警去重**：

```
om_event_handler:update_om_event (line 148-183)
  1. scan_raw_value() → 防抖后得到 debounce_event_list[event_key] = 0/1
  2. update_latest_alarm_list() → 同步 cur_event_list 为 event 仓当前告警快照
  3. debounce_event_list = 0 且 cur_event_list 有 → 消除告警
  4. debounce_event_list = 1 且 cur_event_list 无 → 产生告警
```

**BIOS 告警去重**：

```
alarm_manager:manager_event (line 138-144)
  state == true → event_pool:add_event(event) 将待消除告警写入 DB + 内存
  state == false → event_pool:remove_event(event) 从 DB + 内存移除
  重启后: init() → find_all_event() 从 DB EventMsg 表恢复
```
代码: `bios/src/lualib/domain/alarm/alarm_manager.lua:24, 94, 138`

### 2.4 严重等级分配 (Severity Assignment)

严重等级由事件 EventKeyId / EventCode 隐式关联。MDS 模型中定义了事件的严重等级（Critical / Major / Minor / Warning），由 `AddEvent_PACKED` 的参数在事件仓内部通过 EventKeyId 映射。当前版本未显式在业务层处理严重等级，这一职责委托给事件仓内部。

光模块防抖配置中，每个告警事件有独立的 `SubjectType`（如 `0x29`），通过该字段在 Redfish 层映射为标准严重等级。
代码: `network_adapter/src/lualib/infrastructure/om_event_handler.lua:23`

### 2.5 日志记录 (Logging)

各个阶段通过 `mc.logging` 框架记录关键步骤：

| 阶段 | 日志级别 | 内容示例 |
|------|----------|----------|
| 去重跳过 | debug | (无日志，直接 return) |
| 开始生成事件 | debug | `"generate tc_conn (path) csr failure event start"` |
| 事件写入成功 | notice | `"add event successfully, record id [xxx]"` |
| 事件写入失败 | error | `"add events failed, error_msg"` |
| 防抖触发/消除 | error | `"[om_event_handler] assert/deassert, event_key: xxx"` |
| 参数变化 | notice | `"[om_event_handler] optical module:xxx props:... dbd_trigger:1"` |

日志框架支持 `${name}` 占位符替换，所有 BMC 组件共享统一的日志基础设施。
代码: `network_adapter/src/lualib/event/event_mgmt.lua:55`, `pcie_device/src/lualib/software_event_mgmt.lua:107-121`

### 2.6 SEL 存储 (SEL Storage)

事件通过 `AddEvent_PACKED` 写入位于 MDB 资源树的事件仓：

- **对象路径**: `/bmc/kepler/Systems/1/Events`
- **接口名**: `bmc.kepler.Systems.Events`
- **写入接口**: `AddEvent_PACKED(ctx, params)` → 返回 RecordId
- **查询接口**: `GetAlarmList_PACKED(ctx, start_id, max_count, filter)` → 返回扁平 MappingTable 数组

**数据格式**: 事件仓返回的 `EventList` 为扁平化 `{Key, Value}` 对数组，每条告警记录由固定数量(num)的 Key-Value 对组成。`format_event_list` 通过检测第一个 Key 的重复出现来自动计算 num，无需接口文档约定字段数。
代码: `network_adapter/src/lualib/infrastructure/event.lua:64-89`

**最大查询条数**: `0xffff` (65535) 条。
代码: `network_adapter/src/lualib/infrastructure/event.lua:102`

### 2.7 本地持久化 (Local Persistence)

除事件仓外，部分组件使用 SQLite 进行本地告警状态持久化：

**OAM 告警持久化** (`event_mgmt`):
- 表: `t_network_adapter_reset`
- 主键: `(PerId, Key)` 联合主键，PerId 固定为 `'alarm_msgs'`
- assert=true → insert/update; assert=false → delete
- BMC 重启后通过 `init(reset_db)` → `query_alarm_msgs()` 恢复 `alarm_states`
代码: `network_adapter/src/lualib/event/event_mgmt.lua:118-145`

**BIOS 告警持久化** (`alarm_manager`):
- 表: `EventMsg` (字段: Id, ComponentName, State, EventKeyId, MessageArgs, SystemId, ManagerId, ChassisId, NodeId, SubjectType)
- Id = ComponentName + EventKeyId + MessageArgs + SystemId 拼接
- 重启恢复: `find_all_event()` 查询全表重建 `deassert_alarm_list_collection`
代码: `bios/src/lualib/domain/alarm/alarm_manager.lua:51-64, 94-115`

### 2.8 告警分发 (Alert Dispatch)

告警从事件仓分发到用户可见界面，通过以下三层路径：

**WebUI 路径**:
```
事件仓 (/bmc/kepler/Systems/1/Events)
  └── 后端 REST API (/UI/Rest/Maintenance/*)
      └── WebUI AlarmEvent.vue 页面 (3 标签页)
          ├── 当前告警 (CURRENT_ALARM) → Alarm.vue 组件
          ├── 系统事件 (SYSTEM_EVENT) → Event.vue 组件
          └── SEL 事件 (SEL_EVENT) → Sensor.vue 组件
```
代码: `webui/src/pages/Maintance/AlarmEvent/AlarmEvent.vue:9-26`

**北向通知配置** (WebUI Report 页面):
```
/UI/Rest/Maintenance/EmailNotification   → Email.vue (SMTP 邮件告警)
/UI/Rest/Maintenance/TrapNotification    → Trap.vue (SNMP Trap 告警)
/UI/Rest/Maintenance/SyslogNotification → Syslog 配置
```
代码: `webui/src/pages/Maintance/Report/report.service.ts:15, 35, 53`

**IPMI SEL 路径** (规划中):
IPMI SEL 命令（Get SEL Entry / Get SEL Info）由 `ipmi_mgmt` 组件承载。当前 `ipmi_mgmt` 为骨架实现，SEL 查询功能待后续版本填充。
代码: `ipmi_mgmt/src/ipmi_mgmt.cpp:18-51`

### 2.9 通知发送 (Notification Dispatch)

告警通知的三种渠道：

**SMTP 邮件通知**:
- 端点: `PATCH /UI/Rest/Maintenance/EmailNotification`
- 配置项: SMTP 服务器地址、端口、发件人、密码（RSA 加密）、主题、收件人
- 测试端点: `POST /UI/Rest/Maintenance/TestEmailNotification`
代码: `webui/src/pages/Maintance/Report/component/Email.vue`

**SNMP Trap 通知**:
- 端点: `PATCH /UI/Rest/Maintenance/TrapNotification`
- 版本: SNMPv1 / SNMPv2c / SNMPv3
- 配置项: 使能开关、版本、模式、共同体名（敏感字段加密）
代码: `webui/src/pages/Maintance/Report/component/Trap.vue`

**Redfish EventService**:
- Redfish 协议的 EventService 机制在 openUBMC 框架中规划，当前 WebUI 侧未集成独立的 Redfish 事件订阅页面
- 告警数据通过 MDB 事件仓上层的 REST 接口暴露

---

## 3. 关键状态机

### 3.1 事件生命周期状态机

```
                  ┌──────────────┐
                  │  检测到触发条件 │
                  └──────┬───────┘
                         │
                    ┌────▼────┐
                    │ 防抖判断  │ (仅光模块告警)
                    └────┬────┘
                         │ 防抖通过
                    ┌────▼────┐
                    │ 去重判断  │──── 状态未翻转 ────► [跳过]
                    └────┬────┘
                         │ 状态翻转
                    ┌────▼────┐
                    │ 构造 AddEvent │
                    │ 参数         │
                    └────┬────┘
                         │
                    ┌────▼─────────┐
                    │ AddEvent_PACKED │── 失败 ──► [重试 max:2-10次]
                    └────┬─────────┘
                         │ 成功 (RecordId)
                    ┌────▼────┐
                    │ 更新内存态 │
                    │ alarm_states │
                    └────┬────┘
                         │
                    ┌────▼────┐
                    │ 持久化DB  │
                    │ (可选)    │
                    └────┬────┘
                         │
                    ┌────▼────┐
                    │ 通知分发  │
                    └─────────┘
```

**消除告警** (deassert):
```
检测条件消失 → 构造 State='false' 的 AddEvent → 事件仓记录"告警已消除" → 更新内存态 → 清除 DB
```

### 3.2 光模块防抖状态机

```
c_om_event_handler 内部状态:

debounce_vals:       event_key → DEBOUNCED_CONT 对象
cur_event_list:      event_key → alarm_msg_args (从事件仓同步)
debounce_event_list: event_key → 0 (未触发) / 1 (触发)

每轮 update_om_event() 循环:
  1. scan_raw_value() → trigger_fun(om_obj) 读取当前硬件原始值
     └── 原始触发 → get_debounced_val(1)  // 向 1 累计
     └── 原始正常 → get_debounced_val(0)  // 向 0 衰减
  2. update_latest_alarm_list() → 从事件仓同步 cur_event_list
  3. 比对 debounce_event_list vs cur_event_list:
     ├── debounced=0, cur=1 → generate_om_event(key, 'false')  // 消除
     └── debounced=1, cur=nil → generate_om_event(key, 'true')  // 产生
```

防抖参数:
- `DEFAULT_CONT_NUM = 15` (默认持续防抖次数)
- `DEFAULT_DEBOUNCE_TYPE = DEBOUNCED_CONT`
- Hi182x 配置可覆盖防抖参数（如偏置电流防抖次数 3）

代码: `network_adapter/src/lualib/infrastructure/om_event_handler.lua:21-22, 148-183, 203-218`

### 3.3 SmBios 门控状态机

```
软件告警产生依赖 SmBios 就绪，避免 BMC 启动初期数据未就绪时的误告警:

software_event_mgmt.smbios_ready: false → true

状态转换条件:
  update_smbios_ready_task()
    └── 连续 3 次扫描 SmBiosStatus == 3（每次间隔 6 秒，总计 18 秒）
    └── 任何一次 != 3 → smbios_ready = false, 重新开始计数
    └── 3 次全部通过 → smbios_ready = true
        └── 遍历 conn_pair_list 触发所有待决告警判断
```

三路信号源（任一触发都调用 `update_smbios_ready_task`）:
1. `OnSmBiosPropertiesChanged` — SmBios 属性变化
2. `OnSmBiosInterfacesAdded` — SmBios 对象上树
3. `ForeachSmBiosObjects` — SmBios 对象已存在

代码: `pcie_device/src/lualib/software_event_mgmt.lua:172-197, 199-223`

### 3.4 BIOS 告警恢复状态机

```
alarm_manager:recover(system_id)
  1. 检查 in_recover_collection[system_id] 防止重入
  2. 设置 in_recover = true
  3. 遍历 event_pool 中该系统的所有待消除告警
  4. 逐个调用 event_util.generate_event(v) 产生 deassert 事件
  5. event_pool:reset(system_id) 清除所有记录
  6. 设置 in_recover = false
```

数据库持久化状态:
```
EventMsg 表:
  ┌─────────────────────┬─────────┐
  │ Id (主键)            │ 拼接 key │
  │ ComponentName       │ 组件名   │
  │ State               │ "false"  │ (deassert 事件)
  │ EventKeyId          │ 事件键   │
  │ MessageArgs         │ 参数     │
  │ SystemId/ManagerId  │ 系统标识 │
  │ ChassisId/NodeId    │ 位置标识 │
  │ SubjectType         │ 主体类型 │
  └─────────────────────┴─────────┘
```

代码: `bios/src/lualib/domain/alarm/alarm_manager.lua:51-64, 154-179`

### 3.5 SEL 事件仓查询（无轮转机制）

当前 `GetAlarmList_PACKED` 最大查询条数为 `0xffff` (65535)。当告警数量超过此限制时，旧告警的可见性和管理策略由事件仓内部决定。业务层未实现基于时间窗口或条数的主动轮转/淘汰逻辑。

---

## 4. 异常路径

### 4.1 事件风暴保护

| 防护机制 | 实现位置 | 策略 |
|----------|----------|------|
| 光模块告警防抖 | `om_event_handler:scan_raw_value` (line 203) | 默认 15 次持续防抖 (DEBOUNCED_CONT)，仅持续触发才产生告警 |
| 内存快速去重 | `event_mgmt:check_oam_err_pkt_cnt_alarm` (line 63) | JSON 编码 key 的哈希去重，状态未翻转直接返回 |
| 事件仓全量匹配 | `software_event_mgmt.get_alarm_list_matched` (line 33) | 查询全量当前告警，避免重复写入 |
| BIOS 协程限流 | `alarm.lua:112` | 最大并发协程数 50 (MAX_COROUTINE_NUM) |

### 4.2 AddEvent 写入失败处理

```
add_event 写入失败:
  1. pcall 捕获异常 → error 日志
  2. retry_add_event: 最多 RETRY_TIMES 次重试 (间隔 50ms)
     - network_adapter: 10 次
     - bios: 2 次
  3. 全部失败 → error 异常抛出 (generate_event 内)
  4. 上层调用方 pcall 捕获:
     - event_mgmt:add_event 返回 false → 上级 return false, 不更新 alarm_states
     - software_event_mgmt: pcall 捕获, log:error 记录
```

特殊处理 — bios 侧 State 重复检测:
```lua
-- bios/infrastructure/event.lua:32-35
if err_str == 'PropertyValueError: Incorrect value of property State.' then
    -- 事件已存在，视为成功
    log:info('[bios]event exist, no need add')
    return true
end
```

### 4.3 日志溢出

当前版本未实现事件仓的条目淘汰或容量限制。`GetAlarmList_PACKED` 最大查询 65535 条，超出后行为由底层决定。持久化 DB（`t_network_adapter_reset` / `EventMsg`）无写入量限制，长期运行后可能膨胀。建议后续增加基于时间或条数上限的淘汰机制。

### 4.4 通知失败处理

| 通知渠道 | 失败处理 | 代码位置 |
|----------|----------|----------|
| SMTP 邮件 | 前端 `PATCH` 失败 → catch 抛出错误提示 | `report.service.ts:38-44` |
| SNMP Trap | 前端 `PATCH` 失败 → catch 抛出错误提示 | `report.service.ts:53-60` |
| IPMI SEL | 当前为骨架实现，未处理通知失败 | `ipmi_mgmt/src/ipmi_mgmt.cpp` |

邮件和 Trap 通知均提供测试接口 (`TestEmailNotification` / `TestSyslogNotification`)，允许运维人员手动验证通道可用性。

### 4.5 SmBios 未就绪

```
天池 CSR 故障告警依赖 SmBios 就绪:
  若 smbios_ready == false:
    update_state_task 返回 nil → generate_..._event 不执行
  等待 SmBios 就绪 (连续 3 次 status==3) 后:
    遍历所有待决 conn_pair → 批量触发告警判断
```

代码: `pcie_device/src/lualib/software_event_mgmt.lua:138-139, 193-196`

### 4.6 参数解析失败

```
software_event_mgmt.parse_tc_csr_failure_args:
  若 pai 为空或 Location 不匹配 '^RiserCard(%d+)$':
    返回 false, {} → generate_..._event 直接 return, 不产生告警
```

代码: `pcie_device/src/lualib/software_event_mgmt.lua:70-81, 91-93`

---

## 5. 涉及文件位置

### 5.1 核心事件管理

| 文件 | 行数 | 说明 |
|------|------|------|
| `network_adapter/src/lualib/event/event_mgmt.lua` | 147 | OAM 告警管理与 SQLite 持久化 |
| `network_adapter/src/lualib/infrastructure/event.lua` | 132 | 底层事件引擎：AddEvent_PACKED 封装 + 重试 + format_event_list |
| `network_adapter/src/lualib/infrastructure/om_event_handler.lua` | 236 | 光模块防抖告警状态机 |
| `pcie_device/src/lualib/software_event_mgmt.lua` | 246 | 天池 Connector CSR 故障告警管理 |

### 5.2 硬件告警生成

| 文件 | 行数 | 说明 |
|------|------|------|
| `general_hardware/src/lualib/add_event.lua` | 70 | 通用告警生成函数：MCU 错误码 + 通用错误码 |
| `general_hardware/src/lualib/infrastructure/event.lua` | 约132 | general_hardware 侧事件引擎副本 |

### 5.3 BIOS 告警

| 文件 | 行数 | 说明 |
|------|------|------|
| `bios/src/lualib/domain/alarm/alarm.lua` | 206 | BIOS 告警生成：内存链路/电源链路/VR 异常 |
| `bios/src/lualib/domain/alarm/alarm_manager.lua` | 182 | BIOS 告警池管理：持久化 + 消除 + 恢复 |
| `bios/src/lualib/domain/alarm/defs.lua` | 75 | BIOS 告警类型与参数枚举 |
| `bios/src/lualib/infrastructure/event.lua` | 69 | BIOS 侧事件引擎 (重试 2 次) |

### 5.4 光模块防抖配置

| 文件 | 行数 | 说明 |
|------|------|------|
| `network_adapter/src/lualib/event/debounce_config/hi182x_om.lua` | - | Hi182x 光模块防抖配置 (36 个事件 x 8 通道) |
| `network_adapter/src/lualib/event/debounce_config/npu_om.lua` | - | NPU 光模块防抖配置 (36 个事件 x 8 通道) |

### 5.5 北向通知与 WebUI

| 文件 | 行数 | 说明 |
|------|------|------|
| `webui/src/pages/Maintance/AlarmEvent/AlarmEvent.vue` | 57 | 告警页面主视图（当前告警/系统事件/SEL 三标签页） |
| `webui/src/pages/Maintance/AlarmEvent/components/Alarm.vue` | - | 当前告警子组件 |
| `webui/src/pages/Maintance/Report/component/Email.vue` | - | SMTP 邮件告警配置页面 |
| `webui/src/pages/Maintance/Report/component/Trap.vue` | - | SNMP Trap 告警配置页面 |
| `webui/src/pages/Maintance/Report/report.service.ts` | - | 邮件/Trap/Syslog REST API 封装 |

### 5.6 IPMI 协议栈

| 文件 | 行数 | 说明 |
|------|------|------|
| `ipmi_mgmt/src/ipmi_mgmt.cpp` | 53 | IPMI 服务骨架 (init/start/stop/cleanup) |
| `ipmi_mgmt/include/ipmi_mgmt.h` | 32 | IPMI 服务类声明 |
| `ipmi_mgmt/src/main.cpp` | 48 | IPMI 应用入口：工厂注册 + 生命周期管理 |

### 5.7 测试文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `network_adapter/test/unit/test_event_mgmt.lua` | 28 | event_mgmt 单元测试 (仅 mock 验证) |
| `pcie_device/test/unit/test_software_event_mgmt.lua` | 177 | software_event_mgmt 单元测试 (含全套 mock) |
| `ipmi_mgmt/tests/test_ipmi_mgmt.cpp` | - | IPMI 服务生命周期单元测试 |

---

## 6. 架构总览图

```
                            ┌───────────────────────────────────┐
                            │           告警触发源               │
                            │                                   │
                            │  ┌─────────────────────────────┐  │
                            │  │ BMA handler (轮询检测)        │  │
                            │  │  · handler_eth_statistics    │  │
                            │  │  · handler_eth               │  │
                            │  │  · om_event_handler (防抖)   │  │
                            │  └──────────────┬──────────────┘  │
                            │                 │                  │
                            │  ┌──────────────▼──────────────┐  │
                            │  │ MDB 属性回调 (事件驱动)       │  │
                            │  │  · business_connector        │  │
                            │  │  · SmBios 属性/接口变化      │  │
                            │  └──────────────┬──────────────┘  │
                            │                 │                  │
                            │  ┌──────────────▼──────────────┐  │
                            │  │ BIOS POST 事件 (外部推送)     │  │
                            │  │  · domain.alarm.Alarm:alarm  │  │
                            │  └──────────────┬──────────────┘  │
                            └─────────────────┼─────────────────┘
                                              │
                    ┌─────────────────────────┼─────────────────────────┐
                    │                         ▼                          │
                    │  ┌──────────────────────────────────────────────┐ │
                    │  │          去重 & 过滤层                        │ │
                    │  │                                              │ │
                    │  │  · alarm_states 内存 O(1) 去重               │ │
                    │  │  · get_alarm_list_matched 事件仓四维匹配      │ │
                    │  │  · cur_event_list vs debounce_event_list    │ │
                    │  │  · BIOS alarm_manager deassert pool         │ │
                    │  └──────────────────┬───────────────────────────┘ │
                    │                     │                              │
                    │  ┌──────────────────▼───────────────────────────┐ │
                    │  │        事件生成 & 持久化                      │ │
                    │  │                                              │ │
                    │  │  · AddEvent_PACKED → MDB Events 事件仓       │ │
                    │  │    /bmc/kepler/Systems/1/Events             │ │
                    │  │  · retry_add_event (2-10 次, 50ms 间隔)     │ │
                    │  │  · SQLite 本地持久化                         │ │
                    │  │    t_network_adapter_reset / EventMsg       │ │
                    │  └──────────────────┬───────────────────────────┘ │
                    └────────────────────┼─────────────────────────────┘
                                         │
                ┌────────────────────────┼──────────────────────────┐
                │                        ▼                             │
                │  ┌─────────────────────────────────────────────┐   │
                │  │          北向通知分发                         │   │
                │  │                                             │   │
                │  │  ┌───────────┐ ┌──────────┐ ┌──────────┐   │   │
                │  │  │  WebUI    │ │  SNMP    │ │  SMTP    │   │   │
                │  │  │ AlarmEvent│ │  Trap    │ │  Email   │   │   │
                │  │  │  页面     │ │  通知    │ │  通知    │   │   │
                │  │  └─────┬─────┘ └────┬─────┘ └────┬─────┘   │   │
                │  │        │            │            │          │   │
                │  │  ┌─────▼────────────▼────────────▼─────┐   │   │
                │  │  │  后端 REST API                       │   │   │
                │  │  │  /UI/Rest/Maintenance/*             │   │   │
                │  │  └────────────────────────────────────┘   │   │
                │  └─────────────────────────────────────────────┘   │
                │                                                     │
                │  ┌─────────────────────────────────────────────┐   │
                │  │          规划中                              │   │
                │  │  · IPMI SEL (ipmi_mgmt 组件，骨架实现)       │   │
                │  │  · Redfish EventService                     │   │
                │  └─────────────────────────────────────────────┘   │
                └────────────────────────────────────────────────────┘
```
