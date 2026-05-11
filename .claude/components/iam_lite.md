---
component: iam_lite
layer: mds_framework
category: 安全服务
deps: [class.types.types, domain.account_lock, domain.authentication_config, domain.cache.account_cache, domain.cache.account_service_cache, domain.cache.login_rule_cache, domain.cache.role_cache, domain.certificate_authentication, domain.inter_chassis_whitelist.inter_chassis_validator, domain.kerberos_config, domain.ldap.ldap_controller_collection, domain.ldap_config, domain.remote_group.remote_group_collection, domain.remote_groups_config, iam.client, iam.ipmi.ipmi, iam.json_types.Sessions, iam.service, iam_core, infrastructure.db_upgrade]
consumed_by: [account, bmc_network, rmcpd, web_server, ssh_service, kvm_service, redfish_service, ipmi_core, maintenance]
primary_lang: [lua]
---

# iam_lite — BMC统一身份认证与会话管理服务

## 1. 职责概述

iam_lite 是 openUBMC 的统一身份认证与访问管理(IAM)服务，运行在 MDS 框架层。它作为 BMC 安全体系的核心，承担以下职责：

- **会话管理**：管理所有接入 BMC 的会话（Web、Redfish、CLI/SSH、KVM、VNC、SSO、板间通信等 9 种类型），维护会话生命周期（创建、心跳保活、超时退出、管理员踢出、配置变更强制下线）。
- **多后端认证**：支持本地密码认证、LDAP（最多 6 台域控制器）、Kerberos 票据认证、证书双向认证（含 OCSP/CRL 校验）、SSO token 认证，通过 `LocalAccountAuth` 策略控制认证方式的优先级和回退。
- **账户安全策略**：实现分级账户锁定机制（普通锁定/最大锁定，分别可配阈值和时长）、锁定计数器超时重置、弱密码字典检查、密码复杂度校验。
- **远程用户组管理**：支持 LDAP/Kerberos 远程用户组的新增/删除/配置，每组可绑定权限角色、登录规则和允许的登录接口。
- **板间通信认证**：通过 LLDP 报文验证板间通信合法性，结合证书认证和 IP 白名单，实现多板系统的安全互信。
- **IPMI 协议桥接**：注册 20+ 个 IPMI OEM 命令（用户认证、会话配置、LDAP 配置、双因素认证等），将 Redfish/MDB 资源树操作与 IPMI 传统协议互通。
- **密钥管理集成**：对接 KMC（Key Management Center）实现密钥热更新，LDAP 绑定密码等敏感字段使用密文存储，密钥轮换时自动更新密文。

该组件是 iam (v1) 的轻量化演进版本，将认证与会话管理的核心逻辑从 account 组件中独立出来，通过 MDS 框架的 D-Bus 接口对外暴露服务，供 Web UI、Redfish、SSH、KVM 等上层消费者调用。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| SessionService | 提供 | MDB/D-Bus | SessionService 资源接口，管理各类型会话的超时、模式（共享/独占）、最大会话数等配置 |
| Session | 提供 | MDB/D-Bus | 单个 Session 资源接口，暴露会话详情（用户名、IP、创建时间、认证类型、角色、权限等），支持 Delete 方法和 SessionDelete RPC |
| Authentication | 提供 | MDB/D-Bus | 认证配置与服务接口，提供 Authenticate RPC（统一认证入口），包含 RMCP 子接口（GenRakp2AuthCode、AuthRakp3、GenSik、GenRmcpAuthCode、CheckRmcpAuthCode）用于 IPMI RMCP+ 协议 |
| RMCP | 提供 | MDB/D-Bus | IPMI RMCP+ 协议认证子接口，包含密钥交换和消息认证码的生成/校验 |
| Sessions | 提供 | MDB/D-Bus | Sessions 集合资源接口，提供 NewSession、NewSessionBySSO、NewSessionByCert、NewVNCSession、NewRemoteConsoleSession、SessionHeartBeat、ValidateSession、DeleteAllSessions 等方法 |
| LDAP | 提供 | MDB/D-Bus | LDAP 全局配置资源接口，控制 LDAP 整体开关 |
| LDAPController | 提供 | MDB/D-Bus | LDAP 域控制器资源接口，配置单个域控制器地址、端口、证书校验、代理用户绑定等，含 SetBindDnPassword 方法 |
| Kerberos | 提供 | MDB/D-Bus | Kerberos 认证配置接口，含 KDC 地址/端口/Realm 配置，支持 ImportKeyTable 方法导入 keytab 文件 |
| RemoteGroups | 提供 | MDB/D-Bus | 远程用户组集合资源接口，支持 New 方法新增远程认证组，配置允许的登录接口 |
| RemoteGroup | 提供 | MDB/D-Bus | 单个远程用户组资源接口，配置组名/SID/角色/权限/登录规则/接口，支持 Delete 方法 |
| CertificateAuthentication | 提供 | MDB/D-Bus | 证书认证配置接口，含双向认证使能、OCSP 使能、板间认证使能及验证方式（None/LLDP/Static），支持 ManageInterChassisWhitelist 方法管理板间白名单 |
| IamApp | 导出 | Lua Module | Lua 模块导出，供 iam 主服务通过 `require 'iam_app'` 加载 |

所有 MDB 接口均挂载在 `/bmc/kepler/` 路径下：
- SessionService 类：`/bmc/kepler/SessionService/:SessionType`
- Session 类：`/bmc/kepler/SessionService/Sessions/:SessionId`
- Authentication 类：`/bmc/kepler/AccountService/Authentication`
- LDAP 类：`/bmc/kepler/AccountService/LDAP`
- LDAPController 类：`/bmc/kepler/AccountService/LDAP/LDAPController/:ControllerId`
- Kerberos 类：`/bmc/kepler/AccountService/Kerberos`
- RemoteGroups 类：`/bmc/kepler/AccountService/RemoteGroups`
- RemoteGroup 类：`/bmc/kepler/AccountService/RemoteGroups/:Id`
- CertificateAuthentication 类：`/bmc/kepler/AccountService/CertificateAuthentication`

此外，还通过 IPMI 协议注册了 20+ 个 OEM 命令：TestUserPassword、UserAuthentication、SetTwoFactorAuthState、GetTwoFactorAuthState、IpmiGetAuthToken、SetKvmKey、GetWebTimeOut、SetWebTimeOut、CheckVncPassword、DestorySSOToken、SetLdapHostAddr、GetLdapHostAddr、SetLdapDomain、GetLdapDomain、SetLdapEnabled、GetLdapEnabled、GetRemoteGroupConfiguration、SetRemoteGroupConfiguration、GetLdapConfiguration、SetLdapConfiguration、GetSessionMode、GetSessionTimeout、GetSessionMaxCount、SetSessionMode、SetSessionTimeout。

## 3. 内部模块

E:\openUBMC2\iam_lite\src\lualib\
    └── iam_app.lua  # [lua] 核心应用类，继承自 IamService，负责组件生命周期和全部业务编排

E:\openUBMC2\iam_lite\src\service\
    └── main.lua  # [lua] 服务入口，skynet 启动逻辑

E:\openUBMC2\iam_lite\gen\iam\
    └── service.lua  # [lua/auto-gen] 自动生成的 IamService 基类：MDB 对象注册、数据库/ORM 初始化、持久化对接、IPMI 命令注册框架
    └── client.lua   # [lua/auto-gen] 自动生成的外部接口订阅客户端
    └── orm_classes.lua  # [lua/auto-gen] ORM 映射类
    └── db.lua  # [lua/auto-gen] 数据库打开/初始化

E:\openUBMC2\iam_lite\gen\class\
    └── model.lua  # [lua/auto-gen] 所有 MDB 资源类的属性/方法/权限配置，以及 Impl* 回调注册函数

E:\openUBMC2\iam_lite\gen\class\types\
    └── *.lua  # [lua/auto-gen] 各资源类的持久化字段枚举/校验器

E:\openUBMC2\iam_lite\gen\iam\json_types\
    └── *.lua  # [lua/auto-gen] 各接口的数据类型定义（请求/响应结构体、校验器）

E:\openUBMC2\iam_lite\gen\iam\ipmi\
    └── ipmi.lua  # [lua/auto-gen] IPMI 命令定义集合
    └── cmds\*.lua  # [lua/auto-gen] 每个 IPMI 命令的请求/响应格式

E:\openUBMC2\iam_lite\mds\
    └── model.json  # [json] 所有 MDB 资源模型定义（路径、表名、属性、方法、权限、持久化配置）
    └── service.json  # [json] 服务描述（版本、依赖、外部接口订阅列表）
    └── types.json  # [json] 枚举和类型定义（SessionType、AuthType、OccupationMode、IpmiPrivilege 等）
    └── errors.json  # [json] 错误码定义（AuthorizationFailed、SessionTimeout、NoValidSession 等）
    └── ipmi.json  # [json] IPMI OEM 命令的协议格式定义（netfn/cmd/req/rsp）
    └── schema.json  # [json] JSON Schema

E:\openUBMC2\iam_lite\manufacture\
    └── default_datas.lua  # [lua] 出厂默认数据库初始数据

E:\openUBMC2\iam_lite\proto\
    └── datas.yaml  # [yaml] 默认配置数据（账户、角色、会话、LDAP 控制器等）

### iam_app.lua
- `IamApp:ctor()` :128 — 构造函数，执行配置更新、共享内存残留清理、各子服务 destroy 调用、持久化数据恢复注册（db_upgrade）
- `IamApp:init()` :147 — 初始化入口：依赖检查、RPC 方法注册、KMC 密钥更新回调注册、TaskManager 和 FileTransfer 创建、各子服务队列初始化、会话监控协程启动、用户锁定状态检查、IPMI 命令异步注册、ORM 管理对象启动、CSR 自发现适配、平滑重启/热复位接口注册、日志导出和配置导入导出入口注册、资源树信号监听、GC 回收协程
- `IamApp:subscribe_signal()` :212 — 监听 ManagerAccounts 密码修改信号，信号触发时删除对应用户的所有会话（避免旧凭证继续使用）
- `IamApp:collection_garbage_init()` :221 — 启动定时 GC 回收协程（每 2 分钟一次），控制 Lua 内存增长
- `IamApp:check_dependencies()` :231 — 加载 mds/service.json 解析外部依赖并在 D-Bus 总线上检查依赖服务是否存在
- `IamApp:recover_db(t_name, row)` :241 — 对接持久化数据恢复接口，用于断电/异常重启后从持久化存储恢复数据库表数据
- `IamApp:service_account_init()` :245 — 初始化账户域层：创建 role_cache（角色缓存）、account_cache（账户缓存）、authentication_config（认证配置）、account_lock（账户锁定）、login_rule_cache（登录规则缓存）、remote_groups_config（远程组配置）等 domain 对象的实例，再初始化对应的 MDB 接口代理
- `IamApp:service_authentication_init()` :263 — 初始化认证域层：创建 Authentication service、LDAP 配置/控制器集合、Kerberos 配置、远程组集合/服务、LDAP 认证服务、板间验证器、证书认证服务、access 服务，及其对应的 MDB 接口代理
- `IamApp:service_session_init()` :281 — 初始化会话域层：创建 SessionService（含板间验证器注入）、注册 Session/Sessions/SessionService 的 MDB 接口代理，并注册会话信号
- `IamApp:ipmi_interface_init()` :293 — 初始化 IPMI 接口层：创建 running_record、证书认证/会话/账户服务/认证/LDAP/远程组/ LDAP配置 的 IPMI 接口代理
- `IamApp:service_init()` :304 — 按「账户 -> 认证 -> 会话 -> IPMI」顺序调用上述 4 个初始化函数，返回服务就绪标志
- `IamApp:init_reboot()` :315 — 注册平滑重启回调（prepare/action/cancel），prepare 阶段等待密钥更新完成
- `IamApp:init_reset()` :327 — 注册热复位回调，prepare 阶段删除所有会话（所有类型、所有 IP 类型）
- `IamApp:on_reset_prepare()` :339 — 热复位准备：删除全部会话并记录日志
- `IamApp:on_reset_action()` :346 — 热复位执行：记录日志（无额外操作）
- *设计意图*：IamApp 是 iam_lite 的编排中枢，遵循「聚合根」模式。它不实现具体的认证/会话/账户逻辑，而是作为统一入口完成各 domain/service 子系统的生命周期管理（创建、依赖注入、初始化顺序控制），并负责组件级关注点（配置热更新、共享内存清理、持久化恢复、密钥更新、信号总线订阅）。这种设计使得核心业务逻辑（认证算法、会话状态机、账户锁定策略）可以分布在独立的 domain/service 模块中，IamApp 只需决定模块间的装配顺序和生命周期。

### main.lua
- `CMD.exit()` :20 — 服务退出时记录日志
- *设计意图*：main.lua 是 skynet 服务的标准启动入口。它设置 libiam 的 Lua 包路径（`/opt/bmc/lualib/libiam/`），启动 sd_bus（D-Bus 总线适配），用 `.uniqueservice` 确保 iam 服务全局唯一，通过 pcall 创建 IamApp 实例，注册 skynet dispatch 回调处理 CMD 消息。整体遵循 skynet 微服务框架的约定：启动入口 -> 唯一服务注册 -> 业务初始化 -> 事件循环。

### gen/iam/service.lua
- *设计意图*：这是 MDS 框架自动生成的基类文件。它通过 `model.json` 和 `types.json` 驱动生成所有 MDB 资源对象的注册代码（`mdb.register_object`）、数据库打开（`open_db`）、ORM 初始化、持久化客户端创建、自动创建顶层静态对象（Authentication、Sessions、LDAP、Kerberos、RemoteGroups、CertificateAuthentication）、IPMI 命令注册/注销辅助方法。IamApp 继承此类获得所有框架能力，只需覆盖 init() 并实现 Impl* 回调即可完成完整的服务实现。

## 4. 数据流

```
                       +-------------------+
                       |   Web / Redfish   |  (HTTP/HTTPS)
                       +--------+----------+
                                |
                       +--------v----------+
                       |   SSH / KVM/VNC   |  (TCP/TLS)
                       +--------+----------+
                                |
                       +--------v----------+
                       |  IPMI / RMCP+     |  (UDP)
                       +--------+----------+
                                |
                MDB/D-Bus 协议  |
                                v
                    +---------------------+
                    |   iam_lite (IamApp) |  统一入口
                    +---------+-----------+
                              |
          +-------------------+-------------------+
          |                   |                   |
          v                   v                   v
+---------+--------+ +--------+---------+ +-------+------------+
| SessionService   | | Authentication   | | CertificateAuth   |
| (会话管理域)      | | Service (认证域)  | | (证书认证域)       |
|                   | |                   | |                   |
| - 会话创建/验证   | | - 本地认证        | | - 证书解析/校验    |
| - 心跳/超时监控   | | - LDAP 认证       | | - OCSP 在线校验    |
| - 踢出/强制下线   | | - Kerberos 认证   | | - 板间 LLDP 验证   |
| - 共享/独占模式   | | - SSO Token 认证  | | - 白名单管理       |
| - 多类型策略      | | - 账户锁定/解锁   | | - 双向认证         |
+---------+--------+ +--------+---------+ +-------------------+
          |                   |
          |    domain 层      |
          v                   v
+---------+--------+ +--------+---------+
| account_cache    | | ldap_config      |
| role_cache       | | ldap_controller  |
| login_rule_cache | | kerberos_config  |
| account_lock     | | remote_group     |
| auth_config      | | inter_chassis    |
+------------------+ +------------------+
          |                   |
          v                   v
+---------------------------------------+
|         数据库 (SQLite)               |
|  t_session_service / t_sessions       |
|  t_authentication / t_ldap            |
|  t_ldap_controller / t_kerberos       |
|  t_remote_group / t_remote_groups     |
|  t_certificate_authentication         |
|  t_inter_chassis_whitelist            |
+---------------------------------------+
          |
          v
+---------------------------------------+
|  持久化存储 (persist_client)           |
|  备份/恢复 (db_upgrade)               |
+---------------------------------------+
```

**认证流程**:
```
Client Request (UserName + Password + Domain)
    |
    v
Sessions.NewSession / Authentication.Authenticate
    |
    v
IAMApp:register_rpc_methods() -> authentication_mdb:authenticate()
    |
    +---> 查询 account_cache (本地缓存命中)
    |        |
    |        +---> 命中 -> 获取账户信息(Enabled/Locked/Role/Password)
    |        +---> 未命中 -> 查询数据库 -> 填充缓存
    |
    +---> 本地密码校验 (根据 LocalAccountAuth 策略)
    |        |
    |        +---> LocalFirst: 先尝本地，失败则尝试远程
    |        +---> Enabled: 仅允许本地
    |        +---> Fallback: 先尝远程，失败则回退本地
    |        +---> Disabled: 仅允许远程
    |
    +---> 远程认证 (LDAP/Kerberos)
    |        |
    |        +---> ldap_authentication: 遍历6台LDAP控制器，匹配用户组
    |        +---> kerberos: Keytab 票据验证
    |
    +---> 账户锁定检查
    |        |
    |        +---> account_lock: 检查锁定状态、失败计数
    |        +---> 超阈值 -> 触发锁定 (AccountLockoutThreshold/MaxAccountLockoutThreshold)
    |
    +---> 返回: UserId, Privileges, RoleId, ExtraData
              |
              v
        创建 Session (SessionId/Token/CsrfToken)
              |
              v
        session_service: 注册会话，分配资源
              |
              v
        返回客户端: Token + CsrfToken + SessionId
```

**会话心跳与过期管理流程**:
```
session_service:session_monitor() [协程持续运行]
    |
    v
遍历所有活跃会话
    |
    +---> 检查最后活跃时间 vs SessionTimeout
    |        |
    |        +---> 超时 -> logout_type = SessionTimeout
    |                      删除会话 + 触发信号
    |
    +---> 检查绝对超时 (AbsoluteSessionTimeout)
    |        |
    |        +---> 超时 -> logout_type = SessionTimeout
    |                      删除会话 + 触发信号
    |
    +---> 休眠 1s -> 继续下一轮检查

Client 心跳请求:
    Sessions.SessionHeartBeat(SessionId, RemainActiveSeconds)
        |
        v
    session_service:update_session_active_time()
        |
        +---> 更新会话的最后活跃时间戳
```

## 5. 依赖关系

```
元依赖 (被 iam_lite 依赖的组件):
← class.types.types                     — 所有枚举类型定义（SessionType, AuthType, OccupationMode, RoleType 等）
← domain.account_lock                   — 账户锁定策略（阈值/时长/锁定计数器管理）
← domain.authentication_config          — 认证全局配置（LockoutDuration/Threshold/LocalAccountAuth）
← domain.cache.account_cache            — 账户信息缓存（内存加速，避免重复读库）
← domain.cache.account_service_cache    — 账户服务配置缓存
← domain.cache.login_rule_cache         — 登录规则缓存（IP/MAC/时间规则）
← domain.cache.role_cache               — 角色—权限映射缓存
← domain.certificate_authentication     — 证书认证逻辑（证书链校验、OCSP、白名单管理）
← domain.inter_chassis_whitelist.inter_chassis_validator — 板间通信 LLDP 校验器
← domain.kerberos_config                — Kerberos 配置域（KDC 地址/端口/Realm/Keytab）
← domain.ldap.ldap_controller_collection — LDAP 域控制器集合管理（6 台服务器的 CRUD）
← domain.ldap_config                    — LDAP 全局配置域
← domain.remote_group.remote_group_collection — 远程用户组集合管理
← domain.remote_groups_config           — 远程组全局配置
← iam.client                            — MDB 接口订阅客户端（信号回调注册）
← iam.ipmi.ipmi                         — IPMI 命令定义集合
← iam.json_types.Sessions               — 会话相关请求/响应的类型定义
← iam.service                           — 自动生成的 IamService 基类
← iam_core                              — 核心认证工具库（密码 hash、文件路径处理等）
← infrastructure.db_upgrade             — 数据库升级/持久化恢复

运行时外部依赖 (通过 MDB/D-Bus 订阅):
← bmc.kepler.AccountService.ManagerAccounts(:ManagerAccountId) — 用户信息订阅（UserName/RoleId/Privileges/Enabled/Locked 变更信号）
← bmc.kepler.AccountService.Role(:Id)              — 角色权限变更信号
← bmc.kepler.AccountService.Rule(:RuleId)          — 登录规则变更信号
← bmc.kepler.AccountService.LocalAccountAuthN      — 本地用户认证代理
← bmc.kepler.CertificateService.{Certificate,CA}   — 证书/CA 管理
← bmc.kepler.Systems.FruCtrl                       — 上下电状态与系统复位检测
← bmc.kepler.IpmiCore                              — IPMI 通道访问配置
← bmc.kepler.Managers.LLDPReceive                  — LLDP 报文接收（板间验证用）
← bmc.kepler.Managers.EthernetInterfaces.{Ipv4,Ipv6} — 网络接口信息
← bmc.kepler.Managers.SOC.Env                      — 多系统 system id
← bmc.kepler.Managers.FileTransfer                 — 文件传输服务
← bmc.kepler.TaskService.Task                      — 任务管理
← bmc.kepler.Managers.Security.TlsConfig.CipherSuit — TLS 密码套件配置
← bmc.kepler.MicroComponent.ConfigManage           — 配置兼容性管理

基础设施依赖:
← infrastructure.kmc_client              — KMC 密钥管理中心客户端
← infrastructure.iam_utils               — IAM 通用工具类
← infrastructure.ipmi_running_record     — IPMI 运行记录
← infrastructure.task_manager            — 异步任务管理器
← infrastructure.file_transfer           — 文件传输基础设施
← mc.mdb.mdb_service                     — MDB 服务框架
← mc.mdb.object_manage                   — MDB 对象管理
← mc.orm.object_manage                   — ORM 对象管理
← mc.service_app_base                    — 服务基类
← persistence.persist_client_lib         — 持久化客户端
← skynet                                 — skynet 微服务框架

下游消费者 (consumed_by):
- account           — 用户账户管理组件，通过 Authenticate RPC 和 ManagerAccounts 信号与 iam_lite 交互
- redfish_service   — Redfish REST API 服务，调用 NewSession/ValidateSession/SessionDelete/NewSessionByCert
- web_server        — Web UI 前端，调用 NewSession（Web 类型）/ValidateSession/SessionHeartBeat
- ssh_service       — SSH 服务，调用 NewRemoteConsoleSession（CLI 类型）/ValidateSession
- kvm_service       — KVM 远程控制台服务，调用 NewRemoteConsoleSession（KVM 类型）/SetKvmKey
- rmcpd             — IPMI RMCP+ 协议守护进程，调用 GenRakp2AuthCode/AuthRakp3/GenSik
- ipmi_core         — IPMI 协议核心，通过注册的 IPMI 命令调用各配置和认证接口
- bmc_network       — 网络管理，调用板间认证接口进行跨板验证
- maintenance       — 维护工具，调用 GetCLISessionList/DeleteAllSessions 进行运维操作
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| SessionService.SessionType | None | Enum | 会话类型主键，枚举值：GUI(0), Redfish(1), CLI(2), SSO(3), KVM(4), VNC(5), KVM_VMM(6), VIDEO(7), INTER_CHASSIS(8), All(255) |
| SessionService.SessionModeDB | None | Enum | 会话占用模式（持久化字段），Shared(0)=共享模式允许多用户，Exclusive(1)=独占模式仅允许一个会话 |
| SessionService.SessionTimeout | 见出厂数据 | U32 | 各类型会话超时时间(秒)，GUI:300, Redfish:300, CLI:900, SSO:60, KVM:3600, VNC:3600, VIDEO:600, INTER_CHASSIS:1200 |
| SessionService.SessionMaxCount | 见出厂数据 | U32 | 各类型会话最大并发数，GUI:4, Redfish:10, CLI:10, SSO:1, KVM:2, VNC:5, VIDEO:1, INTER_CHASSIS:4 |
| SessionService.ServiceEnabled | True | Boolean | 会话服务总开关（只读） |
| Authentication.AccountLockoutDuration | 300 | S32 | 账户锁定时长(秒)，范围 60~86400 |
| Authentication.AccountLockoutThreshold | 5 | S32 | 允许的最大连续登录失败次数，范围 0~255 |
| Authentication.MaxAccountLockoutDuration | 1800 | S32 | 最大锁定时长(秒)，范围 1800~86400 |
| Authentication.MaxAccountLockoutThreshold | 6 | S32 | 最大锁定的失败次数阈值，范围 6~255 |
| Authentication.AccountLockoutCounterResetAfter | 300 | S32 | 失败计数器重置时间(秒)，范围 0~1800 |
| Authentication.LocalAccountAuth | LocalFirst | String | 本地认证策略，枚举：Disabled, Enabled, Fallback, LocalFirst |
| Authentication.DoubleCertificationEnable | False | Boolean | 双向认证使能 |
| Authentication.CertificateAuthenticationEnable | False | Boolean | 证书认证使能 |
| Authentication.Id | None | U8 | 因持久化需要而添加，无实际作用，Authentication仅有一条数据 |
| Sessions.ValidateSsoClient | False | Boolean | SSO 客户端验证使能 |
| Sessions.SsoEnabled | True | Boolean | SSO 功能总开关 |
| Sessions.AbsoluteSessionTimeoutEnabled | False | Boolean | 绝对超时使能，启用后无论是否有心跳，到达绝对超时即强制下线 |
| Sessions.AbsoluteSessionTimeout | 86400 | U32 | 绝对超时时长(秒)，范围 30~86400 |
| Sessions.Id | None | S32 | 持久化ID, 全局唯一, 因持久化需要而添加, 无实际作用 |
| LDAP.Enabled | True | Boolean | LDAP 全局使能开关 |
| LDAP.Id | None | S32 | 持久化ID，全局唯一，因持久化需要而添加，无实际作用 |
| LDAPController.Id | None | U32 | 主键，LDAP域控制器ID（1~6） |
| LDAPController.Enabled | True | Boolean | 单个 LDAP 控制器使能 |
| LDAPController.HostAddr | None | String | LDAP 服务器地址，不可为空 |
| LDAPController.Port | 636 | S32 | LDAP 服务器端口，LDAPS 默认 636 |
| LDAPController.UserDomain | None | String | 用户域，不可为空 |
| LDAPController.Folder | None | String | LDAP 搜索起始路径（Base DN），不可为空 |
| LDAPController.BindDN | None | String | 代理用户绑定 DN，不可为空 |
| LDAPController.CertVerifyEnabled | True | Boolean | 证书校验使能 |
| LDAPController.CertVerifyLevel | 2 | U8 | 证书校验级别（0-4），2=DEMAND 级别 |
| LDAPController.LdapVer | 3 | U8 | LDAP版本，默认固定为3 |
| LDAPController.BaseDN | None | String | 基准目录（和Folder值一样） |
| LDAPController.BindDNPsw | None | String | 代理用户密码，敏感字段，KMC 加密存储 |
| LDAPController.Scope | sub | String | LDAP 搜索范围，默认固定为 sub |
| LDAPController.TimeLimit | 2 | S32 | LDAP连接时间限制，默认固定为2 |
| LDAPController.BindTimeLimit | 2 | S32 | LDAP绑定时间限制，默认固定为2 |
| LDAPController.CRLVerificationEnable | False | Boolean | 证书吊销列表验证使能 |
| Kerberos.Enabled | True | Boolean | Kerberos 使能开关 |
| Kerberos.Address | None | String | KDC 服务器地址 |
| Kerberos.Port | 88 | S32 | KDC 端口，默认 88 |
| Kerberos.Realm | None | String | Kerberos Realm 名称 |
| Kerberos.Id | None | U8 | 持久化ID，全局唯一，因持久化需要而添加，无实际作用 |
| RemoteGroupsDB.Id | None | U8 | 因持久化需要而添加,无实际作用,RemoteGroups仅有一条数据 |
| RemoteGroupsDB.AllowedLoginInterfaces | 137 | U32 | 远程组允许的登录接口位掩码（0-web, 1-SNMP, 2-IPMI, 3-SSH, 4-SFTP, 6-Local, 7-Redfish），默认 137 = Web+SSH+Redfish |
| RemoteGroup.Id | None | U32 | 主键，远程认证组ID |
| RemoteGroup.ControllerInnerId | None | U32 | 每个控制器中的组序号 |
| RemoteGroup.GroupType | None | U8 | 远程组类型：0=LDAP组，1=Kerberos组 |
| RemoteGroup.SID | None | String | 组安全标识符，不可为空 |
| RemoteGroup.Name | None | String | 组名称，不可为空 |
| RemoteGroup.UserRoleId | None | U8 | 绑定的角色ID（2=CommonUser, 3=Operator, 4=Administrator），不可为空 |
| RemoteGroup.Folder | None | String | 组搜索路径 |
| RemoteGroup.PermitRuleIds | [] | String[] | 组登录规则，资源树上以 string[] 存储（"Rule1", "Rule2" 等） |
| RemoteGroup.LoginInterface | [] | String[] | 组允许的登录接口列表（"Web", "SSH", "Redfish" 等） |
| RemoteGroup.Domain | None | String | 组域，当前未见使用，先保留避免问题，默认NULL |
| RemoteGroup.Privilege | None | U8 | 组权限，0-DEFAULT,2-USER,3-OPERATOR,4-ADMIN,15-NO_ACCESS |
| RemoteGroup.PrivilegeMask | None | U32 | 组权限掩码，当前未见使用，先保留避免问题，默认 0xffffffff |
| RemoteGroup.PermitRuleIdsDB | None | U8 | 组登录规则（持久化位掩码），规则1-1，规则2-2，规则3-4，组装规则0~7 |
| RemoteGroup.LoginInterfaceDB | None | U8 | 组登录接口（持久化位掩码），默认10001001全开启（0-web，3-ssh，7-redfish） |
| CertificateAuthentication.Enabled | False | Boolean | 证书认证使能 |
| CertificateAuthentication.OCSPEnabled | False | Boolean | 联机证书状态协议(OCSP)使能 |
| CertificateAuthentication.InterChassisAuthEnabled | False | Boolean | 板间通信认证使能 |
| CertificateAuthentication.InterChassisValidation | LLDP | String | 板间通信验证方式，枚举：None, LLDP, Static |
| CertificateAuthentication.Id | None | U8 | 因持久化需要而添加，无实际作用，CertificateAuthentication仅有一条数据 |
| InterChassisWhitelist.Type | None | String | 白名单类型（当前仅 "IP"） |
| InterChassisWhitelist.Id | None | U8 | 白名单ID |
| InterChassisWhitelist.Item | None | String | 白名单条目（IP 地址） |

## 7. 已实现创新点

1. **[PATENT:unified-session-model]** 统一多类型会话模型：将 Web、Redfish、CLI(SSH)、SSO、KVM、VNC、KVM_VMM、VIDEO、INTER_CHASSIS 共 9 种异构会话统一建模为 Session 资源，每种类型独立配置超时时间、共享/独占占用模式和最大会话数。这种「按类型分层策略」的设计避免了为每种协议单独实现一套会话管理的冗余，同时灵活适配了不同协议的安全需求（如 SSO 短超时独占，Redfish 长超时共享）。

2. **[PATENT:multi-backend-auth-chain]** 可插拔多后端认证链：通过 `LocalAccountAuth` 策略（Disabled/Enabled/Fallback/LocalFirst）控制认证流程中的后端选择顺序，支持本地密码、6 台 LDAP 域控制器、Kerberos KDC 和证书认证 4 类后端。认证链根据策略自动路由：LocalFirst 先本地后远程，Fallback 先远程后本地，且 LDAP 域控制器间支持自动匹配（ldap_auto_match）和手动指定两种模式。

3. **[PATENT:sso-token-reuse-detection]** SSO Token 防重登与强踢机制：当用户密码被修改时，通过订阅 ManagerAccounts 密码变更信号，自动清理该用户的所有现有会话（ForceLogoutType=AccountConfigChange），杜绝旧凭证或旧 token 被继续使用的安全漏洞。同时支持 SessionRelogin（异地登录强制踢出前一会话）和 SessionKickout（管理员主动踢出）等多种强制退出模式，每种模式向客户端返回不同的错误码。

4. **[PATENT:tiered-account-lockout]** 分级账户锁定机制：实现普通锁定（AccountLockoutThreshold + AccountLockoutDuration）和最大锁定（MaxAccountLockoutThreshold + MaxAccountLockoutDuration）两级阈值，支持失败计数器超时自动重置（AccountLockoutCounterResetAfter），防止暴力破解的同时避免合法用户被永久锁定。锁定状态通过定时协程批量检查（foreach_check_user_lock_status），兼顾实时性和效率。

5. **[PATENT:kmc-hot-key-rotation]** KMC 密钥热更新机制：LDAP 绑定密码等敏感配置以 KMC 密文存储。在 IamApp:init() 中注册 KMC 密钥更新回调，当密钥管理中心完成密钥轮换后，通过 `ldap_crypt_password_update` 信号链自动触发所有 LDAP 域控制器的密文更新（用新密钥重新加密），全程无需重启服务，也不断开现有会话。

6. **[PATENT:inter-chassis-lldp-cert-auth]** 基于 LLDP 的板间证书认证：板间通信认证支持三种验证模式（None/LLDP/Static），通过订阅 LLDP 报文获取对端设备标识并与证书信息比对，结合 IP 白名单（InterChassisWhitelist 表）实现多维度的板间身份验证。白名单支持动态增删（ManageInterChassisWhitelist 方法），避免静态配置文件方式的运维复杂度。

7. **[PATENT:dual-layer-cache-identity]** 双层缓存身份体系：domain 层维护 4 个专用缓存（account_cache/role_cache/login_rule_cache/account_service_cache），缓存层与 MDB 接口层分离。缓存订阅资源树信号自动失效（如角色变更 -> role_cache 刷新 -> 所有使用该角色的会话权限即时更新），避免读操作穿透到数据库，同时保证缓存一致性。

8. **[PATENT:mds-framework-lite-pattern]** MDS 框架 Lite 组件模式：iam_lite 是验证「MDS 框架代码生成 + 手写业务编排」模式的典型范例。model.json/types.json/ipmi.json 规范驱动生成了 gen/class/model.lua、gen/iam/service.lua、gen/iam/json_types/*.lua、gen/class/types/*.lua 等大量样板代码，业务开发者仅需手写 `src/lualib/iam_app.lua`（~630 行）完成子服务装配、生命周期钩子和 RPC 回调实现。自动生成代码量约 2000+ 行，手写代码量约 630 行，代码生成率达 75% 以上。

9. **[PATENT:session-lifecycle-fsm]** 会话生命周期状态机：会话退出原因定义了完整的状态转移路径（SessionLogout / SessionTimeout / SessionKickout / SessionRelogin / AccountConfigChange / BMCConfigChange），每种退出原因对应不同的触发条件和客户端响应码，方便上层应用根据退出类型进行差异化处理（如友好超时提示 vs. 被踢提示 vs. 密码变更提示）。

10. **[PATENT:db-upgrade-recovery]** 数据库升级与持久化恢复机制：在 ctor() 阶段注册 `db_upgrade` 对象，将运行时 SQLite 数据库和持久化备份数据库绑定。当系统从异常掉电或固件升级中恢复时，通过 `recover_db(t_name, row)` 接口逐表恢复持久化数据，确保认证配置和会话信息不丢失。

## 8. 设计局限与改进方向

1. **LDAP 域控制器数量硬编码**：当前 LDAP 域控制器固定为 6 台（出厂数据中预置了 6 条记录），无法动态扩展。改进方向：支持动态数量的域控制器注册，通过 `LDAPController` 的 New/Delete 方法让用户按需添加删除，类似 RemoteGroup 的设计模式。

2. **Persist ID 冗余字段**：Authentication.Id、Sessions.Id、LDAP.Id、Kerberos.Id、RemoteGroupsDB.Id、CertificateAuthentication.Id 等字段均标记为"因持久化需要而添加，无实际作用"。这些字段是 MDS 框架持久化机制的设计约束（要求每张表必须有主键），建议框架层面支持"无主键单行表"或"隐式自增主键"，消除业务层需要维护的冗余字段。

3. **RemoteGroup 的 PrivilegeMask/Domain 字段未使用**：RemoteGroup 表中的 PrivilegeMask（组权限掩码）、Domain（组域）字段当前的描述均为"当前未见使用，先保留避免问题"。这些字段增加了数据模型的理解成本，建议明确其使用场景并激活，或在确认无规划后从 schema 中移除。

4. **会话数据仅存内存（共享内存/数据库）**：虽然 Sessions 有持久化表（t_sessions），但会话的运行时数据主要存储在共享内存中。断电或服务崩溃时，无法准确还原会话状态（如哪些会话仍然有效），可能导致重启后会话残留。改进方向：引入会话脏数据标记 + 定期持久化快照，或在重启时对残留会话执行批量清理。

5. **认证串行链路缺乏并发优化**：当 LocalAccountAuth 策略为 Fallback 或 LocalFirst 时，认证链串行执行（先试本地 -> 失败后再试远程）。对于远程认证耗时较长的场景（如 LDAP 网络超时 2s），会显著增加登录等待时间。改进方向：支持可配置的并发认证策略，本地和远程同时尝试，取最先成功的结果。

6. **缺少会话滑动平均负载统计**：当前会话监控（session_monitor 协程）仅检查超时，缺少对所有活跃会话的数量/类型分布的统计和告警。在大规模部署场景下，运维人员无法感知会话趋近上限。改进方向：通过 MDB 属性暴露会话统计指标（各类型当前连接数/峰值/拒绝次数），并通过 Events 接口上报告警。

7. **IPMI 命令注册在 init 时一次性完成**：所有 IPMI 命令在 fork_once 协程中注册。如果某个 IPMI 模块未就绪（如 LDAP 配置尚未从持久化恢复），命令注册会失败且无重试机制。改进方向：IPMI 命令注册应支持延迟绑定或按需懒注册，命令调用时再检查后端是否就绪。

8. **弱密码字典更新期间阻塞认证**：从错误定义可知，弱密码字典导入/导出过程中（WEAK_PWDDICT_IN_PROCESS）不允许同时执行密码校验。这个设计简化了并发控制，但在字典更新耗时较长时会影响正常登录。改进方向：对密码字典使用 Copy-on-Write 或双缓冲技术，字典更新期间使用旧版本继续服务认证请求。

9. **板间通信白名单仅支持 IP 类型**：InterChassisWhitelist.Type 字段虽然设计了扩展性，但目前实际仅支持 "IP" 类型。改进方向：扩展支持域名、证书序列号、MAC 地址等更多类型的白名单条目，满足复杂网络拓扑下的板间认证需求。

10. **缺少会话审计日志的精细化配置**：当前会话创建/删除/退出事件虽有操作日志（operation_logger.proxy 包裹），但缺少细粒度的审计开关（如按会话类型决定是否记录、是否记录失败的认证尝试）。改进方向：增加会话审计级别配置，支持按策略过滤和抽样。
