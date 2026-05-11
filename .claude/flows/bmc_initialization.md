---
flow: bmc_initialization
layer: system
category: boot-sequence
deps:
  - manifest
  - hica
  - mdb_interface
  - dep-rules.json
oneliner: openUBMC BMC 固件从上电到就绪的完整初始化流程，涵盖 bootloader、内核、MDS 框架、子系统服务逐级启动及健康监控全链路。
---

# BMC 初始化流程

## 1. 触发入口

BMC 初始化由以下事件触发：

| 入口编号 | 触发条件 | 来源 | 影响范围 |
|----------|----------|------|----------|
| `T0` | 服务器整机 AC 上电 | PSU 供电 → BMC SoC 上电 | 冷启动，所有状态丢失 |
| `T1` | BMC 硬件复位 | 看门狗超时 / 复位按键 | 热复位，BMC 状态可能部分保留 |
| `T2` | BMC 固件升级后自动重启 | firmware_mgmt 组件触发 | 软件复位，由升级流程控制 |
| `T3` | 运行态异常后 systemd 重启 | mc_control.json 恢复策略 | 单 subsystem 进程重启或整系统重启 |

入口文件位置：
- 开发环境初始化脚本：`manifest/init.py:1-406` -- 开发环境搭建入口，非运行时入口
- GPP 包中的 bootloader：`Hi1711_boot_4096.bin` / `Hi1711_boot_pmode.bin`，由 `manifest/build/product/BMC/openUBMC/manifest.yml:93-108` 打包
- rootfs 镜像：`rootfs_BMC.img`，由 `manifest/build/product/BMC/openUBMC/manifest.yml:81` 定义

## 2. 分阶段步骤

### 阶段一：BMC SoC Boot ROM (Hi1711)

**目标**：SoC 最小初始化，加载一级 bootloader。

1. Hi1711 BMC SoC 上电，执行片内 Boot ROM 固化的启动代码。
2. 根据启动引脚（strap pin）选择从 NOR Flash / eMMC 读取二级 bootloader。
3. 验证二级 bootloader 的签名（安全启动链的信任根），校验通过后跳转。
4. 二级 bootloader（ATF + U-Boot）初始化 DDR、时钟、外设控制器。

**产物**：DDR 可用，设备树挂载。

**关键文件**：
- Hi1711_boot_4096.bin -- 4096 位密钥签名的启动镜像（release 构建，manifest.yml:101-102）
- Hi1711_boot_pmode.bin -- 保护模式启动镜像（manifest.yml:105-106）
- debug 构建对应 `*_debug.bin` 变体（manifest.yml:93-99）

### 阶段二：Linux 内核启动

**目标**：内核加载、根文件系统挂载、systemd 初始化。

1. U-Boot 解压并加载 Linux 内核（uImage）到内存，传递设备树（DTB）和内核命令行参数。
2. 内核初始化核心子系统：调度器、内存管理、中断控制器、设备驱动模型。
3. 挂载初始 ramdisk（如配置），执行 initrd 中的 pre-init 脚本。
4. 挂载真实根文件系统（eMMC 上的 ext4/UBIFS 分区）并执行 pivot_root。
5. 内核启动 PID 1：systemd。

**涉及分区**：
- mmcblk0p8 -- permanent persistence 分区，`framework config.cfg:34`
- 数据分区 -- `/data/` 下的 trust / backup / opt 子分区

**产物**：Linux 内核完成初始化，systemd 接管服务管理。

### 阶段三：systemd 服务框架启动

**目标**：systemd 按依赖关系逐级启动 openUBMC 子系统服务。

systemd 服务依赖链如下（箭头表示 `After=` 关系，`=>` 表示 `Requires=` 强依赖）：

```
dbus.service ─────────────────────────────────────────────────────────────┐
    │                                                                      │
    ├──=> framework.service ────────────────────────────────────────────┐  │
    │      │  (ExecStartPre: destroy_shared_memory.lua 清理残留共享内存) │  │
    │      │  (ExecStart: skynet + subsys/framework/config.cfg)         │  │
    │      │  (用户: root, 内存上限: 1024M)                              │  │
    │      │                                                            │  │
    │      ├──=> devmon.service ────────────────────── (delay 1.5s)       │  │
    │      │                                                │            │  │
    │      ├──=> alarm.service ─────── (uptime<100s: 30s)  │            │  │
    │      │                                                │            │  │
    │      │   ┌──=> bmc_core.service ── (uptime<100s:30s)  │            │  │
    │      │   │      │                                       │            │  │
    │      │   │      ├──=> security.service ─ (uptime<100s:30s)         │  │
    │      │   │      │                                       │         │  │
    │      │   │      ├──=> hardware.service ─ (uptime<100s:5s)         │  │
    │      │   │      │      │  (用户: secbox, 沙箱隔离)     │         │  │
    │      │   │      │                                       │         │  │
    │      │   │      ├──=> ras.service ────────              │         │  │
    │      │   │      │      │  (用户: secbox)                │         │  │
    │      │   │      │                                       │         │  │
    │      │   │      ├──=> energy.service ── (uptime<100s:35s)        │  │
    │      │   │      │      │  (用户: secbox)                │         │  │
    │      │   │      │                                       │         │  │
    │      │   │      ├──=> om.service ──────── (uptime<100s:20s)      │  │
    │      │   │      │      │  (用户: secbox)                │         │  │
    │      │   │      │      │                                │         │  │
    │      │   │      │      └──=> interface.service ─ (uptime<100s:15s)│  │
    │      │   │      │             (用户: secbox, CAP_SYS_ADMIN...)   │  │
    │      │   │      │                                                │  │
    │      │   │      └──=> om_priv.service ──── (uptime<100s:10s)     │  │
    │      │   │             (用户: root)                               │  │
    │      │   │                                                        │  │
    │      │   └────────────────────────────────────────────────────────┘  │
    │      │                                                                │
    │      └────────────────────────────────────────────────────────────────┘
    │
    └── (opensource services: nginx/openssh/ntp/lldpd/fluent-bit...)
```

**启动延迟设计意图**：

BMC SoC 冷启动时 eMMC 和各种外设初始化需要时间。通过 `uptime < 100s` 判断冷启动场景，各服务设置不同的 sleep 时间实现错峰启动，避免 IO 风暴和共享内存竞争。

**systemd service 文件位置**：
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/framework.service:1-27`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/bmc_core.service:1-27`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/security.service:1-27`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/hardware.service:1-29`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/om.service:1-29`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/om_priv.service:1-28`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/interface.service:1-32`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/energy.service:1-27`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/ras.service:1-27`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/alarm.service:1-28`
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/devmon.service:1-19`

所有 service 软链接注册于：
- `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/multi-user.target.wants/` -- 13 个 service 符号链接

### 阶段四：MDS 框架初始化 (framework.service)

**目标**：启动 skynet 框架进程，初始化 MDS 资源树、持久化引擎、密码管理、硬件代理等框架组件。

framework.service 由 hica 子系统拉起，使用 skynet 作为 Actor 模型运行时。

**skynet 配置文件**：`manifest/build/product/BMC/openUBMC/rootfs/opt/bmc/apps/hica/subsys/framework/config.cfg:1-48`

**关键配置项**：

| 配置项 | 值 | 说明 |
|--------|-----|------|
| `thread` | 10 | skynet 工作线程数 |
| `dbus_io_thread_count` | 4 | D-Bus IO 线程数 |
| `MODULE_NAME` | framework | 日志模块名 |
| `MDB_WHITE_LIST` | `^i?bmc` | MDB 接口白名单正则 |
| `STARTUP_STATUS_CHECK_WAITING_TIME` | `3 * 60 * 100` (3分钟) | 启动状态检查超时 |
| `HEALTH_STATUS_CHECK_CYCLE` | `60 * 100` (1分钟) | 健康检查周期 |
| `MAX_RESTART_LIMIT` | 2000 | 组件最大重启次数 |

**框架组件启动顺序** (config.cfg:4-12, launch_control.json:19-47)：

```
persistence → soctrl → key_mgmt → maca → hwproxy → hwdiscovery
```

每个组件以 `type: fork` 方式在 skynet 内部分叉启动。

**framework main.lua 启动流程** （`subsys/framework/service/main.lua:19-40`）：

1. 配置日志模块名 (`log:set_log_module_name`)
2. 设置 glibc 内存管理参数 (`M_ARENA_MAX=1`, `M_TRIM_THRESHOLD=4096`)
3. 启动周期性 `malloc_trim`（每 5 分钟一次）
4. 创建 D-Bus IO 线程 (`skynet.uniqueservice('sd_bus')`)
5. 调用 `launch_control.launch_components('framework')` 按 launch_control.json 的 groups 顺序拉起组件

**persistence 组件关键配置**：
- `POWEROFF_PATH` = `/data/trust/persistence/` -- AC 掉电持久化
- `RESET_PATH` = `/opt/bmc/pram/persistence/` -- 热复位持久化
- `PERMANENT_PATH` = `/dev/mmcblk0p8` -- 永久存储分区
- `TEMPORARY_PATH` = `/run/persistence/` -- 运行时临时存储
- `SQLITE3_PATH` = `/usr/sbin/sqlite3` -- SQLite 引擎路径

### 阶段五：子系统服务逐级启动

**目标**：按 dep-rules.json 定义的 Level 等级，逐级启动各子系统业务组件。

启动等级来自 `manifest/dep-rules.json:29-312`：

| Level | 子系统 | systemd 服务 | 组件清单 |
|-------|--------|-------------|----------|
| 1 | framework | framework.service | persistence, soctrl, key_mgmt, maca, hwproxy, hwdiscovery |
| 1 | framework | devmon.service | devmon (设备驱动管理) |
| 2 | bmc_core | bmc_core.service | bmc_time, firmware_mgmt, bmc_upgrade, fructrl, bmc_network, bmc_health, ipmi_core, bmc_soc, manufacture (延迟20秒) |
| 3 | security | security.service | certificate, capability_proxy, iam, spdm |
| 4 | hardware | hardware.service | general_hardware, network_adapter, mctpd, lsw, storage, chassis |
| 4 | energy | energy.service | thermal_mgmt, power_mgmt |
| 4 | ras | ras.service | bios, pcie_device, compute |
| 4 | (alarm) | alarm.service | sensor, event, host_agent, frudata |
| 4 | om | om_priv.service | nsm, ums, oms, observability |
| 4 | om | om.service | ddns, remote_console, rmcpd, event_policy, product_mgmt, usb_entry, account, vnc_proxy |
| 5 | interface | interface.service | redfish, web_backend, dcmid |
| 6 | product_extension | (厂商定制) | hpc_mgmt, ascend_feature_patch, kunpeng_feature_patch |
| 7 | customer_extension | (客户定制) | Alibaba/Baidu/ByteDance/CMCC/CTCC/CUCC/Kwai/JD/Meituan/Tencent |

**launch_control.json 关键配置**（`manifest/build/product/BMC/openUBMC/rootfs/opt/bmc/conf/launch_control.json:1-355`）：

- 每个 subsystem 的 `groups` 数组定义组件启动分组
- 组内组件按数组顺序依次启动，前一个启动成功后再启动下一个
- `delay` 配置可对特定 group 设置延迟：`manufacture` 组件在上电 100 秒内延迟 20 秒启动（launch_control.json:98-103）
- 每个 subsystem 配置 `debug_console.port` 用于调试
- `mem_max_kb` 定义 subsystem 进程的最大内存限制

**launch_control 启动机制**（hica README.md:175-178）：

```lua
launch_control.launch_components('bmc_core')
```

- `launch_control.launch_components()` 读取 launch_control.json 中对应 process 的 groups 配置
- 对每个 group 内的 components 按序调用 `skynet.fork()` 启动
- 组件源码通过 `config:include_app()` 声明的路径访问

### 阶段六：启动完成与运行态监控

**目标**：所有子系统组件启动完成后，进入运行态监控循环。

**启动状态检查**（`mc_control.json:2-14`）：

| 配置项 | 值 | 说明 |
|--------|-----|------|
| `startup_check.enabled` | true | 启用启动检查 |
| `startup_check.timeout_mins` | 2 分钟 | 启动超时阈值 |
| `recovery_condition.abnormal_threshold` | 2 次 | 连续异常阈值 |
| `recovery_policy.action` | restart_system | 恢复动作：重启整个系统 |
| `recovery_policy.threshold` | 10 次 | 累计重启上限，超限后停止恢复 |

**运行态监控**（`mc_control.json:15-37`）：

| 检查类型 | interval | 异常阈值 | 恢复动作 |
|----------|----------|----------|----------|
| `health_check` | 每 1 分钟 | 连续 3 次 | restart_process |
| `offline_check` | 检查窗口 10 分钟 | 5 次 | restart_system (累计 3 次) |

**优雅复位配置**（`mc_control.json:38-43`）：

- 进程停止超时：120 秒
- 超时后 systemd 发送 SIGKILL 强制终止

## 3. 关键状态机

### 3.1 BMC 全局启动状态机

```
                 ┌──────────┐
    AC 上电 ────>│  OFF     │
                 └────┬─────┘
                      │ Hi1711 Boot ROM
                      v
                 ┌──────────┐
                 │ BOOT_ROM │ (安全启动链验证)
                 └────┬─────┘
                      │ ATF + U-Boot
                      v
                 ┌──────────┐
                 │  KERNEL  │ (Linux 内核启动, ~10-30s)
                 └────┬─────┘
                      │ systemd
                      v
                 ┌──────────┐
        ┌───────>│ STARTING │ (systemd 服务逐级启动, ~30-120s)
        │        └────┬─────┘
        │             │ 所有 subsystem 就绪
        │             v
        │        ┌──────────┐
        │        │  READY   │ (BMC 对外服务可用)
        │        └────┬─────┘
        │             │ 异常检测
        │             v
        │        ┌──────────┐
        │        │ DEGRADED │ (部分组件异常，系统降级)
        │        └────┬─────┘
        │             │ recovery_policy 触发
        │             │ (restart_process / restart_system)
        └─────────────┘
```

### 3.2 依赖子系统状态机

每个 subsystem 进程在 skynet 内的状态：

```
config.cfg 加载 ──> skynet.start() ──> launch_components()
                                            │
              ┌─────────────────────────────┘
              v
         ┌─────────┐    全部成功     ┌──────────┐
         │ LOADING │──────────────> │  ACTIVE  │
         └────┬────┘                └─────┬────┘
              │ 单个组件失败               │ health_check 异常
              v                           v
         ┌─────────┐                ┌──────────┐
         │  ERROR  │                │ UNHEALTHY│──> restart_process
         └─────────┘                └──────────┘
```

### 3.3 D-Bus 会话建立状态机

```
skynet.uniqueservice('sd_bus')
        │
        v
  ┌──────────────┐
  │ DBUS_INIT    │ 读取 /dev/shm/dbus/.dbus 环境文件
  └──────┬───────┘
         │ DBUS_SESSION_BUS_ADDRESS 可用
         v
  ┌──────────────┐
  │ DBUS_CONNECT │ 连接 D-Bus 守护进程
  └──────┬───────┘
         │
         v
  ┌──────────────┐
  │ DBUS_READY   │ IO 线程就绪，等待 RPC 请求
  └──────────────┘
```

## 4. 异常路径

### 4.1 启动超时异常

| 异常场景 | 检测机制 | 恢复策略 | 涉及配置 |
|----------|----------|----------|----------|
| framework.service 启动失败 | ExecStartPre 失败 (destroy_shared_memory) | systemd Restart=always, RestartSec=2s | framework.service:10-11 |
| 子组件 fork 失败 | launch_control 返回 error | skynet 内部重试 MAX_RESTART_LIMIT(2000) 次 | framework config.cfg:42 |
| 启动后 2 分钟内未就绪 | startup_check 超时 | 累计 abnormal_threshold=2 → restart_system，上限 10 次 | mc_control.json:4-14 |
| 冷启动时外设未就绪 | uptime < 100s 判断 | 各 service 按不同延时错峰启动 (5s~35s) | 各 .service:ExecStartPre |

### 4.2 依赖缺失异常

系统通过 dep-rules.json 的 Allowed/UnAllowed 规则在构建时校验依赖合法性。运行时依赖缺失的处理：

| 场景 | 表现 | 恢复 |
|------|------|------|
| framework 未就绪时 bmc_core 启动 | systemd After=framework.service 保证不启动 | systemd 等待 |
| dbus.service 不可用 | 所有 service 的 Requires=dbus.service 阻止启动 | systemd 自动启动 dbus |
| 共享内存残留 | framework.service 的 ExecStartPre 调用 destroy_shared_memory.lua 清理 | framework.service:17 |
| sandbox (secbox) 启动失败 | 硬件/OM 等 subsystem 无法隔离运行 | systemd 重试 |

### 4.3 运行态降级

| 异常场景 | 触发条件 | 动作 | 影响 |
|----------|----------|------|------|
| health_check 连续 3 次异常 | 1 分钟周期检查 | restart_process | 单 subsystem 重启，其他不受影响 |
| offline_check 5 次异常 | 10 分钟时间窗口内 | restart_system | 整系统重启 |
| restart_system 累计超 3 次 | offline_check 恢复策略阈值 | 停止自动恢复，需人工介入 | BMC 进入 UNRECOVERABLE 状态 |

## 5. 涉及文件位置

### 5.1 bootloader / 内核 / rootfs

| 文件 | 行号 | 用途 |
|------|------|------|
| `manifest/build/product/BMC/openUBMC/manifest.yml` | 93-108 | 定义 bootloader 镜像（Hi1711_boot_4096.bin / Hi1711_boot_pmode.bin）及 debug/release 变体 |
| `manifest/build/product/BMC/openUBMC/manifest.yml` | 81 | rootfs 镜像文件 rootfs_BMC.img |
| `manifest/build/product/BMC/openUBMC/archive.ini` | 1-13 | 制品归档元数据（产品型号与名称） |
| `manifest/build/product/BMC/openUBMC/version.xml` | 1-33 | 固件包版本元数据（版本号/升级策略/生效模式） |
| `manifest/build/product/BMC/openUBMC/update_ext4.cfg` | 1-35 | 升级配置文件（ProductID/BoardID/ComponentID） |
| `manifest/build/version.yml` | 1-2 | 每日构建版本号标记 |

### 5.2 systemd 服务文件

| 文件 | 行号 | 说明 |
|------|------|------|
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/framework.service` | 1-27 | Level 1，依赖 dbus |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/devmon.service` | 1-19 | Level 1，设备驱动管理 |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/bmc_core.service` | 1-27 | Level 2，依赖 framework |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/security.service` | 1-27 | Level 3，依赖 framework |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/hardware.service` | 1-29 | Level 4，沙箱隔离用户 secbox |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/energy.service` | 1-27 | Level 4 |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/ras.service` | 1-27 | Level 4 |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/alarm.service` | 1-28 | Level 4 |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/om.service` | 1-29 | Level 4 |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/om_priv.service` | 1-28 | Level 4 |
| `manifest/build/product/BMC/openUBMC/rootfs/etc/systemd/system/interface.service` | 1-32 | Level 5，依赖 om.service |

### 5.3 skynet 配置与服务入口

| 文件 | 行号 | 说明 |
|------|------|------|
| `rootfs/opt/bmc/apps/hica/subsys/framework/config.cfg` | 1-48 | 框架 skynet 配置（线程数/MDB 白名单/持久化路径） |
| `rootfs/opt/bmc/apps/hica/subsys/framework/service/main.lua` | 19-40 | 框架入口：D-Bus 初始化 + launch_components |
| `rootfs/opt/bmc/apps/hica/subsys/bmc_core/config.cfg` | 1-57 | bmc_core 配置（升级密钥/网络/时间/日志路径） |
| `rootfs/opt/bmc/apps/hica/subsys/bmc_core/service/main.lua` | (同 pattern) | bmc_core 入口 |
| `hica/src/service/main.lua` | 14-22 | 通用 subsystem 入口模板 |

### 5.4 启动控制与监控

| 文件 | 行号 | 说明 |
|------|------|------|
| `rootfs/opt/bmc/conf/launch_control.json` | 1-355 | 组件启动顺序定义（groups/component/type/delay） |
| `rootfs/opt/bmc/conf/mc_control.json` | 1-43 | 启动检查 + 健康检查 + 离线检查 + 优雅复位策略 |
| `rootfs/opt/bmc/apps/hica/subsys/framework/config.cfg` | 40-42 | STARTUP_STATUS_CHECK_WAITING_TIME / HEALTH_STATUS_CHECK_CYCLE / MAX_RESTART_LIMIT |

### 5.5 依赖规则

| 文件 | 行号 | 说明 |
|------|------|------|
| `manifest/dep-rules.json` | 29-312 | 子系统分层定义（Level 1-7）及每层 Apps/Libraries/Configurations/Commands |
| `manifest/dep-rules.json` | 315-533 | Allowed 依赖矩阵（SubsystemDeps + IntfDeps + BuildDeps） |
| `manifest/dep-rules.json` | 535-982 | UnAllowed 依赖矩阵（含白名单例外与说明） |

### 5.6 构建定制化

| 文件 | 行号 | 说明 |
|------|------|------|
| `manifest/build/customization/prototype.py` | 33-87 | subsys_startup_components 列表，裁剪冗余 systemd 配置 |
| `manifest/build/customization/prototype.py` | 90-128 | Customization 类：cutout/cust 方法，构建时 rootfs 定制 |
| `manifest/build/customization/default.py` | 30-58 | BaseCustomization 基类 |
| `manifest/build/product/BMC/openUBMC/manifest.yml` | 1-166 | 产品编排清单（SDK/依赖/GPP/wbd_up_files） |

### 5.7 开发环境初始化

| 文件 | 行号 | 说明 |
|------|------|------|
| `manifest/init.py` | 86-406 | WorkPrepare 类：开发环境全自动初始化（apt/pip/conan/qemu/studio） |
| `manifest/dockerfile` | 1-80 | Docker 构建镜像，用于 CI/CD 或开发容器 |
| `manifest/build/conan_index/openubmc/all/conanfile.py` | -- | Conan 全量依赖索引 |
