---
component: hica
layer: mds_framework
category: 基础设施
deps: [mc.logging, skynet, mc.class, mc.service_app_base, mc.client_app_base, mc.error, persistence, sd_bus, cjson, utils.core]
consumed_by: [alarm, bmc_core, energy, bmc_network, firmware_mgmt, sensor, event, frudata, hwproxy, hwdiscovery, host_agent, ipmi_core, bmc_upgrade, bmc_soc, thermal_mgmt, chassis, storage, compute, bios, pcie_device, network_adapter, general_hardware, ddns, remote_console, oms, nsm, cooling, power_strategy, event_policy, rmcpd, product_mgmt, bmc_health, bmc_time, libsoc_adapter, manufacture]
primary_lang: [lua, python]
---

# hica -- 子系统配置仓与进程拉起入口

## 1. 职责概述

hica 是 openUBMC 的**配置聚合与子系统进程管理**组件。其核心职责有两点：

1. **子系统配置模板仓**：为每个子系统（bmc_core、alarm、energy 等）提供 skynet 配置文件（`config.cfg`）、沙箱配置文件（`secbox.cfg`）及服务入口代码（`service/main.lua`）的标准模板。实际的子系统级配置和 systemd 服务文件存放于 manifest 仓库，hica 提供模板骨架和构建打包脚本。
2. **系统控制代理（syssdm）**：内置 `apps/syssdm` 子应用，提供基于 D-Bus 信号的**系统上下电控制**（`IFPowerCtrl`）和**固件升级控制**（`IFUpgradeCtrl`）两类命令路由，采用 strategy 模式实现发起端（sender）与执行端（replier）的双向实时命令传递。

hica 自身运行时仅做三件事：设置日志模块名、配置 glibc 内存回收参数、拉起 `sd_bus` D-Bus 服务线程。组件本身不承载业务逻辑，属于纯框架层基础设施。

## 2. 对外接口

hica 本体（`src/service/main.lua`）不对外暴露业务接口，仅启动 `sd_bus` 全局单例服务。其子应用 syssdm 提供以下 D-Bus 接口：

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `PowerCtrl` | initiator -> executor | D-Bus signal (iiii) | 系统上下电控制：支持 On/ForceOff/GracefulRestart/NMI/PowerCycle 等 12 种操作 |
| `UpgradePrepare` | initiator -> executor | D-Bus signal (is) | 固件升级准备阶段：传递系统ID和固件类型 |
| `UpgradePrepareReply` | executor -> initiator | D-Bus signal (isi) | 升级准备结果回复 |
| `UpgradeProcess` | initiator -> executor | D-Bus signal (iss) | 固件升级执行阶段：传递文件路径 |
| `UpgradeProcessReply` | executor -> initiator | D-Bus signal (isi) | 升级执行结果回复 |
| `UpgradeStatusReply` | executor -> initiator | D-Bus signal (isiis) | 升级状态上报：含进度百分比(0-100)和结果描述 |
| `UpgradeFinish` | initiator -> executor | D-Bus signal (is) | 固件升级结束通知 |
| `UpgradeFinishReply` | executor -> initiator | D-Bus signal (isi) | 升级结束结果回复 |

## 3. 内部模块

```
E:\openUBMC2\hica\
├── src/service/main.lua              # [lua] hica 主入口：日志初始化 + sd_bus 拉起
├── build/customization.py            # [python] 构建后处理钩子（当前为空壳，实际裁剪逻辑在 manifest 仓库）
├── dist/
│   ├── config.cfg                    # [cfg] skynet 运行配置：线程数、日志路径、数据库路径等
│   └── permissions.ini              # [cfg] 沙箱文件权限模板
└── apps/syssdm/                      # [lua] 系统控制代理子应用
    ├── src/service/main.lua          # syssdm 服务入口：注册 skynet 服务名 "syssdm"
    ├── src/lualib/syssdm_app.lua     # 应用主类：封装 PowerCtrl/UpgradePrepare 等 8 个方法
    ├── src/lualib/cmd_service/
    │   ├── command.lua               # 抽象命令基类（ccommand）：定义 set_args/send 虚接口
    │   ├── realtime_command.lua      # 实时命令策略（crealtime_command）：通过 D-Bus signal 发送命令
    │   └── router.lua                # 命令路由器：csender(发起端)/creplier(回复端) 两角色
    ├── proto/                        # proto 定义：interface.proto / database.proto / types/
    └── gen/syssdm/                   # 代码生成输出：service.lua / client.lua / datas.lua / db.lua
```

### 3.1 主入口 (`src/service/main.lua`)

仅 21 行，是 hica 进程的启动入口。流程为：
- 从环境变量读取 `MODULE_NAME` 设置日志模块名
- 调用 `skynet.uniqueservice('sd_bus')` 拉起 D-Bus IO 线程（全局唯一）

该入口是子系统模板的基础形态，各子系统在 manifest 中的 `service/main.lua` 会在此基础上扩展：添加内存管理配置（mallopt）、沙箱 D-Bus 环境变量、以及 `launch_control.launch_components()` 调用。

### 3.2 syssdm 子应用 (`apps/syssdm/`)

**设计模式**：采用 **Strategy 模式** + **Sender/Replier 角色分离**：
- `ccommand`（抽象策略）：定义 `set_args()` 和 `send_command()` 虚接口
- `crealtime_command`（具体策略）：通过 `sd_bus:signal()` 发送 D-Bus 信号
- `csender`：组合策略对象，封装各类控制命令的参数组装（如 `power_ctrl` 组装 iiii 签名）
- `creplier`：组合策略对象，封装各类回复命令的参数组装

`syssdm_app.lua` 对外暴露 8 个方法：`PowerCtrl`、`UpgradePrepare`、`UpgradePrepareReply`、`UpgradeProcess`、`UpgradeProcessReply`、`UpgradeStatusReply`、`UpgradeFinish`、`UpgradeFinishReply`。每个方法按需创建 `crealtime_command` 策略和对应路由器实例，完成一次 D-Bus 信号发送。

**数据库**：内存数据库（`:memory:`）中有两张表：
- `t_syscmd_agent`：记录当前系统升级状态（UpgradeIdle/Preparing/Inprogress/Completed 等 6 种状态）
- `t_sysconf_agent`：记录配置操作状态和证书路径

## 4. 数据流

```
[systemd] --ExecStart--> [skynet 进程] --config.cfg--> hica/service/main.lua
                                                           │
                                                           ├── log:set_log_module_name()
                                                           └── skynet.uniqueservice('sd_bus')
                                                                  │
                                                           [D-Bus 消息总线就绪]
                                                                  │
                                          ┌───────────────────────┴───────────────────────┐
                                          │                                               │
                                   [子系统 A 的 main.lua]                      [子系统 B 的 main.lua]
                                          │                                               │
                                   launch_control.launch_components()          launch_control.launch_components()
                                          │                                               │
                                   [组件 1..N 依次启动]                         [组件 1..N 依次启动]

syssdm 命令流（以 PowerCtrl 为例）：
[调用方] --> syssdm_app:PowerCtrl() --> csender:power_ctrl() --> crealtime_command:set_args()
                                                                    │
                                                              bus:signal(path, iface, 'PowerCtrlSignal', 'iiii', args...)
                                                                    │
                                                              [D-Bus 消息总线]
                                                                    │
                                                              [执行端监听回调]
```

hica 本身不定义数据流，它负责提供进程拉起的骨架。syssdm 子应用的数据流为"调用方 -> 策略对象 -> D-Bus 信号 -> 执行方"的单向实时命令通道。

## 5. 依赖关系

```
mc.logging ──> hica (日志输出)
skynet ──> hica (进程框架 + uniqueservice)
mc.class ──> syssdm (类继承体系)
sd_bus ──> syssdm (D-Bus 信号发送)
cjson ──> syssdm (命令参数序列化)
persistence ──> syssdm (数据持久化)
hica ──> [所有子系统组件] (提供配置模板和启动入口)
hica ──> [manifest 仓库] (实际 subsystem 配置的部署目标)
```

- **上游**：`mc.logging`（日志）、`skynet`（进程框架）、`sd_bus`（D-Bus）、`persistence`（持久化）、`mc.class`（类系统）
- **下游消费者**：所有通过 hica 模板配置拉起的子系统组件，涵盖 bmc_core、alarm、energy 三大子系统下的 30+ 组件（详见 frontmatter `consumed_by`）

## 6. 配置项

hica 本体 `dist/config.cfg` 中的关键配置：

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `thread` | 4 | int | skynet 工作线程数 |
| `MODULE_NAME` | `"hica"` | string | 日志模块名标识 |
| `logger` | `/var/log/framework/hica.log` | path | 日志输出文件路径 |
| `logpath` | `/var/log/framework` | path | 日志目录 |
| `COMPUTE_DB` | `/data/opt/bmc/compute_database.db` | path | 计算子系统数据库路径 |
| `HWMON_DB` | `/data/opt/bmc/hwmon.db` | path | 硬件监控数据库路径 |
| `PCIE_DEVICE_DB` | `/data/opt/bmc/pcie_device.db` | path | PCIe 设备数据库路径 |
| `POWERMGMT_DB` | `/data/opt/bmc/power_mgmt.db` | path | 电源管理数据库路径 |
| `ipmi_db` | `/data/opt/bmc/ipmi.db` | path | IPMI 数据库路径 |
| `SMBIOS` | `/opt/bmc/prototype/BIOS_FileName` | path | SMBIOS 文件名路径 |

子系统模板中的沙箱配置（`secbox.cfg`）关键项：

| 配置项 | 说明 |
|--------|------|
| `dir_com` | 目录访问权限映射（格式：`/系统目录,/映射目录,权限`），控制沙箱内进程的文件系统可见性 |
| `cap_enable` | 能力集开关（0/1），控制是否给沙箱子进程继承 Linux capabilities |
| `capabilities` | 能力集列表（逗号分隔），仅在 `cap_enable=1` 时生效 |
| `log_path` | 沙箱日志路径，建议格式 `/var/log/<用户名>` |

## 7. 已实现创新点

- **配置仓与代码仓分离**：hica 仅存放配置模板和入口骨架代码，实际子系统级配置（`config.cfg`、`secbox.cfg`、`service/main.lua`）及 systemd 服务文件均置于 manifest 仓库。新增子系统组件只需在 manifest 中按模板创建对应目录，无需修改 hica 本体。
- **strategy 模式的命令路由**：syssdm 将命令发送策略抽象为 `ccommand` 接口，`crealtime_command` 作为 D-Bus signal 的具体实现，未来可扩展其他传输方式（如共享内存、socket）而无需修改上层 sender/replier 逻辑。
- **沙箱能力集继承机制**：通过 `secbox.cfg` 中的 `cap_enable` + `capabilities` 配置，实现 Linux capabilities 从父进程到子进程的受控继承，避免沙箱剥离所有权限导致业务功能异常。
- **glibc 内存管理配置**：子系统入口模板内置 `mallopt(M_ARENA_MAX, 1)` 和 `mallopt(M_TRIM_THRESHOLD, 4K)` 配置，配合 5 分钟周期的 `malloc_trim(0)` 调用，控制长期运行进程的内存增长。

## 8. 设计局限与改进方向

- **syssdm 命令调用为瞬态**：当前 syssdm 通过 D-Bus signal 发送命令后立即返回，没有超时等待和结果回传机制。调用方无法感知执行方是否在线、命令是否被处理。建议引入 D-Bus method call 替代 signal，或增加 reply 超时与重试逻辑。
- **hica 本体过于精简**：`src/service/main.lua` 仅 21 行，唯一的运行时行为是拉起 `sd_bus`，而 manifest 中子系统入口模板的功能（内存管理、沙箱 env、launch_control）却不在本仓库内可见。建议将通用启动逻辑（如 mallopt 配置、D-Bus env 设置）抽取为公共模块并纳入 hica 管理。
- **syssdm 数据库仅用内存模式**：当前 `syssdm_service` 初始化时使用 `:memory:` 数据库，进程重启后升级状态和配置状态全部丢失。若需支持升级断点续传，应启用持久化。
- **单例 sd_bus 的耦合风险**：所有子系统共享一个全局 `sd_bus` 单例，若 D-Bus 线程异常退出，所有子系统均受影响，缺乏故障隔离。
- **permissions.ini 为空模板**：`dist/permissions.ini` 仅包含注释说明而无实际权限条目，说明沙箱文件权限的配置职责分散在各子系统各自的 manifest 配置中，缺少集中校验机制。
