---
component: cmdlets_plugin
layer: northbound
category: interface
deps: []
consumed_by: ["终端用户（运维管理员）", "自动化脚本/CI 流水线"]
primary_lang: ["PowerShell"]
---

# cmdlets_plugin -- openUBMC PowerShell 管理工具集

## 1. 职责概述

cmdlets_plugin 是基于 Redfish REST API 的 PowerShell 模块（`openUBMC-Cmdlets` v1.3.3），运行在管理终端 Windows 主机上，为运维人员提供面向 openUBMC BMC 的命令行管理能力。它是北向接口层的独立客户端工具，不属于 BMC 板载固件。

**核心价值**: 将 Redfish JSON/HTTP 交互封装为 PowerShell 动词-名词风格的 Cmdlet，使用户无需手动构造 REST 请求即可完成日常运维。

**运维覆盖域**: 会话管理（批量 BMC 地址展开）、系统资产查询（CPU/内存/网卡/PCIe/驱动/风扇/电源）、用户增删改查、BIOS 配置与启动项、固件升级（带内/带外/SP）、RAID/SPRAID 管理、OS 部署与虚拟介质、网络服务配置（NTP/SNMP/SMTP/Syslog/LDAP/Kerberos）、电源控制与 License 管理。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `Connect-openUBMC` | 出站 | HTTPS/Redfish | 创建 BMC 会话（支持 IPv4/IPv6/域名，地址区间展开） |
| `Disconnect-openUBMC` | 出站 | HTTPS/Redfish | 销毁 BMC 会话 |
| `Get-openUBMC*` | 出站 | HTTPS/Redfish | 查询类 Cmdlet 族（~15 个：SystemInfo/User/CPU/Memory/Drive/Fan...） |
| `Set-openUBMC*` | 出站 | HTTPS/Redfish | 设置类 Cmdlet 族（~10 个：BIOS/Boot/Network/Power/NTP...） |
| `Add-openUBMC*` | 出站 | HTTPS/Redfish | 创建类 Cmdlet 族（User/Volume/RAID...） |
| `Update-openUBMC*` | 出站 | HTTPS/Redfish | 更新类 Cmdlet 族（Firmware/BIOS...） |
| `Remove-openUBMC*` | 出站 | HTTPS/Redfish | 删除类 Cmdlet 族（User/Volume...） |
| `Invoke-openUBMCFileUpload` | 出站 | HTTPS/Redfish (multipart) | 向 BMC 上传固件文件 |
| `Get-openUBMCModuleVersion` | 本地 | 进程内 | 查询模块自身的版本信息 |

导出规则: `FunctionsToExport = '*-openUBMC*'`，所有符合命名规范的函数自动导出。

## 3. 内部模块

```
cmdlets_plugin/
├── build/build.sh                     # 构建：解压 log4net，打 zip 包
├── code/
│   ├── openUBMC-Cmdlets.psd1          # 模块清单（GUID/版本/依赖/导出/元数据）
│   ├── openUBMC-Cmdlets.psm1          # 加载器：dot-source 全部 .ps1，Export-ModuleMember
│   ├── common/                        # ---- 基础设施层 ----
│   │   ├── Redfish.ps1                # 核心引擎：HttpWebRequest Redfish 客户端
│   │   │                              #   · 会话管理（Basic Auth → X-Auth-Token）
│   │   │                              #   · ETag 乐观锁（If-Match 自动回填）
│   │   │                              #   · multipart/form-data 文件上传
│   │   │                              #   · 异步任务轮询（Wait-RedfishTasks）
│   │   │                              #   · SSL 证书验证回调
│   │   ├── Common.ps1                 # IP 解析/数组广播/类型校验/属性复制/密码处理
│   │   ├── Constants.ps1              # 全局常量（固件类型/协议白名单/密码套件/ODATA 元属性清单）
│   │   ├── Types.ps1                  # Add-Type 注入 ~40 个 C# 枚举（RAID/Boot/SNMP...）
│   │   ├── Threads.ps1                # 轻量多线程：RunspacePool + AsyncTask
│   │   ├── Logger.ps1                 # log4net 日志封装
│   │   └── i18n.ps1                   # en-US 国际化字符串
│   └── scripts/                       # ---- 业务 Cmdlet 层 ----
│       ├── Connection.ps1             # Connect/Disconnect
│       ├── System.ps1 / CPU.ps1 / Memory.ps1 / Drive.ps1 / Volume.ps1
│       ├── RAID.ps1 / SPRAID.ps1      # RAID 控制器/逻辑卷
│       ├── Firmware.ps1               # 带内/带外/SP 固件升级
│       ├── BIOS-Settings.ps1 / Boot.ps1
│       ├── Fan.ps1 / Power.ps1 / PowerControl.ps1
│       ├── NetworkAdapter.ps1 / NTP.ps1 / SNMP.ps1 / SMTP.ps1 / Syslog.ps1
│       ├── LDAP.ps1 / Kerberos.ps1    # 目录认证
│       ├── License.ps1 / OSDeploy.ps1 / VirtualMedia.ps1 / Service.ps1
│       ├── Diagnostic.ps1 / Manager.ps1 / General.ps1
│       └── User.ps1 / openUBMC-Setting.ps1
├── open_source/log4net/               # 第三方依赖 (log4net.dll)
└── README.md / LICENSE
```

**分层设计**: `common/` 是纯函数基础设施，`scripts/` 是面向 Redfish 资源集合的业务 Cmdlet。所有 Cmdlet 遵循统一模式：`begin/process/end` 块 + `RedfishSession[]` 参数 + `Assert-*` 校验 + `Invoke-RedfishRequest` 发送 + `Clear-OdataProperties` / `Merge-OemProperties` 清洗响应。支持 SecureString 密码和 `-SecureEnabled` 交互式凭据输入。

## 4. 数据流

```
运维终端 (PowerShell 5.0+)
  │
  ├─ Connect-openUBMC ──→ POST /SessionService/Sessions (Basic Auth)
  │                         → X-Auth-Token / Location / GET /Managers
  │
  └─ 业务 Cmdlet ──→ Invoke-RedfishRequest (BaseUri+Path 拼接, TLS 1.2, GZip)
                      ──→ HTTPS ←→ BMC Redfish API (:443)
                      ←── JSON → ConvertFrom-Json → OData清洗 → PSObject[]
```

**批量 BMC**: `ConvertFrom-IPRangeString("192.168.1.1-10,15")` 展开为 IP 数组，每 IP 一个 `RedfishSession`；`RunspacePool` 并行执行异步任务轮询。

**文件上传**: 本地文件 `Invoke-RedfishFirmwareUpload` (multipart/form-data) → BMC `/tmp/web/`；网络文件 URI 透传（https/sftp/nfs/cifs/scp/tftp）。

## 5. 依赖关系

```
cmdlets_plugin
  ├─ [运行时] PowerShell 5.0 + .NET Framework 4.5
  ├─ [运行时] BMC Redfish REST API (HTTPS :443)
  ├─ [三方库] log4net 2.0.10 (日志)
  └─ [下游消费者] 运维管理员 / 自动化脚本 / CI 流水线
```

cmdlets_plugin 是独立客户端工具，不依赖 openUBMC 其他任何组件，是纯北向 Redfish API 消费者。

## 6. 配置项

所有配置集中在 `Constants.ps1` 的 `$global:BMC` 哈希表，用户可在 import 模块后按需修改。

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `OutBandFirmwares` | ActiveBMC, BackupBMC, Bios | String[] | 带外可升级固件清单 |
| `InBandFirmwares` | PCIeCards | String[] | 带内可升级固件清单 |
| `OutBandImageFileSupportSchema` | https, scp, sftp, cifs, tftp, nfs, file | String[] | 带外固件传输协议白名单 |
| `ValidCipherSuite` | TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384 等 4 项 | String[] | 强制启用的安全密码套件 |
| `OdataProperties` | @odata.context/id/type, Links, Actions | String[] | 响应清洗移除的元属性 |
| `Severity.OK` | OK | String | 判定成功的 Severity 值 |
| `env:LogFileRoot` | `<module>/logs` | Path | 日志输出目录 |

## 7. 已实现创新点

- **批量 BMC 地址展开**: IP 区间/逗号枚举自动展开，单条命令并行下发到多台 BMC。
- **参数自动广播**: 单元素参数自动复制到与另一数组参数等长，简化批量操作。
- **异步任务并发轮询**: `Wait-RedfishTasks` 基于 `RunspacePool` 多线程并发轮询多 BMC 的 Redfish 异步任务，支持进度条。
- **ETag 乐观锁自动回填**: PUT/PATCH 缺 `If-Match` 时自动 GET 获取 ETag 再提交，避免并发修改冲突。
- **安全增强**: 启动时禁用弱密码套件，仅启用 4 种强套件；全程 SecureString 加密密码。
- **OEM 属性自动合并**: `Merge-OemProperties` 将 `Oem.openUBMC.*` 提升到顶层，无需手动展开。

## 8. 设计局限与改进方向

- **仅支持 Windows**: 依赖 `HttpWebRequest`/`System.Web` 等 .NET Framework API，无法跨平台。可移植到 PowerShell Core + `HttpClient`。
- **不支持 REST 分页**: 未处理 `@odata.nextLink`，大规模集合可能截断。
- **无幂等重试**: 网络异常直接抛出，批量场景单点失败影响体验。
- **i18n 仅英文**: `i18n.ps1` 仅 en-US，无中文等本地化。
- **多线程安全隐患**: `$global:BMC` 在 RunspacePool 子线程中共享无锁。
- **缺自动化测试**: 无 Pester 等测试框架用例，回归验证依赖手工。
- **硬编码密码套件**: 密码学标准演进需升级模块。
- **手工构建**: `build.sh` 无 CI/CD 流水线集成。
