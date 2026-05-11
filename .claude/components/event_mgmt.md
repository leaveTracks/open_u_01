---
component: event_mgmt
layer: app_business
category: event_management
deps:
  - mc.singleton
  - mc.class
  - mc.logging
  - mc.context
  - mc.mdb
  - skynet
  - cjson
  - infrastructure.event
  - network_adapter.client
  - pcie_device.client
  - common
consumed_by:
  - network_adapter
  - pcie_device
primary_lang:
  - lua
---

# event_mgmt -- 软件告警管理与持久化

## 1. 职责概述

event_mgmt 是 openUBMC 的软件告警集中管理组件，负责：

1. **告警产生与消除**：通过 MDB Events 接口调用 `AddEvent_PACKED`，以参数化的方式生成或消除 BMC 软件类告警（assert/deassert），支持带防抖的 OAM 链路告警（通过 `event_mgmt` 模块）和 PCIe 设备 CSR 故障告警（通过 `software_event_mgmt` 模块）。
2. **本地告警状态持久化**：在本地 SQLite 数据库 `t_network_adapter_reset` 表中维护告警状态快照，BMC 重启后能从持久化数据恢复告警状态，避免告警丢失或重复上报。
3. **告警去重判断**：通过内存缓存 `alarm_states` 结合 `MessageArgs`（JSON 编码的参数列表）作为告警唯一标识，每次触发前比对新旧状态，仅在状态翻转时才写库并上报事件，避免相同告警重复上报。
4. **已有告警查询**：提供 `get_latest_alarm_list` 接口从 event 仓查询当前所有活跃告警，按 `ComponentName`、`EventCode`、`EventName`、`MessageArgs` 多维匹配过滤，为告警消除提供依据。

组件以单例模式运行，被 `network_adapter` 和 `pcie_device` 两个上层业务进程消费。其源码目前未形成独立组件目录（`event_mgmt/` 为空的 git submodule），实际实现分散在消费方组件内。

## 2. 对外接口

### 2.1 event_mgmt（OAM 告警管理）

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `event_mgmt:init(reset_db)` | 被 network_adapter_app 调用 | Lua 函数 | 注入本地 DB 句柄，从 `t_network_adapter_reset` 表恢复历史告警状态到内存 `alarm_states` |
| `event_mgmt:add_event(params)` | 内部调用 | Lua 函数 | 向 MDB Events 对象发送 `AddEvent_PACKED` 请求，params 为 `{{"key","value"},...}` 格式的参数表 |
| `event_mgmt:check_oam_err_pkt_cnt_alarm(cnt, device_name, port_id)` | 被 handler_eth_statistics 调用 | Lua 函数 | OAM 链路错包计数告警：cnt>0 时 assert，否则 deassert，EventKeyId=`Port.PortOAMErrorPackage` |
| `event_mgmt:check_oam_lost_link_state_alarm(state, device_name, port_id)` | 被 handler_eth 调用 | Lua 函数 | OAM 链路丢失告警：state==1 时 assert，state==0 时 deassert，EventKeyId=`Port.PortOAMLostLink` |
| `event_mgmt:update_alarm_msg(assert, key, value)` | 内部调用 | Lua 函数 | 持久化单条告警：assert=true 时 insert/update，false 时 delete |
| `event_mgmt:query_alarm_msgs()` | 内部调用 | Lua 函数 | 查询 DB 中所有 PerId='alarm_msgs' 的 Key 列表 |

### 2.2 software_event_mgmt（CSR 故障告警管理）

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `software_event_mgmt:ctor(bus)` | 被 pcie_device_app 调用 | Lua 函数 | 构造函数，传入 MDB bus 句柄，初始化 conn_pair_list / smbios_ready / update_event_task_list |
| `software_event_mgmt:init()` | 被 pcie_device_app 调用 | Lua 函数 | 通过 `skynet.fork_once` 启动 SmBios 信号监听（OnSmBiosPropertiesChanged / OnSmBiosInterfacesAdded / ForeachSmBiosObjects） |
| `software_event_mgmt:generate_tc_conn_csr_failure_event(state, tc_conn, pai)` | 被 business_connector 调用 | Lua 函数 | 根据天池 Connector 加载状态产生/消除 CSR 故障告警，先查 event 仓是否已有匹配告警再决策 |
| `software_event_mgmt:update_conn_tc_csr_failure_event(ref_tc_conn, ref_conn, ref_pai)` | 被 business_connector 调用 | Lua 函数 | 监听天池 Connector 属性变化（Presence、LoadStatus），延迟 6 秒后初始判断，实时更新告警 |
| `software_event_mgmt:register_smbios_signal()` | 内部调用 | Lua 函数 | 注册 SmBios 对象上树和属性变化回调，检测 SmBiosStatus 连续 3 次为 3 后触发告警判断 |
| `software_event_mgmt:update_state_task(ref_tc_conn, ref_conn)` | 内部调用 | Lua 函数 | 判断天池 Connector 加载异常：需 Presence=1、LoadStatus≠0,255、smbios_ready=true、标卡不在位 |

### 2.3 infrastructure/event（底层事件引擎）

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `Event.generate_event(msg)` | 被 event_mgmt / om_event_handler / add_event 调用 | Lua 函数 | 底层封装：定位 `/bmc/kepler/Systems/1/Events` 对象，调用 `AddEvent_PACKED`，失败重试 10 次 |
| `Event.get_latest_alarm_list(bus)` | 被 om_event_handler / software_event_mgmt 调用 | Lua 函数 | 从 MDB 获取活跃告警列表（GetAlarmList_PACKED），按固定字段数解析 MappingTable 数组 |
| `Event.generate_om_event(com_name, is_assert, event_key_id, msg_args, subj_type, node_id)` | 被 om_event_handler 调用 | Lua 函数 | 光模块告警封装：组装 ComponentName/State/EventKeyId/MessageArgs/SystemId 等字段 |
| `add_event.generate_error_code(...)` | 被 general_hardware 业务调用 | Lua 函数 | 通用错误码告警，支持可选 LedFaultCode 和 AdditionalInfo |
| `add_event.generate_mcu_error_code(...)` | 被 general_hardware 业务调用 | Lua 函数 | MCU 故障码告警，固定 4 个 MessageArgs：slot_id/name/event_desc_en/err_code |

## 3. 内部模块

```
event_mgmt/                           # git submodule（空目录，源码未拉取）
└── README.md                         # "Event management app"（仅一行描述）

实际源码位置：
network_adapter/src/lualib/event/
├── event_mgmt.lua                    # ★ 主模块：OAM 告警管理与 DB 持久化 (147行)
├── debounce_config/
│   ├── hi182x_om.lua                # Hi182x 光模块防抖配置（36个告警事件 × 8通道）
│   └── npu_om.lua                   # NPU 光模块防抖配置（36个告警事件 × 8通道）

network_adapter/src/lualib/infrastructure/
├── event.lua                        # 底层事件生成引擎（含重试+format_event_list，132行）
└── om_event_handler.lua             # 光模块防抖告警状态机（236行）

pcie_device/src/lualib/
└── software_event_mgmt.lua          # ★ 天池Connector CSR故障告警管理 (246行)

general_hardware/src/lualib/
├── add_event.lua                    # 通用告警生成帮助函数（MCU错误码+通用错误码，70行）
└── infrastructure/event.lua         # general_hardware 的底层事件引擎副本（与上相似）

测试文件：
network_adapter/test/unit/
└── test_event_mgmt.lua              # event_mgmt 单元测试（28行，仅 mock add_event/update_alarm_msg）
pcie_device/test/unit/
└── test_software_event_mgmt.lua     # software_event_mgmt 单元测试（177行，含全套 mock）
```

### 3.1 event_mgmt.lua 详解

**位置**: `network_adapter/src/lualib/event/event_mgmt.lua`（147 行）

| 属性 | 值 |
|------|-----|
| 返回方式 | `return singleton(event_mgmt)` 单例 |
| 依赖 | `mc.singleton`, `mc.class`, `mc.logging`, `cjson`, `mc.context`, `network_adapter.client` |
| 内部常量 | `DB_PERID='alarm_msgs'`, `TABLE_NAME='t_network_adapter_reset'` |
| 内部状态 | `alarm_states` 表，key=`cjson.encode({device_name, '', 'Port N'})`，value=boolean |

**方法详解**：

- **init(reset_db)**: 保存 DB 句柄到 `self.reset_db`，调用 `query_alarm_msgs()` 获取所有持久化的告警 key，填充 `alarm_states[key]=true`
- **add_event(params)**: 通过 `client:ForeachEventsObjects` 遍历获取唯一 Events 对象（闭包中 `event_obj = o`），`pcall` 调用 `event_obj:AddEvent_PACKED(ctx.new(), params):unpack()`，成功时日志记录 RecordId
- **check_oam_err_pkt_cnt_alarm(cnt, device_name, port_id)**: 
  1. 生成 args=`json.encode({device_name, '', 'Port '..(port_id+1)})`
  2. assert=`cnt>0`，比对 `not assert == not alarm_states[args]` 时 return（去重）
  3. 构造 8 字段 params 表，调用 `add_event(params)`
  4. 更新 `alarm_states[args]=assert`，调用 `update_alarm_msg(assert, args, '')`
- **check_oam_lost_link_state_alarm(state, device_name, port_id)**: 流程同上，assert=`state==1`，EventKeyId=`Port.PortOAMLostLink`
- **update_alarm_msg(assert, key, value)**: 操作 `t_network_adapter_reset` 表（联合主键 `PerId+Key`），assert=false 时 `record:delete()`，assert=true 时判断 `record.__datas` 非空则更新 value 否则新建记录，最后 `record:save()`
- **query_alarm_msgs()**: `SELECT * WHERE PerId='alarm_msgs'`，遍历结果收集 `value.__datas.Key` 到数组

### 3.2 software_event_mgmt.lua 详解

**位置**: `pcie_device/src/lualib/software_event_mgmt.lua`（246 行）

| 属性 | 值 |
|------|-----|
| 返回方式 | `return singleton(software_event_mgmt)` 单例 |
| 依赖 | `mc.class`, `mc.singleton`, `mc.logging`, `cjson`, `common`, `pcie_device.client`, `infrastructure.event`, `skynet` |
| 关键常量 | `CSR_FAILURE_EVENT_COMPONENT='BMC'`, `CSR_FAILURE_EVENT_KEY_ID='BMC.AccessCSRFailure'`, `CSR_FAILURE_EVENT_CODE='0x1A000055'`, `BMC_SUBJECT_TYPE=0x1A`, `CONNECTOR_INTF='bmc.kepler.Connector'`, `DEFAULT_SMBIOS_PATH='/bmc/kepler/Systems/1/SmBios'` |
| 关键状态 | `conn_pair_list`（天池Connector/标卡Connector/PAI 三元组）, `smbios_ready`（SmBios 就绪标志） |

**内部函数**（非方法）：
- `get_alarm_list_matched(bus, component_name, event_name, event_code, msg_args)`: 调用 `event.get_latest_alarm_list(bus)` 获取全量告警，逐个按四维条件匹配过滤，参数为空则跳过该维度匹配
- `parse_tc_csr_failure_args(tc_conn, pai)`: 从 pai.Location 正则提取 `RiserCard<slot>`，构造 `{'PCIeRiser'..slot, tc_conn.Type..tc_conn.Slot}` 参数

**方法详解**：
- `ctor(bus)`: 存储 bus、初始化 `update_event_task_list`、`conn_pair_list={}`、`smbios_ready=false`
- `init()`: `skynet.fork_once(register_smbios_signal)` 异步启动 SmBios 监听
- `generate_tc_conn_csr_failure_event(state, tc_conn, pai)`: state 为 nil 直接返回；解析参数失败返回；先查 event 仓当前是否存在匹配告警；state=false 且有告警则 deassert；state=true 且无告警则 assert；均通过 `cmn.generate_event(EventKeyID, msg_args, state, ComponentName, SubjectType)` 上报
- `update_state_task(ref_tc_conn, ref_conn)`: 天池加载异常检查（Presence=1 && LoadStatus≠0,255）；smbios_ready=false 时返回 nil；标卡 Presence=0 时 state=true
- `update_conn_tc_csr_failure_event(ref_tc_conn, ref_conn, ref_pai)`: 注册 OnConnectorPropertiesChanged 监听 Presence/LoadStatus 变化；`cmn.skynet.sleep(6000)` 延迟 6 秒后初始判断一次
- `register_smbios_signal()`: 三路信号——OnSmBiosPropertiesChanged（属性变化）、OnSmBiosInterfacesAdded（对象上树）、ForeachSmBiosObjects（已存在对象遍历），任一触发调用 `update_smbios_ready_task`
- `update_smbios_ready_task()`: 获取 SmBios 对象，连续 3 次扫描（每次间隔 6 秒）`SmBiosStatus==3` 则标记 `smbios_ready=true`，遍历 conn_pair_list 触发所有待决告警判断

### 3.3 infrastructure/event.lua 详解

**位置**: `network_adapter/src/lualib/infrastructure/event.lua`（132 行）

核心常量：`EVENTS_PATH='/bmc/kepler/Systems/1/Events'`, `EVENTS_INTF='bmc.kepler.Systems.Events'`

- `add_event(param)`: 通过 `ForeachEventsObjects` 定位路径匹配的 Events 对象，`pcall` 调用 `AddEvent_PACKED`，record='0' 视为失败
- `retry_add_event(param)`: 最多 10 次重试，每次 `skynet.sleep(50)`（50ms 间隔），全部失败返回 false
- `format_event_list(list)`: 解析 MDB 返回的 `MappingTable` 扁平数组（`{Key,Value}` 对数组）为对象列表。通过检测第一个 Key 的重复出现来确定每个对象的字段数 num，然后按 num 分组还原
- `get_latest_alarm_list(bus)`: 缓存 `Event.event_obj`（首次通过 `mdb.get_object` 获取），调用 `GetAlarmList_PACKED(1, 0xffff, {})` 拉取最多 65535 条活跃告警
- `generate_om_event(...)`: 光模块告警封装，固定填充 `SystemId='1', ManagerId='1', ChassisId='1', NodeId=node_id, SubjectType=tostring(subj_type)`，`MessageArgs` 通过 `cjson.encode` 序列化

### 3.4 om_event_handler.lua 详解

**位置**: `network_adapter/src/lualib/infrastructure/om_event_handler.lua`（236 行）

光模块防抖告警状态机，关键数据结构：
- `debounce_vals`: `{event_key → debounce对象}`
- `cur_event_list`: `{event_key → 上次告警的MessageArgs}`（从 event 仓同步）
- `debounce_event_list`: `{event_key → 0/1}`（防抖后的触发状态）
- `event_key_id_map`, `subject_type_map`, `prop_names_map`, `trigger_fun_map`, `args_fun_map`: 从防抖配置解析的事件映射表

核心方法 `update_om_event()`:
1. `scan_raw_value()` 扫描所有已初始化的防抖对象原始值，调用 `trigger_fun(om_obj)` 判断当前是否应触发
2. 防抖处理：`v:get_debounced_val(1/0)` 获取防抖后的值
3. `update_latest_alarm_list()` 同步 event 仓当前告警列表
4. 遍历 `debounce_event_list`：值=0 但 `cur_event_list` 中有则消除告警；值=1 但 `cur_event_list` 中无则产生告警

### 3.5 测试文件

**test_event_mgmt.lua** (28 行): 仅 2 个用例——`setupClass` 中 mock `add_event` 和 `update_alarm_msg` 为空函数，`test_event` 验证 `check_oam_err_pkt_cnt_alarm(1,'',1)` 和 `check_oam_lost_link_state_alarm(1,'',2)` 返回 true。未覆盖 DB 持久化、init 恢复、边界条件。

**test_software_event_mgmt.lua** (177 行): 完整 mock `pcie_device.client`、`infrastructure.event`、`common`、`cjson` 四个模块，验证：
- SmBios 信号注册（三路信号回调触发）
- Connector 属性变化监听触发告警生成/消除
- `get_alarm_list_matched` 四维匹配逻辑（含 error 异常分支）
- `parse_tc_csr_failure_args` 参数解析
- `generate_tc_conn_csr_failure_event` 各种 state/参数组合（nil、false、true、无效参数、无 PAI）

## 4. 数据流

### 4.1 总体架构

```
                       ┌──────────────────────────────────────┐
                       │            告警触发源                  │
                       │                                      │
                       │  handler_eth (OAM链路丢失)            │
                       │  handler_eth_statistics (OAM错包)     │
                       │  business_connector (天池CSR故障)     │
                       │  om_event_handler (光模块防抖告警)     │
                       └──────────────┬───────────────────────┘
                                      │
              ┌───────────────────────┼───────────────────────┐
              │                       ▼                        │
              │  ┌─────────────────────────────────────────┐   │
              │  │  event_mgmt / software_event_mgmt 层     │   │
              │  │                                         │   │
              │  │  ① 去重判断: alarm_states vs 新状态      │   │
              │  │  ② 构造 AddEvent 参数 (8+字段)           │   │
              │  │  ③ 更新内存 alarm_states                 │   │
              │  │  ④ 调用 DB insert/delete (持久化)        │   │
              │  └──────┬─────────────────┬────────────────┘   │
              │         │                 │                     │
              │  ┌──────▼──────┐  ┌───────▼──────────────┐    │
              │  │  MDB Event  │  │  本地 SQLite DB        │    │
              │  │  /bmc/      │  │  t_network_adapter_   │    │
              │  │  kepler/    │  │  reset                 │    │
              │  │  Systems/1/ │  │  PRIMARY KEY           │    │
              │  │  Events     │  │  (PerId, Key)          │    │
              │  │             │  │  + Value               │    │
              │  │  AddEvent_  │  └────────────────────────┘    │
              │  │  PACKED     │                                │
              │  │  GetAlarm   │                                │
              │  │  List_PACKED│                                │
              │  └─────────────┘                                │
              └─────────────────────────────────────────────────┘
```

### 4.2 OAM 错包告警生命周期（典型场景）

```
步骤 1: BMA handler_eth_statistics 采集到 OAM 统计数据
        → oamErrPktCnt > 0 的端口

步骤 2: handler_eth_statistics:check_oam_err_pkt_cnt(data)
        → 解析出 cnt, device_name(Adapter.DeviceLocator), port_id(Port.PortID)
        → 调用 event_mgmt:check_oam_err_pkt_cnt_alarm(cnt, device_name, port_id)

步骤 3: event_mgmt:check_oam_err_pkt_cnt_alarm
        → 生成唯一 key = json.encode({device_name, '', 'Port '..(port_id+1)})
        → assert = (cnt > 0)
        → 查 alarm_states[key]，若 not assert == not alarm_states[key] → return（去重）
        → 否则（告警状态翻转）：

步骤 4: 组装 AddEvent 参数
        → {ComponentName='Port<N>', State='true'/'false',
           EventKeyId='Port.PortOAMErrorPackage',
           MessageArgs=args, SystemId='', ManagerId='',
           ChassisId='', NodeId=''}

步骤 5: 调用 add_event(params)
        → ForeachEventsObjects 获取 Events 对象
        → pcall(event_obj:AddEvent_PACKED(ctx.new(), params):unpack())
        → log:notice('add event successfully, record id [%s]', record_id)

步骤 6: 更新内存态
        → alarm_states[key] = assert

步骤 7: 持久化
        → update_alarm_msg(assert, key, '')
        → assert=true:  insert/update t_network_adapter_reset
        → assert=false: delete from t_network_adapter_reset

步骤 8 (BMC 重启后):
        → event_mgmt:init(reset_db) 调用 query_alarm_msgs()
        → 读出所有 PerId='alarm_msgs' 的 Key
        → 重建 alarm_states = {key1=true, key2=true, ...}
        → 下次 handler 采集触发时，由于 alarm_states 已有记录，不会重复上报
```

### 4.3 SmBios 门控 + CSR 故障告警（pcie_device 侧）

```
步骤 1: pcie_device_app:init_service()
        → sw_event_mgmt = software_event_mgmt.new(bus)
        → sw_event_mgmt:init() 启动 SmBios 监听

步骤 2: register_smbios_signal()
        → 注册三个信号源回调:
          - OnSmBiosPropertiesChanged: SmBios 属性变化
          - OnSmBiosInterfacesAdded: SmBios 对象上树
          - ForeachSmBiosObjects: SmBios 对象已存在
        → 任一触发 → update_smbios_ready_task()

步骤 3: update_smbios_ready_task()
        → 连续 3 次扫描 (间隔 6s) SmBiosStatus == 3
        → smbios_ready = true
        → 遍历 conn_pair_list:
          for each {tc_conn, conn, pai}:
            state = update_state_task(tc_conn, conn)
            generate_tc_conn_csr_failure_event(state, tc_conn, pai)

步骤 4: business_connector 初始化时
        → conn_pair_list[obj.ObjectName] = {tc_conn, conn, pai}
        → 注册 OnConnectorPropertiesChanged 监听 Presence/LoadStatus
        → 延迟 6s 后初始判断一次

步骤 5: Connector 属性变化时
        → update_state_task: 判天池加载异常 + smbios_ready + 标卡不在位
        → generate_tc_conn_csr_failure_event:
          - 查 event 仓是否已有匹配告警 (get_alarm_list_matched)
          - 按 state 决策 assert/deassert
          - cmn.generate_event(EventKeyId, msg_args, state, ComponentName, SubjectType)
```

## 5. 依赖关系

```
event_mgmt 组件
├── mc.singleton              (单例基础设施)
├── mc.class                  (类/继承基础设施)
├── mc.logging                (日志: error/notice/info/debug)
├── mc.context                (MDB 上下文: ctx.new())
├── mc.mdb                    (MDB 对象获取: mdb.get_object)
├── skynet                    (协程: fork_once, sleep)
├── cjson                     (JSON 编解码: encode/decode)
├── infrastructure.event      (底层 event 仓读写: generate_event, get_latest_alarm_list, generate_om_event)
├── mc.debounce.debounce      (光模块防抖: DEBOUNCED_CONT, new, get_debounced_val)
├── mc.orm.object_manage      (获取 MDB bus)
│
├── [network_adapter 侧]
│   ├── network_adapter.client    (Events 对象: ForeachEventsObjects)
│   └── database.local_db         (SQLite: Network_adapterDBDatabaseReset)
│
└── [pcie_device 侧]
    ├── pcie_device.client        (SmBios/Connector: OnSmBiosPropertiesChanged, OnSmBiosInterfacesAdded, ForeachSmBiosObjects, GetSmBiosObjects, OnConnectorPropertiesChanged)
    ├── common                    (cmn.generate_event, cmn.skynet.sleep)
    └── biz_topo.class.business_connector
```

**下游消费者调用链**:
```
network_adapter_app.init()
  └── event_mgmt:init(self.reset_local_db)
        ├── query_alarm_msgs() → 恢复 alarm_states

handler_eth_statistics:check_oam_err_pkt_cnt(data)
  └── event_mgmt:check_oam_err_pkt_cnt_alarm(cnt, dev, port_id)
        ├── add_event(params) → MDB AddEvent_PACKED
        └── update_alarm_msg(assert, key, '') → SQLite

handler_eth:check_oam_lost_link_state(data)
  └── event_mgmt:check_oam_lost_link_state_alarm(state, dev, port_id)
        ├── add_event(params) → MDB AddEvent_PACKED
        └── update_alarm_msg(assert, key, '') → SQLite

pcie_device_app:init_service()
  └── software_event_mgmt.new(bus)
        └── ctor(bus) → 初始化 conn_pair_list/update_event_task_list
  └── software_event_mgmt:init()
        └── register_smbios_signal() → 启动 SmBios 监听

business_connector:add_mgmt()
  └── software_event_mgmt.conn_pair_list[obj] = {tc_conn, conn, pai}
  └── software_event_mgmt:update_conn_tc_csr_failure_event(tc_conn, conn, pai)
        └── OnConnectorPropertiesChanged + 6s delay + update_state_task
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 作用域 | 说明 |
|--------|--------|------|--------|------|
| `DB_PERID` | `'alarm_msgs'` | string | event_mgmt | 持久化告警的 PerId 分区标识，用于 SQLite WHERE 过滤 |
| `TABLE_NAME` | `'t_network_adapter_reset'` | string | event_mgmt | 本地告警持久化表名 |
| `EVENTS_PATH` | `'/bmc/kepler/Systems/1/Events'` | string | infrastructure/event | Events 对象在 MDB 资源树上的路径 |
| `EVENTS_INTF` | `'bmc.kepler.Systems.Events'` | string | infrastructure/event | Events 对象的 MDB 接口全限定名 |
| `RETRY_TIMES` (event) | `10` | number | infrastructure/event | AddEvent_PACKED 失败重试次数，每次间隔 50ms |
| `RETRY_TIMES` (bios) | `2` | number | bios/event | bios 侧 AddEvent 失败重试次数 |
| `SMBIOS_CHECK_COUNT` | `3` | number | software_event_mgmt | SmBios 就绪检测连续成功次数 |
| `DEFAULT_SMBIOS_PATH` | `'/bmc/kepler/Systems/1/SmBios'` | string | software_event_mgmt | SmBios 对象的 MDB 路径 |
| `CONNECTOR_INTF` | `'bmc.kepler.Connector'` | string | software_event_mgmt | 天池 Connector 的 MDB 接口 |
| `CSR_FAILURE_EVENT_COMPONENT` | `'BMC'` | string | software_event_mgmt | CSR 故障告警 ComponentName |
| `CSR_FAILURE_EVENT_KEY_ID` | `'BMC.AccessCSRFailure'` | string | software_event_mgmt | CSR 故障告警 EventKeyId |
| `CSR_FAILURE_EVENT_CODE` | `'0x1A000055'` | string | software_event_mgmt | CSR 故障告警 EventCode |
| `BMC_SUBJECT_TYPE` | `0x1A` | number | software_event_mgmt | BMC 告警主体类型 |
| `CSR_FAILURE_EVENT_ARGS_NUM` | `2` | number | software_event_mgmt | CSR 告警参数期望个数 |
| `DEFAULT_CONT_NUM` | `15` | number | om_event_handler | 光模块告警默认防抖次数（持续型） |
| `DEFAULT_DEBOUNCE_TYPE` | `DEBOUNCED_CONT` | enum | om_event_handler | 默认防抖类型（持续防抖） |
| Hi182x `DEBOUNCE_CONT_NUM` | `3` | number | hi182x_om.lua | Hi182x 光模块偏置电流防抖次数 |
| CI `coverage_threshold` | `80` (增量) | number | ci-repos | 增量覆盖率阈值（coverage.sh） |

> **防抖配置说明**：光模块告警的防抖参数在 `debounce_config/hi182x_om.lua` 和 `debounce_config/npu_om.lua` 中定义，每个告警事件可独立覆盖 `type`（防抖类型）、`cont_num`（防抖次数）、`identify_arg_index`（同 EventCode 下的区分子索引）。

## 7. 已实现创新点

- **JSON 编码的告警指纹**：使用 `cjson.encode({device_name, '', 'Port N'})` 作为告警唯一标识 key，通过字符串哈希比较实现 O(1) 去重判断，避免了每次查询 event 仓带来的 MDB 往返开销。
- **两级去重机制**：内存态 `alarm_states`（快速路径，O(1)）+ event 仓查询 `get_alarm_list_matched`（software_event_mgmt 侧，全量匹配修复不一致），在性能和准确性间取得平衡。
- **重启继承告警状态**：`init()` 阶段从 SQLite `t_network_adapter_reset` 恢复所有已持久化告警 key，开机后自动继承断电前告警上下文，无需等待 BMA 全量采集即可重建告警状态。
- **SmBios 门控防误报**：CSR 故障告警依赖 SmBios 就绪（连续 3 次扫描 SmBiosStatus==3，间隔 6s 总计 18s），避免 BMC 启动初期数据未就绪时产生误告警；同时监听属性变化和对象上树双信号源。
- **可配置防抖状态机**（om_event_handler）：支持持续防抖（DEBOUNCED_CONT）和可配次数参数，支持同一 EventCode 下通过 `identify_arg_index` 区分多实例告警（如 8 通道 TxPower/TxBias/RxPower），消除告警时智能复用上次触发时的 MessageArgs。
- **固定字段数自动探测**（format_event_list）：MDB 返回的 EventList 为扁平 `{Key,Value}` 数组，算法通过检测首个 Key 的重复出现自动计算每条告警的字段数，无需接口文档约定字段数。

## 8. 设计局限与改进方向

- **跨组件代码重复**：`infrastructure/event.lua` 在 `network_adapter`、`general_hardware`、`bios`、`pcie_device` 中存在高度相似的副本（Event 对象查找、重试逻辑、format_event_list），差异仅在 `client` 引用和日志前缀。应抽取为共享的 `event.lualib` 基础库，通过依赖注入 client 解耦。
- **源码未形成独立组件**：`event_mgmt/` 目录为空的 git submodule，实际实现分散在 `network_adapter/src/lualib/event/` 和 `pcie_device/src/lualib/`。建议将核心逻辑（OAM 告警管理、CSR 告警管理）抽取为真正的独立组件，建立 MDS 模型和独立 CI。
- **缺少 MDS 模型定义**：无 `model.json` 和 `mdb_interface/` 定义，无法利用 MDS 工具链生成类型安全的 client/server 端代码。
- **alarm_states 无淘汰机制**：内存表只增不减，长期运行中若告警 key 持续变化（如动态设备名），内存会缓慢膨胀。建议增加 LRU 淘汰策略或基于 event 仓定期同步清理僵尸条目。
- **硬编码告警规则**：`check_oam_err_pkt_cnt_alarm` 和 `check_oam_lost_link_state_alarm` 的参数结构和 EventKeyId 均硬编码，新增告警类型需修改核心模块。应重构为配置驱动（类似 om_event_handler 的防抖配置方式）。
- **SmBios 检测无防重入**：`register_smbios_signal` 中多信号源并发可能触发重复的 `update_smbios_ready_task` 执行，无互斥保护，可能导致不必要的告警重复判断。
- **单测覆盖率不足**：`test_event_mgmt.lua` 仅 2 个用例且全部 mock 掉关键逻辑，未测 DB 持久化、init 恢复、边界条件。`test_software_event_mgmt.lua` 虽覆盖率尚可但依赖 `package.loaded` mock，脆弱难维护。建议使用依赖注入替代全局 mock。
- **CI 配置为转发壳**：所有构建/测试/覆盖率脚本均委托给 `.common_scripts/`，无组件级自定义逻辑，`it=false` 表示无集成测试覆盖。
