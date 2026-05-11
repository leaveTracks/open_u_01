---
component: rack_mgmt
layer: mds_framework
category: 机柜管理
deps: [mc.class, mc.logging, mc.mc_admin, mc.orm.object_manage, rack_mgmt.service, skynet, skynet.manager]
consumed_by: [bmc_network, maca]
primary_lang: [lua]
---

# rack_mgmt -- rack 机柜节点管理组件

## 1. 职责概述

**rack_mgmt** 是 openUBMC 机柜（rack）产品的管理组件，负责机柜内节点的全生命周期管理，具体包括以下四项核心职责：

- **节点 U 位管理**：根据柜内交换机的 LLDP 报文及交换机节点配置，将交换机端口映射到机柜物理槽位（U 位），并写入资源树的 NodeLocation。
- **交换机信息管理**：根据 LLDP 报文中解析的交换机信息（Ports），将其更新到资源树对应的 SwitchInfo 资源。
- **节点心跳管理**：接收 iRM 上报的节点心跳，维护心跳状态（Normal / Lost），支持基于内网 IP 匹配和 ping 双重确认的丢失判定。
- **节点网络管理**：心跳丢失或端口 link 状态变更时，执行网口切换策略（通知 bmc_network 切换至下一个可用网口）。

与 `bmc_network` 的分工边界：`bmc_network` 提供 LLDP 解析、内网网口组管理、交换机信息查询等网络通用能力；`rack_mgmt` 负责使用交换机信息解析槽位、心跳管理、以及因心跳/link 状态驱动的网口切换等 rack 产品特性。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| HeartBeat | 提供 | MDB/D-Bus | 资源树心跳对象，暴露 Name 和 Status 属性；路径 `/bmc/kepler/Managers/:ManagerId/HeartBeat/${Id}` |
| config | 导出 | Lua Module | `E:\openUBMC2\rack_mgmt\src\lualib\rack_config.lua`，交换机端口-Slot 映射表 |
| rack_service | 导出 | Lua Module | `E:\openUBMC2\rack_mgmt\src\lualib\rack_service.lua`，服务类定义 |

## 3. 内部模块

E:\openUBMC2\rack_mgmt\src\lualib\
    ├── rack_config.lua  # [lua] 交换机端口到槽位映射配置表
    └── rack_service.lua  # [lua] 机柜管理服务类（继承基类）

E:\openUBMC2\rack_mgmt\src\service\
    └── main.lua  # [lua] skynet 入口，注册 `.rack_mgmt` 服务并启动 debug console


### rack_config.lua
- `config.LLDP_INFO` / `config.NODE_LOC`：MDB 接口路径与资源树路径常量 (:1-27)
- `config.SWITCH_DESC`：SysDesc 到交换机内部名称的映射（支持 HUAWEI DX111 / 8850-64CQ-EI / DX511 / CE9860-4C-EI / DX112）(:25-31)
- `config.SWITCH_SUFFIX`：各型号交换机端口后缀到物理 Slot 的映射表（约 450 行配置数据）(:48-477)
- **设计意图**：将交换机 LLDP 端口信息转换为机柜物理 U 位，新增交换机型号需扩展此配置表。

### rack_service.lua
- `rack_service:start_orm_management()` :28 -- 初始化 ORM 对象管理器，绑定内存数据库
- `rack_service:init()` :33 -- 服务初始化入口：调用父类 init、校验依赖、启动 ORM
- `rack_service:exit()` :41 -- 服务退出清理（当前为空实现）
- **设计意图**：作为 rack 管理服务的主类，继承自 `rack_mgmt.service`（代码生成基类），负责服务生命周期和 ORM 管理。

### main.lua
- `app_cmd.exit()` :20 -- 延迟退出钩子，调用 app:exit() 后执行 skynet.exit()
- **设计意图**：skynet 启动入口，注册唯一服务、加载 rack_service、设置 lua 消息分发，并启动 debug console（端口 40044）。

## 4. 数据流

### 4.1 U 位与交换机信息管理

```
柜内/外交换机 → LLDP报文 → bmc_network(解析) → 资源树(LLDPInfo by Mac)
       → rack_mgmt(signal Added/Changed)
       → 查 rack_config 做 SysDesc→PortSuffix→Slot 映射
       → 写回资源树 NodeLocation / SwitchInfo
```

- 柜内交换机的 LLDP 用于更新节点 U 位；柜外交换机的 LLDP 仅做映射，失败则丢弃。
- 映射成功后再结合 bmc_network 的交换机端口信息，生成完整的 SwitchInfo。

### 4.2 心跳与网口管理

```
iRM → 心跳Redfish请求 → rack_mgmt
  ├─ ClientIP 匹配内网 → 更新心跳时间戳
  └─ ClientIP 不匹配
       ├─ 心跳时间戳 > 30s 且 ping 不通 → 心跳置 Lost → 通知 bmc_network 切换网口
       └─ ping 通 → 更新心跳时间戳
```

- 心跳丢失判定采用「时间戳过期 + ping 不通」双重确认，避免误判。
- 网口切换最多尝试 2 次，通过 bmc_network 提供的切换接口执行。
- 内网监控线程独立运行，link 状态变更时也会触发网口切换。

## 5. 依赖关系

```
← mc.class                (类系统)
← mc.logging              (日志)
← mc.mc_admin             (依赖校验)
← mc.orm.object_manage    (ORM对象管理)
← rack_mgmt.service       (代码生成基类)
← skynet                  (Actor框架)
← skynet.manager          (skynet服务管理)
```
**下游消费者**：
- `bmc_network`：接收 rack_mgmt 的网口切换请求；向 rack_mgmt 提供 LLDP 解析结果
- `maca`（MACA 通信框架）：承载 rack_mgmt 与外部的 D-Bus 通信
- 资源协作接口（资源树）：接收 rack_mgmt 写入的 HeartBeat / NodeLocation / SwitchInfo

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| MODULE_NAME | `rack_mgmt` | string | 模块标识名，定义于 `dist/config.cfg` |
| logger | `/var/log/framework/rack_mgmt.log` | path | 日志文件路径 |
| logpath | `/var/log/framework` | path | 日志目录 |
| config:set_start | `rack_mgmt/service/main` | path | skynet 启动入口 |

> 备注：心跳超时（30s）、最大重试次数（2 次）等运行时参数当前硬编码在业务逻辑中，未暴露为可配置项。

## 7. 已实现创新点

- **多型号交换机自适应映射**：内置 HUAWEI DX111、HUAWEI 8850-64CQ-EI、DX511、CE9860-4C-EI、DX112 五种交换机的端口-槽位映射表，支持同一机柜内混合部署不同型号交换机。
- **双重确认心跳丢失机制**：不单纯依赖心跳超时，在判定丢失前增加 ping 探测，有效降低因内网瞬断导致的误判，避免不必要的网口切换。
- **基于 LLDP 的自拓扑发现**：无需人工配置节点 U 位，通过解析 LLDP 报文的 SysDesc + PortSuffix 自动推断节点物理位置。
- **独立的内网监控线程**：持续监控内网 link 状态，与心跳管理解耦，两类事件均可独立触发网口切换。

## 8. 设计局限与改进方向

- **交换机配置硬编码**：新增交换机型号需在 `rack_config.lua` 中手动添加映射数据（~450 行），可考虑改为配置文件驱动或从资源树动态加载。
- **运行参数不可调**：心跳超时（30s）、最大切换次数（2 次）、ping 间隔等参数硬编码，建议抽离为可热更新的配置项。
- **与 bmc_network 的耦合**：网口切换的触发条件和执行逻辑分散在两个组件之间，职责边界可进一步显式化（如通过 MDS 事件接口解耦）。
- **心跳恢复路径不完整**：当前仅实现了 Normal → Lost 的单向状态转换，缺少从 Lost 回到 Normal 的显式恢复逻辑和事件通知。
- **缺少单元测试覆盖**：`test/unit/` 目录存在但内容为空，核心映射逻辑和心跳状态机缺乏自动化验证。
