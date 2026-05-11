---
component: ansible_plugin
layer: mds_framework
category: [运维集成, 南向工具]
deps: [ansible(>=2.5.0), python_requests(>=2.6.0), python_requests_toolbelt(>=0.9.1), jq(>=1.5), sshpass(>=1.06)]
consumed_by: [外部Ansible用户/运维Playbook]
primary_lang: [Python(>=2.7或>=3.7)]
---

# ansible_plugin -- 通过Redfish接口管理openUBMC服务器的Ansible插件

## 1. 职责概述

ansible_plugin 是集成于 Ansible 自动化框架中的 openUBMC 管理插件，通过标准 Redfish REST API 与被管 BMC 通信，提供声明式服务器全生命周期管理。核心四类操作为：**查询**（信息采集）、**配置**（BIOS/RAID/NTP/SNMP/IP/账户）、**部署**（OS安装）、**升级**（固件更新）。版本 2.0.6，约 10,000+ 行 Python 代码，覆盖 38 个 Ansible Module 和 38 个配套 Playbook 示例。

## 2. 对外接口

本组件对外暴露 38 个 Ansible Module，遵循 `openubmc_<action>_<target>` 命名规范：

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| openubmc_get_basic_info | 查询 | Redfish(HTTPS) | 服务器基本信息(CPU/内存/磁盘/风扇/BMC/BIOS/CPLD/SP版本) |
| openubmc_get_power_status / set_power | 查询/控制 | Redfish(HTTPS) | 电源状态查询和控制(poweron/off/forcerestart等6种操作) |
| openubmc_get_account / create_account / modify_account / delete_account | CRUD | Redfish(HTTPS) | 账户全生命周期管理 |
| openubmc_get_bios / set_bios / reset_bios | 查询/配置 | Redfish(HTTPS) | BIOS属性查询、设置和重置 |
| openubmc_create_raid / modify_raid / delete_raid / get_raid | CRUD | Redfish(HTTPS) | RAID卷管理 |
| openubmc_get_ip / set_ip | 查询/配置 | Redfish(HTTPS) | BMC IP地址管理(IPv4/IPv6) |
| openubmc_get_ntp / set_ntp | 查询/配置 | Redfish(HTTPS) | NTP服务配置 |
| openubmc_get_snmp_trap / set_snmp_trap | 查询/配置 | Redfish(HTTPS) | SNMP Trap管理 |
| openubmc_get_boot_device / set_boot_device | 查询/配置 | Redfish(HTTPS) | 启动设备管理(UEFI/BIOS模式) |
| openubmc_outband_fw_update / inband_fw_update | 控制 | Redfish(HTTPS) | 带外/带内固件升级 |
| openubmc_deploy_os_by_sp / deploy_os_by_service_cd | 控制 | Redfish(HTTPS) | OS部署(支持CentOS/RHEL/ESXi/Windows等) |
| openubmc_profile_export / profile_import | 查询/配置 | Redfish(HTTPS) | 服务器配置导出/导入 |
| openubmc_collect_logs / collect_sel_logs / clear_sel_logs | 查询/控制 | Redfish(HTTPS) | 日志管理 |
| openubmc_upload_file / download_file | 控制 | Redfish(HTTPS) | 文件上传/下载 |
| openubmc_common_api | 通用 | Redfish(HTTPS) | 自定义Redfish请求(POST/GET/PATCH/DELETE) |
| openubmc_set_redfish_request_cfg | 配置 | 本地 | SSL/TLS配置(verify/cert/ciphers/force_tls1_2) |
| openubmc_ansible_show_version | 查询 | 本地 | 插件版本信息 |
| openubmc_get_firmware_info_by_sp | 查询 | Redfish(HTTPS) | SP固件信息查询 |

## 3. 内部模块

```
ansible_plugin/
├── install.py / uninstall.py          # 安装/卸载脚本
├── ssl.cfg                             # SSL/TLS配置(verify/force_tls1_2/ciphers)
├── examples/                           # 38个Ansible Playbook YAML示例
└── openubmc_ansible/
    ├── openubmc_logger.py              # 双通道日志初始化(log + report)
    ├── logger_permission.py            # SetLogPermission: RotatingFileHandler子类，控制日志文件权限
    ├── utils.py                        # 532行工具集：IP校验、SSL配置读写、服务器类型检测、JSON/CSV写入
    ├── openubmc/                       # Ansible Module层 (38个模块, ~5100行)
    │   ├── openubmc_get_basic_info.py  # 参数: openubmc_ip/user/pswd/csv_format
    │   ├── openubmc_set_power.py       # 参数: openubmc_ip/user/pswd/power_cmd
    │   ├── openubmc_common_api.py      # 参数: openubmc_ip/user/pswd/url/request_method/request_body
    │   └── ... (其余35个模块，均遵循同样式)
    └── openubmc_redfish_api/           # Redfish API业务层 (18个模块, ~5000行)
        ├── redfish_base.py             # BmcBaseConnect核心基类 (754行)
        │   ├── 会话管理: create_session/delete_session (实现上下文管理器)
        │   ├── 请求封装: request(POST/GET/DELETE/PATCH) + X-Auth-Token
        │   ├── SSL/TLS: Tls12Adapter/ComAdapter 自定义HTTPAdapter
        │   └── 资源URI: 自动发现 root/chassis/manager/system/eventsvc 五类URI
        ├── common_api.py               # 通用API: 参数校验 + 请求发送 + GET结果写文件
        ├── api_basic_info.py           # 501行: CPU/Memory/Drive/Fan/SP/CPLD汇总 (JSON/CSV)
        ├── api_power_manager.py        # 电源控制: Reset POST + PowerState GET
        ├── api_manage_account.py       # 账户CRUD: role_id映射(administrator/operator/...)
        ├── api_manage_bios.py          # 443行: BIOS属性批量PATCH
        ├── api_manage_raid.py          # 1521行(最长): RAID卷创建含磁盘选择算法
        ├── api_manage_boot_device.py   # 启动设备设置
        ├── api_outband_fw_update.py    # 带外升级: SimpleUpdate POST + task轮询
        ├── api_inband_fw_update.py     # 带内升级: 通过SP上传固件
        ├── api_deploy_os_by_sp.py      # 461行: SP部署OS, 支持多OS类型+复杂配置参数
        ├── api_deploy_os_by_service_cd.py  # Virtual CD部署
        ├── api_server_profile.py       # 配置导出/导入
        ├── api_manage_ntp.py / api_manage_snmp.py / api_manage_file.py / api_manage_logs.py
        └── api_manage_openubmc_ip.py   # BMC IP配置
```

### 3.1 统一架构模式

所有 Module 遵循同一执行流：AnsibleModule解析YAML参数 -> BmcBaseConnect建立Redfish会话 -> 调用openubmc_redfish_api业务函数 -> ansible_bmc_run_module()统一出口(exit_json/fail_json) -> `__exit__`自动销毁会话。

### 3.2 关键设计

- **双通道日志**：`log`(详细调试) 与 `report`(业务审计) 分离，RotatingFileHandler 1024KB/100个备份
- **上下文管理器**：BmcBaseConnect 自动管理会话生命周期
- **服务器类型检测**：通过 chassis URI 自动判断 Server/HMM/Switch，不兼容操作提前拦截

## 4. 数据流

```
Playbook(YAML) -> Ansible引擎 -> openubmc_<module>.py (AnsibleModule)
                                       |
      参数解析 + BmcBaseConnect(ip,user,pswd) 建立会话
                                       |
      调用 openubmc_redfish_api/<api>.py 业务函数
                                       |
      Redfish HTTPS (Session Auth + X-Auth-Token header)
                                       |
      目标服务器 openUBMC BMC固件
                                       |
      JSON响应 -> ansible_bmc_run_module() 统一出口
                                       |
      exit_json(msg) / fail_json(msg)
      ├── /home/<user>/ansible_bmc/log/ansiblebmc.log     (详细调试)
      └── /home/<user>/ansible_bmc/report/ansiblebmc.report (业务报告)
```

SSL/TLS握手：`ssl.cfg` -> `read_ssl_verify/ciphers/force_tls` -> 自定义HTTPAdapter注入SSLContext。

## 5. 依赖关系

```
ansible_plugin
├── 外部依赖: ansible>=2.5.0, requests>=2.6.0, requests_toolbelt>=0.9.1, jq>=1.5, sshpass>=1.06
└── 内部依赖: 无 (独立工具，不被其他openUBMC组件消费)
```

*消费者：Ansible运维Playbook编写者。Playbook YAML中声明 `openubmc_*` 模块名即可调用。*

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| ssl.verify | True | bool/str | 证书验证开关；True/False或CA文件路径 |
| ssl.force_tls1_2 | True | bool | 是否强制使用TLS 1.2 |
| ssl.ciphers | ECDHE-ECDSA-AES128-GCM-SHA256:... | str | 自定义加密套件(冒号分隔) |
| openubmc_ip | (必填) | str | 目标openUBMC IP(IPv4/IPv6) |
| openubmc_user | (必填) | str | BMC登录用户名 |
| openubmc_pswd | (必填) | str | BMC登录密码(no_log=True) |
| BMC_LOG_PATH | /home/<user>/ansible_bmc/log | path | 日志存放路径 |
| BMC_REPORT_PATH | /home/<user>/ansible_bmc/report | path | 报告存放路径 |
| BMC_EXCU_PATH | /home/openubmc_ansible | path | Playbook示例存放路径 |

## 7. 已实现创新点

1. **Ansible声明式管理**：BMC操作转为幂等Module，支持playbook编排
2. **双层架构分离**：Module层(参数解析/结果返回) + Redfish API层(业务逻辑/会话管理)，职责清晰
3. **双通道日志**：技术调试(log)与业务审计(report)分离，满足运维场景的差异化日志需求
4. **灵活SSL/TLS**：自定义HTTPAdapter注入SSLContext，verify/cert/ciphers/force_tls1_2 四维度独立配置
5. **服务器类型自动识别**：chassis URI后缀判断Server/HMM/Switch，不兼容操作提前拦截
6. **OS部署复杂参数**：嵌套YAML字典传递OS配置(分区/网络/软件包/时区)，支持多系统类型
7. **通用API逃生舱**：openubmc_common_api支持任意Redfish请求，覆盖未预定义接口

## 8. 设计局限与改进方向

1. **单机串行**：每个Module管理一台BMC，大规模场景需外层串行或配合`async`策略
2. **Linux路径硬编码**：install.py使用`/usr/bin/cp`、`/home/`等路径，不可跨平台
3. **强依赖SP**：OS部署和部分查询依赖Smart Provisioning，非华为/SP关闭环境受限
4. **Redfish版本耦合**：部分硬编码资源路径(如MainBoardCPLD)，BMC版本差异可能导致兼容性问题
5. **长任务恢复薄弱**：固件升级/OS部署仅简单task轮询，无断点续传或超时回滚
6. **密码安全**：虽标记no_log=True，playbook中仍需显式传递密码，依赖ansible-vault等外部加密
7. **手动安装**：未集成pip/ansible-galaxy包管理，安装升级依赖install.py手动执行
