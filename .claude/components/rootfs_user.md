---
component: rootfs_user
layer: mds_framework
category: configuration
deps: [libmc4lua]
consumed_by: [所有 BMC 服务组件（作为运行时基础环境）]
primary_lang: [shell]
---

# rootfs_user -- iBMC 用户根文件系统（运行时基础环境）

## 1. 职责概述

`rootfs_user` 是 openUBMC 的**配置仓组件**（MDS 类型为 `configuration`），负责提供 iBMC 基于 RTOS 启动和运行所需的完整根文件系统环境。它不是一个运行时服务，而是一组在镜像构建阶段部署到目标系统的 shell 脚本、systemd 服务单元、内核参数配置和目录结构。

核心职责包括：

- **启动初始化**：通过 `rc.sysinit` 脚本完成从内核启动到用户态服务就绪的完整流程，采用 4 阶段并行模型以优化启动性能。
- **分区挂载**：管理数据分区（`/data`）、日志分区（`/var/log`）、可信分区（`/data/trust`）、备份分区（`/data/backup`）及 PRAMDISK 的检测、修复和挂载，支持 ext4/jffs2/cramfs 多种文件系统。
- **驱动加载**：通过 `insmod_drv.sh`（内核模块批量加载）和 `insmod_driver.sh`（BMC 专用驱动）两级脚本加载硬件驱动，支持 i2c_over_localbus、i3c_over_localbus、ddrc、rtos_snapshot、hisport_drv 等驱动。
- **系统配置**：配置内核参数（sysctl）、coredump、主机名、回环网络、内存预留、日志服务（rsyslog/journald）、定时任务（cron/logrotate）和 syslog-ng 证书目录。
- **安全加固**：通过权限清单（`permission.json`/`permissions.ini`）对关键文件和目录设定最小权限；借助 `ld.so.preload` 的 libc 函数 hook 机制实现写保护。
- **双硬件版本支持**：通过 `chipv2_enable` 构建选项在 v1/v2 两套 `rc.sysinit` 和驱动脚本之间切换，适配不同硬件平台。

## 2. 对外接口

本组件为纯配置包，不提供任何 MDB 服务接口。

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| N/A | - | - | 配置仓组件，无运行时接口 |

## 3. 内部模块

```
E:\openUBMC2\rootfs_user\
├── build/
│   ├── customization.py        # [python] 镜像后处理：权限加固、冗余文件清理、busybox setcap
│   └── permission.json         # [json] 关键文件最小权限清单（35 条规则）
├── conanfile.py                # [python] Conan 构建脚本，处理 v1/v2 切换和 Release/Debug 差异
├── CMakeLists.txt               # [cmake] 安装 dist/user_conf/rootfs/ 到目标目录
├── mds/
│   └── service.json            # [json] MDS 组件元数据，定义 chipv2_enable 构建选项
├── dist/
│   ├── permissions.ini         # [ini] 目标系统文件权限规格（f/d/r 三种类型）
│   ├── v1/                     # V1 硬件平台启动脚本
│   │   ├── rc.sysinit          # [shell] 主启动脚本（v1，~750 行，4 阶段并行模型）
│   │   ├── insmod_drv.sh       # [shell] v1 内核驱动批量加载
│   │   └── log_partition_check.sh  # [shell] v1 日志分区校验
│   ├── v2/                     # V2 硬件平台启动脚本
│   │   ├── rc.sysinit          # [shell] 主启动脚本（v2，~700 行，优化 Phase3 额外驱动加载）
│   │   ├── insmod_drv.sh       # [shell] v2 内核驱动批量加载
│   │   └── log_partition_check.sh  # [shell] v2 日志分区校验
│   └── user_conf/rootfs/       # 部署到目标根文件系统的完整目录树
│       ├── data/               # 占位目录（backup、trust）
│       ├── etc/
│       │   ├── rc.d/
│       │   │   ├── rc.sysinit  # -> 构建时从 v1/v2 复制
│       │   │   └── rc.start/   # 组件定制启动项目录
│       │   │       ├── ensure_exist.sh  # [shell] 确保关键目录/文件存在，日志名迁移，权限设置
│       │   │       └── firstboot.sh     # [shell] 首次升级持久化数据清理（散热策略、PCIe地址等）
│       │   ├── ld.so.preload   # [config] libc fopen/fwrite hook，实现写保护白名单机制
│       │   ├── sysctl.conf     # [config] 内核参数持久化配置
│       │   ├── rsyslog.conf    # [config] rsyslog 日志服务配置
│       │   ├── rsyslog_restricted.conf  # [config] 受限 rsyslog（写保护场景）
│       │   ├── prerotate.sh    # [shell] 日志转储前检查（超过 100MB 告警）
│       │   ├── pam.d/sshd      # [config] SSH 服务 PAM 配置
│       │   └── systemd/system/ # systemd 服务单元
│       │       ├── rsyslog.service / rsyslog_restricted.service
│       │       ├── logrotate.service / logrotate.timer
│       │       ├── journal_export.service  # 导出 journalctl 内存日志
│       │       └── multi-user.target.wants/  # 服务软链接
│       └── opt/bmc/
│           ├── rundbus.sh      # [shell] D-Bus 守护进程启动脚本
│           ├── script/
│           │   ├── insmod_driver.sh      # [shell] BMC 专用驱动加载
│           │   ├── allocate_harbor_id.sh # [shell] 分配 Harbor ID（节点间通信）
│           │   ├── partition_migrate.sh  # [shell] V2/V3 分区表迁移
│           │   ├── log_partition_check.sh -> 构建时从 v1/v2 复制
│           │   └── trust_partition_check.sh  # [shell] 可信分区校验
│           ├── trust/
│           │   └── mini_system.json      # [json] 最小系统配置
│           └── web/htdocs/error_page/    # Web 错误页面（404/40x/50x/上传错误等）
└── test/
    ├── unit/
    │   ├── test.lua        # [lua] 单元测试入口（luaunit 框架，空测试套件）
    │   └── test_app.lua    # [lua] 测试用例定义（当前为空）
    └── integration/
        ├── main.lua        # [lua] 集成测试入口（skynet 启动，无实际用例）
        └── test_app.lua    # [lua] 集成测试逻辑（框架就绪，test_run 为空）
```

### 启动流程（rc.sysinit 4 阶段并行模型）

- **Phase 0 -- 串行初始化**：控制台初始化、挂载基础文件系统、创建设备实例。
- **Phase 1 -- 并行初始化**：挂载 tmpfs 和 /opt/bmc、后台启动 insmod_drv.sh，同时 8 个轻量配置任务并行执行（内核模块、主机名、sysctl、网络、内存、coredump 等）。
- **Phase 2 -- 分区挂载与驱动并行**：串行挂载数据分区，并行挂载日志/可信/备份分区，load_driver_script、pramdisk 配置、额外驱动加载均与 insmod_drv.sh 并行。
- **Phase 3 -- 驱动依赖任务**：等待 insmod_drv.sh 完成后加载 rtos_snapshot、hisport_drv 等内核模块。
- **Phase 4 -- 最终任务**：配置设备文件属组，启动 ioconfig，激活 veth 虚拟网卡。

## 4. 数据流

```
[内核启动]
    │
    ▼
[rc.sysinit] ─── 4 阶段并行启动流程
    │
    ├── 挂载 proc/sysfs/devpts/dev/shm
    ├── 挂载 /tmp (根据内存大小自适应 48M/128M/384M)
    ├── 挂载 /opt/bmc (cramfs 或 jffs2)
    ├── 挂载 /data (ext4 或 jffs2，支持恢复模式)
    ├── 挂载 /var/log (独立日志分区或 /data/var/log bind mount)
    ├── 挂载 /data/trust (可信分区，ext4)
    ├── 挂载 /data/backup (备份分区，ext4, nosuid/nodev/noexec)
    ├── 挂载 pramdisk (保留内存块设备，ext2/ext4)
    │
    ├── [insmod_drv.sh] ─── 批量加载 /lib/modules/ko/*.ko
    ├── [insmod_driver.sh] ─── 加载 BMC 专用驱动
    │
    ├── [ensure_exist.sh] ─── 创建运行时目录、设置权限、迁移旧日志名
    ├── [firstboot.sh] ─── 版本升级时清理过期持久化数据
    │
    ├── [systemd] ─── 启动 rsyslog、logrotate、journal_export 服务
    ├── [rundbus.sh] ─── 启动 D-Bus 守护进程
    │
    └── [完成] ─── 系统就绪，等待 skynet 框架启动各 BMC 服务
```

## 5. 依赖关系

```
← libmc4lua (仅构建时 Conan 依赖)
```

本组件是所有其他 BMC 组件的**基础依赖** -- 它提供完整的运行时文件系统和启动环境，所有 Lua 服务组件、C/C++ 驱动组件均运行在其之上。没有下游组件显式声明对本组件的依赖（因为它是镜像构建的基础层），但所有组件事实上都消费 `rootfs_user` 提供的环境。

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `chipv2_enable` | `false` | bool | 选择 V2 硬件平台启动脚本和驱动配置，影响 `rc.sysinit`、`insmod_drv.sh`、`log_partition_check.sh` 的版本 |
| `build_type` | - | string | `Release` 时对 rundbus.sh 中 dbus socket 设 `chown root:root`+`chmod 400`，并移除 `suid_dumpable`；`Debug` 时仅设 `chmod 444` |
| sysctl 参数 | 多个 | kernel | `vm.min_free_kbytes=20480`、`hung_task_timeout_secs=350`、`record_timemodify=0` 等，见 `etc/sysctl.conf` |
| /tmp 大小 | 自适应 | size | 根据 `/proc/meminfo` 总内存决定：<250MB 时 48MB，250MB~2GB 时 128MB，>2GB 时 384MB |
| 文件权限清单 | 见 `permission.json` | - | 35 条关键路径权限规则，构建时通过 `customization.py` 强制执行 |

## 7. 已实现创新点

- **4 阶段并行启动模型**：将串行初始化、并行基础任务、分区挂载与驱动并行、驱动依赖任务四阶段分离，通过 Phase 1/2 阶段将 insmod_drv.sh 和分区挂载并行执行，显著缩短 BMC 启动时间（v1.100.0 引入启动性能优化）。
- **Log 分区自适应**：日志分区支持独立 eMMC 分区和 `/data/var/log` bind mount 两种模式，根据扇区数检测自动选择。
- **写保护机制**：通过 `ld.so.preload` hook libc 的文件写入函数（fopen/w/fwrite/truncate 等），配合白名单路径实现用户根文件系统写保护。
- **恢复模式支持**：通过可信分区中的 `recovery_mode_flag` 标志进入恢复模式，使用 tmpfs 作为临时数据分区并从备份恢复数据。
- **新旧日志名兼容迁移**：`ensure_exist.sh` 自动检测旧命名风格日志文件（如 `operate_log`），重命名为新规范（如 `operation.log`），确保升级后日志连续性。
- **双硬件版本柔性构建**：通过 `chipv2_enable` 单一选项，构建阶段自动选择匹配的 v1 或 v2 启动脚本和驱动配置。

## 8. 设计局限与改进方向

- **测试覆盖不足**：单元/集成测试仅包含框架代码，`test_run` 为空，无法在 CI 中自动验证启动流程的正确性。
- **脚本可维护性**：`rc.sysinit` 是约 750 行的单一 shell 脚本，v1/v2 存在大量重复代码，建议抽取公共函数库。
- **配置分散**：权限配置分散在 `permission.json` 和 `permissions.ini` 两个文件中，`customization.py` 还硬编码了需删除的文件列表，维护时容易遗漏。
- **平台耦合**：启动脚本中硬编码设备路径（如 `/dev/mmcblk0p7`）和架构判断（`aarch64`），适配新硬件需直接修改脚本。
- **无运行时健康检查**：作为纯配置包，无运行时守护进程，文件系统问题（分区满、inode 耗尽）无主动告警。
