---
component: nagios_plugin
layer: mds_framework
category: 监控
deps: [pysnmp, pyasn1, pycrypto, openssl]
consumed_by: [openUBMC 监控系统, Nagios Core, Check_MK]
primary_lang: [Python]
---

# nagios_plugin -- openUBMC Nagios 监控插件

## 1. 职责概述

nagios_plugin 是 openUBMC 的 Nagios 监控插件包，通过 SNMP 协议采集华为服务器（Rack/Blade/HighDensity/E9000/E6000）的硬件健康状态（CPU/内存/风扇/电源/磁盘/RAID/系统），实时接收 SNMP Trap 告警并写入 Nagios 外部命令通道。包含三个守护进程（trapd.py / collect.py / collectInfoByCfg.py），与 Nagios Core 3.5.1~4.4.5 及 Check_MK 1.2/1.4/1.5 深度集成，支持 SNMPv1/v2c/v3。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| trapd.py Trap 监听 | 入 | SNMP Trap (UDP) | 在配置端口（默认10061）接收受管设备的 SNMP Trap 告警 |
| collect.py 主动采集 | 出 | SNMP get/getBulk (UDP) | 通过 pysnmp 定时采集设备 OID 状态，输出 Nagios 外部命令格式 |
| collectInfoByCfg.py 扩展采集 | 出 | SNMP get/getBulk (UDP) | 同 collect.py 但输出 XML 结果文件 |
| getInfo.py / getInfoWithEncrypt.py | 出 | SNMP get/walk (CLI) | Nagios 被动检查脚本，由 Nagios 调用，返回 0/1/2/3 状态码 |
| config.py | - | CLI | 设备管理：ADD/BATCH/DEL/INQUIRY/VERSION/RESETSERVER/UPDATE |
| setup.py install/uninstall | - | CLI | 安装/卸载插件，部署脚本到 Nagios 目录并修改 nagios.cfg/resource.cfg |

## 3. 内部模块

```
src/
├── bin/openubmc/
│   ├── trapd.py               # [守护] Trap 接收器，pysnmp 异步 I/O 监听
│   ├── collect.py             # [守护] 主动采集器，定时 SNMP 查询写入 Nagios 命令文件
│   ├── collectInfoByCfg.py    # [守护] 扩展采集器，输出 XML 结果
│   ├── config.py              # [CLI] 设备管理（ADD/DEL/BATCH 等 7 条命令）
│   ├── base/
│   │   ├── logger.py          # 日志单例
│   │   └── channel.py         # SNMP 通道：getCmd/bulkCmd，支持 v1/v2c/v3
│   ├── model/
│   │   ├── host.py            # Host 模型（SNMP 凭证/端口/采集列表）
│   │   ├── device.py          # Device/Config/Component/Node 领域模型
│   │   └── result.py          # ChannelResult/ComponentResult/CollectResult
│   ├── service/
│   │   ├── collectservice.py  # 采集编排：解析 XML → SNMP 通道 → 采集 → 处理
│   │   ├── processservice.py  # 结果转换：Nagios 命令格式 / XML 输出
│   │   ├── parsehostxml.py    # hosts.xml 解析
│   │   └── parsedevicexml.py  # device.xml 解析
│   ├── constant/constant.py   # 状态码与模式常量
│   └── util/
│       ├── common.py          # 路径、XML、命令写入等通用工具
│       └── check.py           # 参数校验
├── libexec/openubmc/
│   ├── getInfo.py             # SNMP get/walk 被动采集（power/cpu/memory/fan/system/disk/raid）
│   ├── getInfoForBlade.py     # 刀片专用采集
│   ├── getInfoWithEncrypt.py  # 带 AES 解密的采集（密码从配置解密后使用）
│   └── eventhandler/eventhandler.py  # Trap 事件工厂：解析 varbinds 写入 Nagios 命令文件
└── etc/openubmc/
    ├── initial.cfg            # 初始化配置（目录/端口/缓存路径/检查命令）
    ├── hosts.xml              # 受管设备列表（IP/凭证/类型，密码加密存储）
    ├── nagios_plugin.cfg      # OID 映射（型号识别/告警绑定/Trap 配置）
    ├── device.xml             # 设备类型定义与配置文件映射
    ├── device/                # 型号 OID 定义（Rack_Common.xml/High-density_Common.xml）
    ├── HDorRack.cfg           # Rack/HD 服务模板
    ├── Blade.cfg              # Blade 服务模板
    └── listener.cfg / objModle.cfg  # Nagios 监听器与对象模板
```

### 关键模块说明

- **trapd.py**: 解析 initial.cfg/hosts.xml/nagios_plugin.cfg 后，通过 SNMP 查询每台设备的型号和 engineID，设置 SNMPv3 用户或 v1/v2c community，启动 `AsynsockDispatcher` 异步监听 Trap。收到 Trap 后 `HandlerFactory` 提取事件码/传感器/严重级别写入 Nagios 命令文件并缓存告警。内置定时器检查主机可达性（ping/300s）和 Nagios 进程存活（ps/120s）。

- **Channel**: 封装 pysnmp `getCmd`/`bulkCmd`，统一处理 SNMPv1/v2c/v3 认证（SHA/MD5 认证、AES/DES 加密），返回 `ChannelResult`。

- **ProcessService**: `basicProcess` 将组件状态映射为 Nagios 状态码（0/1/2/3）写入 `[timestamp] PROCESS_SERVICE_CHECK_RESULT;host;service;status;info` 格式；`extensionProcess` 生成 XML 结果树。

- **eventhandler**: 支持 SMM 格式（E9000/E6000，8 字段）和 BMC 格式（普通服务器，5 字段）两种 Trap 解析。

## 4. 数据流

**Trap 告警流**: 受管设备 --[SNMP Trap]--> trapd.py(:10061) --> 解析 varbinds --> 写入 nagios.cmd + 告警缓存文件 --> Nagios Web UI

**主动采集流**: hosts.xml --> parseHostXml() --> device.xml(型号 OID) --> SNMP 查询型号 --> device/<model>.xml(OID 组件树) --> get/bulk 遍历采集 --> ProcessService --> Nagios 命令文件 或 XML 结果文件

**被动检查流**: Nagios 调度器 --> getInfo.py -H <ip> -c <component> ... --> snmpget/snmpwalk --> 状态映射(replace 字典) --> exit(0/1/2/3)

**配置管理流**: config.py ADD -i <ip> ... --> 更新 hosts.xml(加密密码) --> 生成 server.cfg --> SNMP SET 配置设备 Trap 地址 --> 注入 nagios.cfg --> 重启 Nagios

## 5. 依赖关系

```
nagios_plugin
├── [外部依赖] pysnmp 4.2.4 / pyasn1 0.1.6 / pycrypto 2.3 / openssl / net-snmp CLI
├── [框架依赖] Nagios Core 3.5.1~4.4.5 或 Check_MK 1.2/1.4/1.5
├── [管理设备] Rack / Blade / HighDensity / E9000 / E6000（通过 server_type_oid 自动识别）
└── [消费者] Nagios Web UI / 外部 XML 消费者
```

## 6. 配置项

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| nagios_dir | /usr/local/nagios | Nagios 主目录 |
| nagios_cmd_file | /usr/local/nagios/var/rw/nagios.cmd | 外部命令文件路径 |
| cache_path | /usr/local/nagios/var/openubmc | 告警缓存目录 |
| local_address | 安装时 -d 指定 | trapd.py 监听 IP |
| listen_port | 10061 | SNMP Trap 监听端口 |
| check_host_interval | 300.0s | 主机可达性检查间隔 |
| check_nagios_interval | 120.0s | Nagios 进程存活检查间隔 |
| server_type_oid | 多个华为私有 OID | 设备型号识别 OID（nagios_plugin.cfg） |
| trap_time_format | %a %b %d %H:%M:%S %Y | Trap 告警时间解析格式 |
| 设备类型 | Rack/Blade/HighDensity | hosts.xml 中定义，映射到 device.xml |

## 7. 已实现创新点

- **双通道 SNMP 采集**: 同时支持 pysnmp 库直连（高可控）和系统 snmpget/snmpwalk CLI（兼容性好）
- **设备型号自动识别**: 通过多 OID 轮询自动识别具体型号，加载对应 OID 组件树，无需手动指定
- **AES 密码加密存储**: hosts.xml 中 SNMP 密码使用 openssl AES-256-CBC 加密，通过多层密钥派生保护凭证
- **Nagios/Check_MK 双框架兼容**: 通过环境变量自动适配目录结构和用户权限模型
- **批量 IP 管理**: config.py BATCH/DEL 支持通配符 IP 段（192.168.1.* / 192.168.1.1-10）
- **设备 Trap 自动配置**: 添加设备时通过 SNMP SET 自动配置受管设备的 Trap 上报参数（区分 SMM/BMC 两套 OID）
- **告警缓存与去重**: Trap 告警按 `<ip>_<eventcode>_<sensor>` 缓存文件，定时器周期推送到 Nagios
- **守护进程自愈**: trapdcheck.sh 定时检查三个守护进程存活，挂掉自动拉起

## 8. 设计局限与改进方向

- **pysnmp API 过时**: 使用 pysnmp 4.x 旧式 API（`cmdgen.CommandGenerator`），升级到 5.x+ 成本高
- **openssl shell 依赖**: 密码加解密通过 `os.popen` 调用系统 openssl，存在注入风险且无法跨平台
- **Trap 缺少持久化**: 告警缓存使用文件系统，服务重启可能丢失未处理告警，建议引入本地数据库
- **单实例瓶颈**: trapd.py 固定端口监听，大规模设备场景下单进程可能成为瓶颈
- **配置格式不统一**: initial.cfg(INI) / hosts.xml(XML) / device.xml(自定义)，缺乏统一校验
- **缺少健康检查接口**: 无 HTTP API 或状态查询接口，运维仅能通过 ps 命令确认进程存活
- **Nagios 强耦合**: 输出格式硬编码为 Nagios 命令格式，难以对接 Prometheus/Zabbix
