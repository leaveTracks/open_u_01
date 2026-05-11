---
component: account
layer: mds_framework
category: 安全 / 用户管理
deps: [account.client, account.errors, account.ipmi.ipmi, account.json_types.CertificateService, account.service, account_core, cjson, class.types.types, domain.account_collection, domain.account_permanent_backup]
consumed_by: [SSH, Web, Redfish, IPMI, SNMP, VNC, Telnet, session, certificate_service, user_mgmt, snmp_service, config_manage, host_interface]
primary_lang: [lua]
---

# account -- BMC 账号管理与认证子系统

## 1. 职责概述

account 组件是 openUBMC 用户身份管理与本地认证的核心安全组件，涵盖账户生命周期管理、RBAC 权限控制、密码策略引擎、登录规则引擎、SNMP 配置及 Linux 系统文件同步六大领域。

- **用户管理**：支持 Local、OEM、IPMI、VNC、SNMP Community、InterChassis 六种账户类型的 CRUD，用户 ID 范围 2-17（OEM 可超出），由 `AccountCollection` 统一管理内存索引，操作经 `AccountService` 编排后下发到 domain 层。
- **本地认证**：为 SSH/Web/Redfish/IPMI/VNC/Telnet 提供统一的本地密码校验（SHA512 crypt），集成账户锁定、登录规则隔离、登录接口权限检查、RMCP 鉴权码生成、VNC 挑战-响应认证。
- **RBAC 角色权限**：内置 Administrator/Operator/CommonUser/NoAccess/CustomRole1~4 共 8 种角色，提供 8 类权限粒度的 RBAC。BasicRole 权限不可更改，CustomRole 可自由分配。权限变更自动影响 IPMI 通道配置和用户会话。
- **密码策略**：支持密码复杂度（弱/中/强/自定义正则）、长度限制、有效期（最长/最短天数）、历史密码禁止重复、弱口令字典（千行级）检查、首次登录强制/提示修改、不活跃用户自动禁用。
- **登录规则**：基于 IP 段/MAC 地址/时间段的组合规则引擎，规则持久化到文件，可绑定到用户。
- **SNMP 配置**：管理 SNMPv3 鉴权/加密协议（SHA/AES）、团体名（RO/RW Community）、SNMP Trap 账户及切换策略。
- **文件同步**：通过信号驱动 + skynet_queue 串行化队列，将内存账户数据异步同步到 `/etc/passwd`, `/etc/shadow`, `/etc/group`, `/etc/ipmi` 四文件并写入 Flash。
- **持久化恢复**：上电时通过 `AccountBackup` 表进行完整性校验，异常时自动恢复；运行时增量备份。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| AccountService | 提供 | MDB/D-Bus | 全局账号服务配置（密码复杂度、锁定阈值、弱口令字典导入导出等） |
| ManagerAccounts | 提供 | MDB/D-Bus | 账户集合管理（新建/删除账户、查询用户列表） |
| ManagerAccount | 提供 | MDB/D-Bus | 单账户属性读写（用户名、密码、角色、接口、启用、SSH 公钥等） |
| SnmpUser | 提供 | MDB/D-Bus | SNMPv3 用户配置（鉴权/加密协议、Ku 密钥） |
| Rule | 提供 | MDB/D-Bus | 单个登录规则（IP/MAC/Time 规则、启用状态） |
| Roles | 提供 | MDB/D-Bus | 角色集合管理（新建/删除角色） |
| Role | 提供 | MDB/D-Bus | 单个角色权限读写 |
| SnmpCommunity | 提供 | MDB/D-Bus | SNMP 团体名读写（RO/RW Community） |
| LocalAccountAuthN | 提供 | MDB/D-Bus | 本地用户认证（密码校验、RMCP 鉴权码、VNC 认证） |
| PasswordPolicy | 提供 | MDB/D-Bus | 密码策略（强度/正则模式/最大长度） |
| AccountPolicy | 提供 | MDB/D-Bus | 账户策略（用户名模式/登录接口白名单/可见可删） |
| IpmiChannelConfig | 提供 | MDB/D-Bus | IPMI 通道配置（权限限制/会话限制/链路鉴权/消息使能） |
| app | 导出 | Lua Module | 应用入口 `E:/openUBMC2/account/src/lualib/account_app.lua` |
| singleton(AccountCollection) | 导出 | Lua Module | 账户集合聚合根 |
| singleton(AccountService) | 导出 | Lua Module | 业务编排层 |
| singleton(local_authentication) | 导出 | Lua Module | 本地认证服务 |
| singleton(AccountPermanentBackup) | 导出 | Lua Module | 持久化备份与恢复 |
| singleton(file_synchronization) | 导出 | Lua Module | Linux 文件同步引擎 |
| singleton(global_account_config) | 导出 | Lua Module | 全局配置管理 |
| singleton(RoleCollection) | 导出 | Lua Module | 角色权限集合 |
| singleton(LoginRuleCollection) | 导出 | Lua Module | 登录规则集合 |
| singleton(PasswordValidatorCollection) | 导出 | Lua Module | 密码校验器工厂 |
| singleton(AccountPolicyCollection) | 导出 | Lua Module | 账户策略工厂 |
| ConfigHandle | 导出 | Lua Module | 配置导入导出入口 |
| ManagerAccount (基类) | 导出 | Lua Module | 账户抽象基类（模板方法模式） |
| local_account / oem_account / ipmi_account / vnc_account / snmp_community / inter_chassis_account | 导出 | Lua Module | 六种账户子类 |
| LocalPasswordValidator / OemPasswordValidator / SnmpCommunityPasswordValidator / VncPasswordValidator | 导出 | Lua Module | 四种密码校验器子类 |
| AccountPolicy / LocalAccountPolicy / OemAccountPolicy / InterChassisAccountPolicy | 导出 | Lua Module | 四种账户策略子类 |
| LoginIpRule / mac_rule / time_rule / LoginRuleManager | 导出 | Lua Module | 登录规则组件 |
| account_mdb / account_service_mdb / role_privilege_mdb / login_rule_mdb / snmp_community_mdb / password_validator_mdb / account_policy_mdb / ipmi_channel_config_mdb | 导出 | Lua Module | MDB 接口适配层 |
| account_service_ipmi / password_validator_ipmi | 导出 | Lua Module | IPMI 接口适配层 |
| account_service_snmp | 导出 | Lua Module | SNMP 接口适配层 |
| account_recover | 导出 | Lua Module | 账户恢复服务 |
| CustomSettings / ProfileAdapter / AccountProfile / AccountServiceProfile / LoginRuleProfile / PasswordValidatorProfile / RolePrivilegeProfile / ConfigDump | 导出 | Lua Module | 配置管理模块 |
| 基础设施层 (kmc_client, account_linux, db_upgrade, file_proxy, file_transfer, flash_synchronizer, history_password, host_privilege_limit, ipmi_running_record, task_manager, utils, ssh_publickey, account_backup_db) | 导出 | Lua Module | 基础设施 |

## 3. 内部模块

```
E:\openUBMC2\account\src\lualib\
  account_app.lua              应用入口：依赖注入、RPC/IPMI 方法注册、启动编排
  common_config.lua            全局常量（路径、ID 范围、默认值）
  error_config.lua             错误码映射表
  skynet_config.lua            Skynet 服务名配置

  domain/                      领域层
    account_collection.lua     账户聚合根：内存索引、CRUD、信号发射
    account_permanent_backup.lua 持久化备份：上电完整性校验与自动恢复
    account_policy_collection.lua 策略工厂：按类型获取 AccountPolicy
    file_synchronization.lua   文件同步引擎：信号驱动 + Queue 串行化
    global_account_config.lua  全局配置：密码策略参数、弱口令字典
    ipmi_channel_config.lua    IPMI 通道配置 CRUD
    ipmi_channel_mappings.lua  通道号映射转换（多/单通道）
    password_validator_collection.lua 校验器工厂
    privilege.lua              权限位运算与转换
    role.lua                   BasicRole/CustomRole 多态模型

    account_policies/          策略模式：账户行为策略
      account_policy.lua       基类：用户名/接口/可见/可删
      local/oem/inter_chassis_account_policy.lua  子类策略
    login_rule/                登录规则引擎
      login_rule_collection.lua 规则集合：聚合与文件持久化
      login_rule_manager.lua   单规则管理器
      login_ip/mac/time_rule.lua  规则校验器
    manager_account/           模板方法模式：六种账户子类
      manager_account.lua      基类：密码加密/IPMI/SNMP 基础能力 + 统一接口声明
      local_account.lua        完整策略/校验/SSH 公钥/不活跃管理
      oem_account.lua          属性可写性控制 + 定制化校验
      ipmi_account.lua         Host/MM 内部账户
      vnc_account.lua          VNC 明文缓存
      snmp_community.lua       简化校验的 Community 账户
      inter_chassis_account.lua 框内互信账户
    password_validator/        校验器模式
      password_validator.lua   基类：Policy + Pattern + 弱口令字典 + 长度
      local/oem/snmp/vnc_password_validator.lua  子类校验器

  infrastructure/              基础设施层
    account_linux.lua          Linux 文件读写：passwd/shadow/group/ipmi 解析
    kmc_client.lua             KMC 密钥管理：密码加解密、密钥更新回调
    db_upgrade.lua             数据库版本迁移与恢复
    file_proxy.lua             权限受控的文件 CRUD
    file_transfer.lua          远程文件下载/上传
    flash_synchronizer.lua     Flash 原子写入
    history_password.lua       历史密码 N 次不重复检查
    host_privilege_limit.lua   Host 侧 IPMI 权限限制
    ipmi_running_record.lua    IPMI 命令幂等保护
    ssh_public_key.lua         OpenSSH 公钥生成与哈希
    task_manager.lua           异步任务管理
    utils.lua                  位运算/权限校验/时间格式化/路径检查
    account_backup_db.lua      运行时备份数据存取

  interface/                   接口适配层
    mdb/                       MDB/D-Bus 接口适配（8 个文件）
    ipmi/                      IPMI 接口适配（2 个文件）
    snmp/                      SNMP 接口适配（1 个文件）
    config_mgmt/               配置管理（customization + profile + security_config）
    dump.lua                   诊断信息转储
    operation_logger.lua       操作日志代理

  service/                     业务服务层
    account_service.lua        业务编排：聚合 collection/config/rule
    local_authentication.lua   多协议统一认证入口
    account_recover.lua        数据库损坏后的账户恢复

  models/
    role_privilege_map.lua     角色-ID/权限-ID 静态映射表

  patch/
    snmp_patch.lua             SNMP 历史数据迁移补丁

  src/service/
    main.lua                   Skynet 服务启动/停止/消息分发
```

### 关键模块设计意图

**account_app.lua** -- 应用启动器，按严格顺序初始化：基础设施 -> 登录规则 -> 角色权限 -> 用户配置 -> 用户管理 -> 接口层。初始化完成后启动两个协程：`account_monitor()` 持续同步 Linux 文件，`user_time_info_monitor()` 定时检查密码有效期和不活跃状态。IPMI 方法注册采用 `operation_logger.proxy()` 自动记录操作日志。

**account_collection.lua** -- 账户聚合根，持有 `self.collection[id] = ManagerAccount 子类实例`。信号驱动架构：`m_account_added/removed/changed` 通知 MDB 层上树，`m_account_file_*` 触发 Linux 文件同步，`m_account_security_changed` 触发会话踢出，`m_account_permanent_changed` 触发持久化备份，`m_ipmi_crypt_password_update` 响应 KMC 密钥轮换。新建账户时完成四表写入（ManagerAccountDB + SNMPUserInfo + IpmiUserInfo + IpmiChannelConfig），删除时级联清除。

**manager_account.lua** -- 六种账户类型的抽象基类，采用模板方法模式定义统一接口（`set_user_name`, `set_role_id`, `password_validator`, `set_account_password`, `check_login_rule` 等）。子类按需覆盖：`local_account` 实现完整校验和不活跃管理，`oem_account` 增加属性可写性控制，`snmp_community` 简化密码校验，`vnc_account` 维护明文缓存。

**file_synchronization.lua** -- 通过 `skynet_queue` 串行化所有文件操作，监听 `m_account_file_*` 信号，在账户 CRUD 后自动同步到 `/etc/passwd`, `/etc/shadow`, `/etc/group`, `/etc/ipmi` 四文件。

**local_authentication.lua** -- 多协议统一认证入口。认证链：用户名查找 -> 状态检查 -> 登录规则校验 -> 接口权限校验 -> SHA512 crypt 密码比对 -> 锁定状态更新 -> 记录登录信息。同时提供 IPMI RMCP 鉴权码生成（HMAC-SHA1/SHA256/MD5）和 VNC 挑战-响应认证。

**config_handle.lua** -- 配置管理入口，通过 `mdb_config_manage` 注册 import/export/backup/recover 回调，按类型分发到 `custom_settings`（制造定制化）或 `profile_adapter`（配置导入导出）。

**password_validator.lua** -- 校验基类，`validate()` 链式执行：Policy（弱/中/强）-> Pattern 正则 -> 弱口令字典 -> 最大长度。子类重写 `basic_validate()` 实现类型特定逻辑。

**account_permanent_backup.lua** -- 上电时比对 `ManagerAccountDB` 与 `AccountBackup` 表，不一致时自动从备份表恢复。运行时通过 `m_account_permanent_changed` 信号增量备份。

**role.lua** -- `BasicRole`（内置 0-4）权限不可更改，`CustomRole`（5-7）可自由分配。角色删除时自动将关联用户降级为 CommonUser。

## 4. 数据流

### 4.1 用户创建
```
MDB/RPC NewAccount -> AccountService:new_account() -> AccountCollection:new_account()
  -> ID 分配 / 重名校验 -> AccountPolicy:check_user_name()
  -> account_class.new() -> password_validator:validate() -> init_account()
  -> 四表写入 (ManagerAccountDB + SNMP + IPMI + Channel)
  -> m_account_added:emit() -> MDB 上树
  -> m_account_file_added:emit() -> file_synchronization -> Linux 文件写入 -> Flash
  -> m_account_permanent_changed:emit() -> AccountBackup 表备份
```

### 4.2 本地认证
```
认证请求 -> local_authentication:authenticate()
  -> get_account_by_name() -> 状态检查 (Enabled/Locked/PasswordChangeRequired)
  -> check_login_rule(ip) -> 接口权限校验 (位运算)
  -> SHA512 crypt 密文比对 -> 锁定状态更新 (失败计数/锁定时长)
  -> 登录记录写入 -> 不活跃计时器刷新 -> 返回账户信息 + 权限列表
```

### 4.3 密码修改
```
ChangePwd -> AccountCollection:set_account_password()
  -> password_validator:validate() (复杂度/历史/字典)
  -> set_account_password() (加密存储)
  -> m_account_security_changed:emit() -> 踢出会话
  -> m_account_file_changed:emit() -> 同步 shadow 文件
  -> m_account_permanent_changed:emit() -> 备份更新
```

### 4.4 配置文件导入导出
```
MDB 配置请求 -> ConfigHandle:on_import/on_export
  -> CustomSettings (制造定制化): Account/Service/PasswordValidator Customization
  -> ProfileAdapter (配置导入导出): Account/Service/LoginRule/PasswordValidator/RolePrivilege Profile
```

## 5. 依赖关系

```
account 外部输入依赖：
  account.client       -- MDB/D-Bus 客户端
  account.errors       -- 标准化错误定义
  account.ipmi.ipmi    -- IPMI 命令类型
  account.service      -- Skynet 服务基类
  account_core         -- PAM 操作/制造模式判断
  cjson                -- JSON 编解码
  class.types.types    -- 枚举类型
  mc.class/singleton/signal -- 类系统/单例/信号
  mc.mdb.*             -- MDB 资源树框架
  mc.orm.*             -- ORM 自动持久化
  skynet               -- Actor 框架
  utils.crypt          -- SHA512 crypt / HMAC
  lsqlite3             -- SQLite 数据库

account 下游消费者（依赖 account 的组件）：
  SSH            -- 本地用户认证、公钥导入
  Web            -- 用户管理 UI、登录认证
  Redfish        -- RESTful 账户管理
  IPMI           -- RMCP 鉴权、用户管理命令
  SNMP           -- SNMPv3 USM 认证
  VNC            -- 密码认证
  Telnet         -- 本地认证
  session        -- 会话管理与踢出
  certificate_service -- 客户端证书管理
  snmp_service   -- SNMP 服务配置
  config_manage  -- 配置导入导出
  host_interface -- 带内 IPMI 用户管理
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| AccountService.PasswordExpirationDays | 4294967295 | U32 | 密码有效期（天），最大值表示永不过期 |
| AccountService.AccountLockoutDuration | 300 | S32 | 登录失败锁定时长（秒） |
| AccountService.AccountLockoutThreshold | 5 | S32 | 登录失败锁定阈值（次） |
| AccountService.UserMgmtEnable | True | Boolean | 用户管理功能使能 |
| AccountService.PasswordComplexityIsLock | False | Boolean | 强密码模式下是否禁止解锁 |
| AccountService.PreviousPasswordsDisallowed | 5 | U8 | 历史密码禁止重复次数 |
| ManagerAccountDB.Enabled | False | Boolean | 用户启用状态 |
| ManagerAccountDB.Locked | False | Boolean | 用户锁定状态 |
| ManagerAccountDB.Password | None | String | SHA512 crypt 加密密码 |
| ManagerAccountDB.PasswordChangeRequired | True | Boolean | 是否需要修改密码 |
| ManagerAccountDB.LoginInterface | 0 | U32 | 允许登录接口位掩码 |
| ManagerAccountDB.LoginRuleIds | 0 | U32 | 绑定的登录规则位掩码 |
| ManagerAccountBackup.* | None | - | 四表备份数据（JSON 格式） |
| SNMPUserInfo.AuthenticationProtocol | SHA256 | Enum | SNMPv3 鉴权协议 |
| SNMPUserInfo.EncryptionProtocol | AES128 | Enum | SNMPv3 加密协议 |
| SNMPUserInfo.SnmpEncryptionPasswordInitialStatus | True | Boolean | SNMP 加密密码初始状态 |
| IpmiUserInfo.Privilege1 | RESERVED | Enum | IPMI 通道权限 |
| HistoryPassword.Password | None | String | 历史密码密文 |
| LoginRule.IpRule/TimeRule/MacRule/Enabled | - | - | 登录规则参数 |
| Role.{PrivilegeType} | False | Boolean | 角色各类权限 |
| SnmpCommunity.Id | None | U8 | SNMP 团体名记录 ID |
| AccountBackup.* | None | - | 备份表（用户名/密码/角色/接口/启用） |
| PasswordPolicyDB.Policy | 1 | U8 | 密码策略（1=弱/2=中/3=强/4=自定义） |
| PasswordPolicyDB.Pattern | "" | String | 自定义密码正则 |
| AccountPolicyDB.AllowedLoginInterfaces | 223 | U32 | 允许登录接口位掩码（默认全 7 种） |
| AccountPolicyDB.Visible/Deletable/OnlineDeletable | False | Boolean | 账户策略开关 |
| IpmiChannelConfig.AccountId/ChannelNumber | None | U8 | IPMI 通道配置主键 |
| InterChassisAuthConfig.AccessRoleId/LoginInterface/Visible | None | - | 框内通信配置 |

## 7. 已实现创新点

**信号驱动的文件同步解耦** -- 传统方案在 CRUD 中直接调用文件 I/O，导致数据库事务阻塞和并发文件损坏。本组件通过 `mc.signal` 将变更通知与文件同步完全解耦：DB 写入后仅发射信号，`file_synchronization` 异步监听并通过 `skynet_queue` 串行化执行，确保数据库事务轻量、文件写入安全有序。

**策略模式的多态账户体系** -- 六种账户类型共享 `ManagerAccount` 基类接口，通过注入 `AccountPolicy`（控制可见/可删/接口白名单）和 `PasswordValidator`（控制复杂度/模式/长度）实现差异化行为组合，新增类型零侵入。

**分层密码安全架构** -- 三层安全模型：KMC 加密 IPMI 密码（密钥轮换自动重加密）、SHA512 crypt + 随机盐值存储 Linux 密码、历史密码表实现 N 次不重复。校验链：Policy -> Pattern -> 弱口令字典 -> 历史重复 -> 用户名字串。

**三重防误删保护** -- 紧急逃生用户不受规则/过期限制，最后可操作管理员禁止删除/禁用/降级，SNMP Trap 账户支持"不可修改/可修改/自动切换"三种策略。

**自动备份与自愈恢复** -- 上电时比对主表与备份表完整性，异常时从 `AccountBackup` 自动恢复。运行时增量备份最小化异常断电损失。

## 8. 设计局限与改进方向

**局限**：
- 全量内存加载：`self.collection` 持有所有账户实例，当前 17 用户无压力，未来扩展需分页。
- 认证路径同步阻塞：PAM tallylog 读写在主协程中同步执行，高并发下可能阻塞。
- OEM 定制化与主流程耦合：`if account_info.oem` 分支嵌入 `new_account()`，定制需求增加时耦合膨胀。
- IPMI 新旧表共存：`IpmiUserInfo` 与 `IpmiChannelConfig` 通过 `IsSynced` 标记渐进迁移，维护成本高。
- 弱口令字典全量内存加载：启动时千行全量读入，未来扩容需布隆过滤器/Trie 树。

**改进方向**：
- 认证路径异步化：PAM 更新、登录记录写入通过协程异步执行。
- 账户类型注册机制：工厂 + 注册模式替代 `if oem` 分支，OEM 定制化通过注册自定义子类实现。
- 旧表清理计划：存量设备 `IsSynced` 迁移完成后移除 `IpmiUserInfo` 兼容代码。
- 密码安全增强：引入 bcrypt/scrypt 替代 SHA512 crypt。
