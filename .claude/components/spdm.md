---
component: spdm
layer: mds_framework
category: 工具/适配
deps: [certificate, class.types.types, common.h, component_integrity.h, context_config.h, cstdint, cstdlib, ctime, domain.certificate, domain.component_integrity, hal, industry_standard, mctp_lib, libspdm, mc.class, mc.logging, mc.mdb.object_manage, mc.mdb.micro_component.reboot, mc.signal, mc.singleton, messages.base, messages.custom, openssl, spdm.service, utils.core]
consumed_by: [Chassis管理组件, 安全合规审计组件, RoT信任链管理, Web/Redfish安全面板, 固件完整性监控]
primary_lang: [lua, c/cpp]
oneliner: SPDM请求端组件，通过MCTP与RoT设备通信，完成挑战认证、证书获取解析和组件度量采集
---

# spdm --- SPDM 请求端组件，负责与 RoT 设备的安全通信、认证与度量采集

## 1. 职责概述

spdm 组件是 openUBMC 中实现 DMTF SPDM（Security Protocol and Data Model）协议请求端（Requester）的核心组件。它通过 MCTP（Management Component Transport Protocol）传输层与服务器主板上的 RoT（Root of Trust）设备（如 BMC、BIOS、CPLD 等可信任组件）建立安全通信通道，完成以下关键安全操作：

1. **硬件组件发现**：通过 D-Bus 信号监听 `SpdmComponent` 配置对象的动态接入，自动识别主板上的 SPDM 能力设备，解析其 BDF（Bus/Device/Function）物理地址并建立 MCTP 端点。
2. **SPDM 会话建立**：基于 libspdm 开源库封装 SPDM 1.2 协议栈，完成 VERSION/CAPABILITY/ALGORITHM 协商，建立请求端-响应端安全上下文。
3. **证书获取与解析**：通过 GET_DIGEST/GET_CERTIFICATE 命令从响应端获取 X.509 证书链，利用 OpenSSL 解析 DER 编码的证书字段（Subject、Issuer、SerialNumber、KeyUsage、Fingerprint 等）。
4. **挑战-应答认证**（CHALLENGE_AUTH）：使用获取的证书公钥对响应端执行挑战认证，验证设备身份合法性。
5. **度量采集**（GET_MEASUREMENTS）：获取响应端固件的可信度量记录（measurements），包括单个度量值和签名度量集，用于建立硬件信任链。
6. **MDB 资源同步**：将认证结果、证书信息、完整性度量数据通过信号驱动机制自动同步到 MDB 数据模型中，对外暴露 TrustedComponent、ComponentIntegrity、MeasurementSet、SPDMMeasurement、TrustedComponentCertificate 五类 D-Bus 资源。

该组件采用"**Lua 业务编排 + C++ 协议引擎**"的双层架构：Lua 层负责对象生命周期、服务编排、MDB 同步和 RPC 分发；C++ 层（luaclib）封装 libspdm 协议栈，提供 SPDM 上下文管理、证书解析和 MCTP 传输抽象。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| TrustedComponent | 提供 | MDB/D-Bus | 可信任组件资源，含 Name/Type/TargetComponent 属性，路径 `/bmc/kepler/Chassis/:ChassisId/TrustedComponents/:DeviceName` |
| ComponentIntegrity | 提供 | MDB/D-Bus | 组件完整性资源，含 Type/Version/LastUpdated 属性，关联 MeasurementSet |
| MeasurementSet | 提供 | MDB/D-Bus | 度量集资源，含 Specification/SummaryType/SummaryHashAlgorithm/SummaryHash 属性，提供 SPDMGetSignedMeasurements 方法 |
| SPDMMeasurement | 提供 | MDB/D-Bus | 单条度量记录，含 Index/HashAlgorithm/MeasurementType/Measurement/LastUpdated/PartofSummaryHash/SecurityVersionNumber |
| Certificate | 提供 | MDB/D-Bus | 证书资源，位于 TrustedComponentCertificate 路径下，含 CertificateType/Fingerprint/Issuer/Subject/SerialNumber/KeyUsage 等完整证书字段 |
| m | 导出 | Lua Module | 通用工具函数模块（base64_encode, hex_to_bytes），见 E:/openUBMC2/spdm/src/lualib/common.lua |
| app | 导出 | Lua Module | SPDM 应用主类，继承 spdm_service，管理服务生命周期和组件编排，见 E:/openUBMC2/spdm/src/lualib/spdm_app.lua |
| certificate | 导出 | Lua Module | 证书领域对象，封装单个证书的完整信息，见 E:/openUBMC2/spdm/src/lualib/domain/certificate.lua |
| component_integrity | 导出 | Lua Module | 组件完整性领域对象，管理度量集和度量记录，见 E:/openUBMC2/spdm/src/lualib/domain/component_integrity.lua |
| measurement | 导出 | Lua Module | 单条度量记录领域对象，见 E:/openUBMC2/spdm/src/lualib/domain/measurement.lua |
| singleton(responder) | 导出 | Lua Module | SPDM 响应端抽象，一对多管理其 TrustedComponent 和 ComponentIntegrity，见 E:/openUBMC2/spdm/src/lualib/domain/responder.lua |
| singleton(responder_collection) | 导出 | Lua Module | 响应端集合管理器，按 chassis_id/device_name 二级索引管理所有 Responder，提供信号发射，见 E:/openUBMC2/spdm/src/lualib/domain/responder_collection.lua |
| trusted_component | 导出 | Lua Module | 可信任组件领域对象，管理其下的证书集合，见 E:/openUBMC2/spdm/src/lualib/domain/trusted_component.lua |
| singleton(spdm_auth) | 导出 | Lua Module | SPDM 认证编排服务，串联 context 初始化、连接建立、挑战认证、度量采集全流程，见 E:/openUBMC2/spdm/src/lualib/service/spdm_auth.lua |
| singleton(spdm_component_collection) | 导出 | Lua Module | 硬件组件发现与注册中心，监听配置变更并触发认证流程，见 E:/openUBMC2/spdm/src/lualib/interface/discovery/spdm_component_collection.lua |
| c_spdm_component | 导出 | Lua Module | 单个 SPDM 硬件组件描述，封装 DeviceName/Position/BDF/Eid/Phyaddr 等 CSR 属性，见 E:/openUBMC2/spdm/src/lualib/interface/discovery/spdm_component_manager.lua |
| singleton(certificate_mdb) | 导出 | Lua Module | 证书 MDB 同步器，监听 cert_added 信号写入 MDB，见 E:/openUBMC2/spdm/src/lualib/interface/mdb/certificate_mdb.lua |
| singleton(component_integrity_mdb) | 导出 | Lua Module | 组件完整性 MDB 同步器，监听 integrity_added 信号写入 MDB，见 E:/openUBMC2/spdm/src/lualib/interface/mdb/component_integrity_mdb.lua |
| singleton(measurement_mdb) | 导出 | Lua Module | 度量记录 MDB 同步器，监听 measurement_added 信号写入 MDB，见 E:/openUBMC2/spdm/src/lualib/interface/mdb/measurement_mdb.lua |
| singleton(trusted_component_mdb) | 导出 | Lua Module | 可信任组件 MDB 同步器，监听 component_added 信号写入 MDB，见 E:/openUBMC2/spdm/src/lualib/interface/mdb/trusted_component_mdb.lua |
| singleton(mctp_callbacks) | 导出 | Lua Module | MCTP 传输回调注册与管理，连接 D-Bus 与 libspdm 的消息收发，见 E:/openUBMC2/spdm/src/lualib/infrastructure/callback/mctp_callbacks.lua |

## 3. 内部模块

E:\openUBMC2\spdm\src\luaclib\certificate/
    ├── Certificate.cpp  # 单张 X.509 证书模型，从 DER 数据解析出主题/颁发者/序列号/指纹/密钥用法/有效期等完整证书信息，支持写入 /dev/shm 临时文件供 OpenSSL 解析
    ├── CertificateCollection.cpp  # 证书集合管理器，维护 8 个槽位（slot 0-7）的证书数组，封装 GetDigests（获取摘要掩码）和 GetCertificate（获取指定槽位证书链）两个 SPDM 命令
    └── CertificateParser.cpp  # 基于 OpenSSL 的 X.509 DER 证书解析器，映射 X509_NAME 字段到 CertInfo 结构体，提取公钥、指纹（SHA-256）、密钥长度、KeyUsage 位掩码

E:\openUBMC2\spdm\src\luaclib\common/
    ├── Capability.cpp  # SPDM 能力集配置，定义了请求端能力标志（CERT_CAP/CHAL_CAP/HBEAT_CAP）、度量规格（DMTF）、非对称算法（RSA2048/3072/4096）、哈希算法（SHA256/384/512），并提供能力到字符串的映射
    └── Common.cpp  # 通用工具函数，包括 ASN.1 时间转换（GetAsnDate）、十六进制字符串与字节数组互转（ConvertStringToBytes/ConvertBytesToString）、base64 编码

E:\openUBMC2\spdm\src\luaclib\include/
    ├── common.h  # 全组件公共头文件，引入 OpenSSL/iostream/vector/map 等标准库，定义 RET_OK/RET_ERR 常量和 base64 编解码工具函数签名
    ├── component_integrity.h  # 组件完整性 C++ 模型，存储 Type/Version/LastUpdated，持有 MeasurementSet 指针，提供 InitBaseMeasurements 初始化基础度量
    ├── context_config.h  # SPDM 上下文配置（能力集/算法/版本常量），包含 CAPABILITY_FLAG、MEASUREMENT_SPEC、ASYM_ALGO、HASH_ALGO 宏定义，以及 GetCapabilityString 工具函数
    ├── responder.h  # SPDM 响应端 C++ 模型，封装 spdm_context 生命周期管理，支持 NewSpdmCtx→InitSpdmCtx→InitConnection→GetDigests→GetCertificate→ChallengeAuth→InitMeasurements→GetSignedMeasurement 完整协议流程
    ├── spdm_command_impl.h  # libspdm 请求端 API 的直接封装层，提供 CheckContext/InitContext/InitSpdmConnection/GetDigest/GetCertificate/ChallengeAuth/GetMeasurement 等 17 个薄封装函数
    └── trusted_component.h  # 可信任组件 C++ 模型，持有 CertificateCollection 指针，存储组件的 Name/Type/InventoryPath

E:\openUBMC2\spdm\src\luaclib\include\certificate/
    ├── certificate.h  # Certificate 类定义，包含完整的证书字段（digest/certificateType/issuer/subject/keyUsage/serialNumber/validNotBefore/validNotAfter/publicKey 等）和 InitCertificateInfo 初始化方法
    ├── certificate_collection.h  # CertificateCollection 类定义，持有 8 槽位 Certificate 数组，提供 GetDigests 和 GetCertificate SPDM 命令封装
    └── certificate_parser.h  # 证书解析器头文件，定义 CertificateType/CertificateUsageType 枚举、CertInfo/CertificateInfo 结构体、NidMap（OpenSSL NID 到字段映射）和 KeyUsageMap

E:\openUBMC2\spdm\src\luaclib\include\luafilter/
    ├── l_callbacks.h  # Lua/C++ 回调桥接层，为每个 device_name 维护线程安全的 send_recv_cb（Lua function 引用），支持 C++ 层通过静态方法调用 Lua 层的 MCTP 收发回调
    ├── l_certificate.h  # Certificate 到 Lua table 的序列化适配器，将 C++ Certificate 对象转为 Lua 可读的字段表
    ├── l_integrity.h  # ComponentIntegrity 到 Lua table 的序列化适配器
    ├── l_measurement.h  # 单条 Measurement 到 Lua table 的序列化适配器
    ├── l_measurement_set.h  # MeasurementSet 到 Lua table 的序列化适配器
    ├── l_responder_collection.h  # ResponderCollection 到 Lua 的完整桥接层，将所有 Responder 操作方法（new_responder/init_spdm_ctx/get_digests/get_certificate/challenge_auth/init_measurements/get_signed_measurement 等）暴露给 Lua
    └── l_signed_measurement.h  # 签名度量结果到 Lua table 的序列化适配器

E:\openUBMC2\spdm\src\luaclib\include\measurements\
    └── measurement_set.h  # 度量集 C++ 模型，存储 Specification/SummaryType/SummaryHashAlgorithm/SummaryHash/MeasurementCount，维护 measuremnt map，封装 GetMeasurementSet（取全量）/GetSubMeasurements（单条）/GetSignedMeasurement（签名度量）三个 SPDM 命令

E:\openUBMC2\spdm\src\luaclib\include\transfer\
    ├── mctp_transfer.h  # MCTP 传输实现类，继承 MsgTransfer，定义 MCTP 消息最大尺寸（0x1200）、传输头/尾大小（各 64 字节），实现 EncodeMessage/DecodeMessage/DeviceSendMessage/DeviceReceiveMessage 和缓冲区管理
    └── msg_transfer.h  # 消息传输抽象基类，定义传输类型常量（MCTP/TCP/EMU），声明编解码/收发/缓冲区管理的纯虚接口，维护 sendReceiveBuffer 和 scratchBuffer 生命周期

E:\openUBMC2\spdm\src\luaclib\measurement\
    └── MeasurementSet.cpp  # 度量集实现，调用 libspdm_get_measurement 获取全量度量记录，逐条解析为 Measurement 结构（类型/哈希算法/哈希值/安全版本号）

E:\openUBMC2\spdm\src\luaclib\protocol\
    └── SpdmCommandImpl.cpp  # libspdm 请求端 API 的薄封装实现，17 个函数直接委托调 libspdm_* 函数，提供统一的错误处理和日志输出

E:\openUBMC2\spdm\src\luaclib\responder\
    ├── ComponentIntegrity.cpp  # 组件完整性实现，InitBaseMeasurements 调用 MeasurementSet 的 GetMeasurementSet 和 GetSubMeasurements
    ├── Responder.cpp  # 响应端核心实现：上下文内存分配/初始化/配置能力集和算法/传输层注册/连接建立/摘要获取/证书获取/挑战认证/度量初始化
    ├── ResponderCollection.cpp  # 响应端集合 C++ 实现，维护 vector<Responder>，按 deviceName 查找与操作
    └── TrustedComponent.cpp  # 可信任组件 C++ 实现，构造函数中创建 CertificateCollection

E:\openUBMC2\spdm\src\luaclib\service\
    └── SpdmLuaLib.cpp  # luaclib 入口，luaopen_spdm_core 注册所有 C++ 类到 Lua：LCertificate、LMeasurementSet、LMeasurement、LSignedMeasurement、LComponentIntegrity、LCallbacks、ResponderCollection

E:\openUBMC2\spdm\src\luaclib\transfer\
    ├── LCallbacks.cpp  # 回调桥接实现，set_send_recv_cb 注册回调到 cb_map（按 device_name 索引），send_recv 静态方法通过 mutex 加锁执行 Lua 回调完成 MCTP 消息收发
    ├── MctpTransfer.cpp  # MCTP 传输实现：DeviceSendMessage 调用 LCallbacks::send_recv 发送并同步接收；DeviceReceiveMessage 将上次收到的数据拷贝到 libspdm 提供的缓冲区；RegisterFunctions 注册 6 个回调函数到 libspdm 上下文并分配 scratchBuffer
    └── MsgTransfer.cpp  # 消息传输基类析构实现，释放 scratchBuffer

E:\openUBMC2\spdm\src\lualib\
    ├── cert_config.lua  # 证书配置：定义 KeyUsage 位掩码到枚举值的映射表（DigitalSignature/NonRepudiation/KeyEncipherment 等 9 种用途）
    ├── common.lua  # Lua 端通用工具：base64_encode（手工实现 3 字节到 4 字符的 Base64 编码）、hex_to_bytes（十六进制字符串转字节串）
    ├── skynet_config.lua  # 服务配置：定义 SERVICE_NAME = ".spdm"（skynet 进程内唯一服务名）
    └── spdm_app.lua  # SPDM 应用主类，继承 spdm_service，作为服务编排入口；负责初始化 MDB 同步器、MCTP 回调注册、组件发现监听、RPC 方法注册、热重启生命周期管理

E:\openUBMC2\spdm\src\lualib\domain\
    ├── certificate.lua  # 证书领域对象：从 C++ 返回的 table 转换并保存完整证书信息（16 个字段）
    ├── component_integrity.lua  # 组件完整性领域对象：存储完整性元信息和度量集信息，维护 measurement_set 索引表，提供 add_measurement 按 index 添加度量
    ├── measurement.lua  # 单条度量领域对象：封装 index/hash_algo/type/measurement/last_updated/part_of_summary_hash/security_version_number
    ├── responder.lua  # SPDM 响应端领域对象：按 chassis_id 和 device 标识，关联一个 TrustedComponent 和多个 ComponentIntegrity（按 ID 索引），提供 new_component/new_integrity/get_measurement
    ├── responder_collection.lua  # 响应端集合管理器（单例）：按 {chassis_id: {device_name: responder}} 二级索引管理所有响应端；发射 4 个信号（component_added/integrity_added/measurement_added/cert_added）驱动 MDB 同步；提供 get_signed_measurement 方法支持 RPC 调用
    └── trusted_component.lua  # 可信任组件领域对象：关联 chassis/device/inventory_path/type，管理 slot_id 索引的 cert_collection，支持 add_certificate 追加/替换

E:\openUBMC2\spdm\src\lualib\infrastructure\callback\
    └── mctp_callbacks.lua  # MCTP 回调管理器（单例）：register_dbus 保存 D-Bus 连接句柄；register_mctp_send_recv_cb 为每个 SPDM 设备注册消息收发闭包，闭包内使用 mctp_lib 通过 BDF 地址查找 MCTP endpoint 并执行同步收发

E:\openUBMC2\spdm\src\lualib\interface\discovery\
    ├── spdm_component_collection.lua  # SPDM 组件发现集合（单例）：add_component 响应配置变更创建 c_spdm_component，通过 skynet.fork_once 启动异步轮询（最长 60 秒）等待硬件路径就绪后触发 new_responder→new_component→do_auth 全流程
    └── spdm_component_manager.lua  # 单个 SPDM 硬件组件 ORM 对象：继承 c_object('SpdmComponent')，封装 DeviceName/Position/DevBus/DevDevice/DevFunction/Eid/Phyaddr，通过 mctp_lib.bdf_to_phy_addr 将 BDF 地址转为物理地址

E:\openUBMC2\spdm\src\lualib\interface\mdb\
    ├── certificate_mdb.lua  # 证书 MDB 同步器（单例）：监听 cert_added 信号，将证书字段（含 KeyUsage 位掩码转枚举）写入 MDB TrustedComponentCertificate 资源
    ├── component_integrity_mdb.lua  # 组件完整性 MDB 同步器（单例）：监听 integrity_added 信号，写入 Type/Version/LastUpdated 及 MeasurementSet 属性到 MDB ComponentIntegrity 资源
    ├── measurement_mdb.lua  # 度量记录 MDB 同步器（单例）：监听 measurement_added 信号，写入单条度量记录的 8 个属性到 MDB SPDMMeasurement 资源
    └── trusted_component_mdb.lua  # 可信任组件 MDB 同步器（单例）：监听 component_added 信号，写入 Name/TargetComponent/Type 到 MDB TrustedComponent 资源

E:\openUBMC2\spdm\src\lualib\service\
    └── spdm_auth.lua  # SPDM 认证编排服务（单例）：do_auth 串联完整认证流程（new_spdm_ctx→init_spdm_ctx→check_spdm_ctx→init_connection→do_challenge_auth→do_init_measurements）；do_challenge_auth 遍历 8 个证书槽位获取证书并执行挑战认证；do_init_measurements 获取完整性信息和度量集后逐条获取单个度量

E:\openUBMC2\spdm\src\service\
    └── main.lua  # skynet 服务入口：注册 .spdm 唯一服务名，pcall 创建 spdm_app 实例（支持测试 mock 注入），设置 lua 消息分发器，提供 command.exit 优雅退出


### common.lua
- `m.base64_encode(input)` :14 --- 手工实现标准 Base64 编码，将任意字节串按 3 字节一组编码为 4 个 Base64 字符，不足 3 字节时用 = 补齐
- `m.hex_to_bytes(hex_str)` :52 --- 将十六进制字符串（如 "0A1B2C"）转换为原始字节串，用于证书指纹和度量哈希值的格式转换
- **设计意图**：Lua 端自包含的编码工具函数，避免对 C++ 的不必要跨语言调用，用于将 C++ 层传回的二进制数据转换为 MDB 属性所需的字符串格式；Base64 实现不依赖任何外部库，保证在受限环境中可独立运行

### spdm_app.lua
- `app:ctor()` :34 --- 创建 spdm_core 实例（C++ luaclib 入口对象），作为所有 SPDM 协议操作的底层引擎
- `app:init()` :38 --- 服务初始化总入口：调用父类 init→spdm_core 初始化→service_init（创建所有 MDB 同步器和组件集合）→register_signal_listener→init_discovery→register_rpc_methods→可选测试 mock 注入
- `app:init_discovery()` :60 --- 注册 object_manage 的 on_add_object 回调，当 SpdmComponent 配置对象被添加到 MDB 时自动触发组件发现和认证流程
- `app:register_signal_listener()` :66 --- 注册 D-Bus HardwareInterfacesAdded 信号监听，当存储控制器的硬件接口上线时补全 SPDM 组件的 inventory_path
- `app:service_init()` :72 --- 按依赖顺序创建 7 个服务对象：responder_collection→spdm_auth→trusted_component_mdb→certificate_mdb→component_integrity_mdb→measurement_mdb→spdm_component_collection，并注册 D-Bus 连接
- `app:register_rpc_methods()` :85 --- 注册 D-Bus/RPC 方法：对 SPDMGetSignedMeasurements 实现完整的参数校验和非空值调用链；对未支持的 DeleteCRL 和 GetCertificateString 方法注册 ActionNotSupported 错误桩
- `app:register_rpc()` :90 --- 实现 ComponentIntegrity.MeasurementSet.SPDMGetSignedMeasurements RPC 方法：解析 D-Bus 路径提取 chassis_id/mdb_name/integrity_id，将 D-Bus ay 数组转 Lua 数组，调用 responder_collection:get_signed_measurement
- `app:register_excluded_rpc()` :102 --- 注册公共类中定义但当前实体不实现的方法桩，返回 ActionNotSupported 错误以保证 API 完整性
- `app:init_reboot()` :111 --- 注册热重启生命周期回调：on_prepare 释放 C++ 侧 spdm 上下文防止内存泄漏；on_action/on_cancel 为空操作
- **设计意图**：spdm_app 是 SPDM 服务的编排器（Orchestrator），负责服务生命周期的精确控制——按严格依赖顺序初始化各子系统，确保 MCTP 传输层、域对象层、MDB 同步层在组件发现开始前全部就绪；RPC 注册采用显式"白名单实现+黑名单屏蔽"策略，保证 API 完整性的同时避免未实现的接口被误调

### main.lua
- `command.exit()` :19 --- skynet 优雅退出命令，延时 0 秒后调用 skynet.exit() 卸载服务
- **设计意图**：遵循 openUBMC 的 skynet 微服务模式，main.lua 仅负责进程级生命周期——注册唯一服务名、创建 app 实例、设置消息分发器；通过 pcall 保护 app 创建过程，失败时记录错误而不导致 skynet 节点崩溃；command.exit 支持热重启场景下的服务优雅下线

### certificate.lua
- `certificate:ctor(chassis_id, mdb_name, cert_info)` :14 --- 接收 C++ 传回的 cert_info table，显式展开 16 个证书字段到 self.m_cert_info（防止 C++ table 引用问题），保存 chassis_id 和 mdb_name 用于后续 MDB 写入定位
- **设计意图**：作为证书领域对象，承担"数据持有者"角色——将 C++ 解析的单张证书信息（字段数可多达 16 个）结构化存储，供 MDB 同步器读取写入；显式字段展开避免了 Lua/C++ 跨语言 table 引用的生命周期问题

### component_integrity.lua
- `component_integrity:ctor(id, chassis_id, mdb_name, integrity_info, measurement_info)` :15 --- 接收 C++ 传回的完整性信息（type/version/last_updated）和度量集信息（specification/summary_type/hash_algo/hash/measurements_count），分别展开为独立的 Lua table；初始化空的 measurement_set 索引表
- `component_integrity:init()` :38 --- 空操作，保留接口一致性
- `component_integrity:add_measurement(meas)` :42 --- 按 measurement.index 向 measurement_set 添加/替换 Metric 对象，相同 index 先清除后添加（覆盖更新）
- **设计意图**：作为组件完整性的聚合根（Aggregate Root），将度量集元信息与具体度量记录分离存储——元信息来自 C++ 的 MeasurementSet 对象一次性获取，具体 Measurent 逐条追加，满足 SPDM 协议"先获取集合概览，再逐条获取详情"的两阶段查询模式

### measurement.lua
- `measurement:ctor(chassis_id, mdb_name, meas)` :14 --- 将 C++ Measurement 结构体字段展开为 7 个对象属性（index/hash_algo/type/measurement/last_updated/part_of_summary_hash/security_version_number）
- `measurement:init()` :26 --- 空操作
- **设计意图**：度量记录的值对象（Value Object），不可变数据容器，承载单条 SPDM 度量记录的所有字段，通过 index 实现按位置检索

### responder.lua
- `responder:ctor(chassis_id, device)` :19 --- 按 chassis_id 和 device 标识创建响应端对象，提取 device_name 和 mdb_name，初始化空的 integrity_collection
- `responder:init()` :27 --- 空操作
- `responder:new_component(chassis_id, device, inventory_path, type)` :30 --- 创建关联的 TrustedComponent，一个 Responder 只允许有一个 component（重复创建报 InternalError）
- `responder:new_integrity(integrity_info, measurement_info)` :38 --- 创建新的 ComponentIntegrity 并加入 integrity_collection（自增 ID），返回 ID 供外层索引
- `responder:get_measurement(id, index)` :46 --- 按 integrity_id 和 measurement_index 两级索引获取单条度量记录
- **设计意图**：Responder 是 SPDM 响应端在 Lua 层的领域映射——一个物理设备（device_name）对应一个 Responder，它聚合一个 TrustedComponent（含证书）和多个 ComponentIntegrity（按版本/时间点区分），体现了 SPDM 协议中"一个设备有多种度量版本"的语义

### responder_collection.lua
- `responder_collection:ctor(spdm_c)` :23 --- 持有 C++ spdm_core 引用和空的二级索引表（{chassis_id: {device_name: responder}}）；emit 4 个信号（component_added/integrity_added/measurement_added/cert_added）供 MDB 同步器订阅
- `responder_collection:init()` :28 --- 创建 4 个 signal 对象
- `responder_collection:new_responder(chassis_id, device)` :36 --- 按二级索引创建 Responder，已存在时报 InternalError，支持多 chassis 场景
- `responder_collection:new_component(chassis_id, device, inventory_path, type)` :49 --- 同时调用 C++ 层 new_responder 和 Lua 层 new_component，发射 component_added 信号
- `responder_collection:add_certificate(chassis_id, device_name, slot_id, cert_info)` :61 --- 调用 TrustedComponent:add_certificate 后发射 cert_added 信号
- `responder_collection:new_integrity(chassis_id, device_name, integrity_info, measurement_info)` :72 --- 调用 Responder:new_integrity 后发射 integrity_added 信号
- `responder_collection:add_measurement(chassis_id, device_name, id, measurement)` :85 --- 调用 ComponentIntegrity:add_measurement 后发射 measurement_added 信号
- `responder_collection:get_responder_by_mdb_name(chassis_id, mdb_name)` :101 --- 遍历指定 chassis 下所有 Responder，按 mdb_name 匹配查找（O(n) 线性搜索）
- **设计意图**：ResponderCollection 是整个 SPDM 组件的"数据中枢"——它采用信号驱动（Signal-driven）架构，所有数据变更（新增证书/完整性/度量）都通过 signal:emit 事件广播，MDB 同步层通过 on 订阅解耦数据生产与持久化；二级索引设计支持多机框（chassis）场景，每个 chassis 下可有多个 SPDM 设备

### trusted_component.lua
- `trusted_component:ctor(chassis_id, device, inventory_path, type)` :16 --- 从 device table 提取 device_name 和 mdb_name，初始化空的 cert_collection 槽位索引表
- `trusted_component:init()` :25 --- 空操作
- `trusted_component:add_certificate(slot_id, cert_info)` :29 --- 按 slot_id 添加/替换证书（相同 slot_id 先删后加），返回新建的 certificate 对象
- **设计意图**：TrustedComponent 是可信任设备的领域模型，cert_collection 按 SPDM 协议的 8 槽位（slot 0-7）设计，支持多证书槽位的设备；替换策略（先 nil 再赋值）保证证书更新场景的正确性

### spdm_auth.lua
- `spdm_auth:ctor(responder_collection, spdm_c)` :21 --- 持有 ResponderCollection（用于添加认证结果）和 spdm_c（C++ 引擎引用）
- `spdm_auth:init()` :26 --- 空操作
- `spdm_auth:do_challenge_auth(chassis_id, device_name)` :29 --- 先调用 get_digests 获取槽位掩码，遍历 8 个槽位（slot 0-7）对每个有证书的槽位调用 get_certificate 和 add_certificate，最后用 slot 0 证书执行 ChallengeAuth 挑战认证；get_digests 失败时释放 SPDM 上下文防止资源泄漏
- `spdm_auth:do_init_measurements(responder)` :59 --- 用 slot 0 证书初始化度量会话，获取 ComponentIntegrity（版本/类型）和 MeasurementSet（算法/摘要），如果 measurements_count 为 0 则跳过；非零时从 index=1 到 count 逐条获取单条度量并添加到 collection
- `spdm_auth:do_auth(chassis_id, device_name)` :90 --- 完整的认证流程编排：new_spdm_ctx→init_spdm_ctx(MCTP)→check_spdm_ctx→init_connection→do_challenge_auth→do_init_measurements；每个步骤失败都释放上下文并报错，使用位或操作累积各步骤返回值以在最后统一判断
- **设计意图**：spdm_auth 是认证流程的状态机编排器——将 SPDM 协议的多步骤交互（上下文创建→传输注册→能力协商→连接建立→摘要获取→证书获取→挑战认证→度量采集）编码为严格的线性流程，并通过 pcall 隔离每个槽位的证书获取失败不影响其他槽位；默认使用 slot 0 进行挑战认证和度量初始化遵循 DMTF SPDM 规范推荐

### spdm_component_collection.lua
- `spdm_component_collection:ctor(bus, responder_collection, spdm_auth)` :23 --- 持有 D-Bus 连接、ResponderCollection、spdm_auth；维护 m_collection（组件索引表）、m_path_map（路径映射表）和 m_count（自增 MDB 名称计数器）
- `spdm_component_collection:init()` :32 --- 空操作
- `spdm_component_collection:add_component(object, position)` :35 --- 创建 c_spdm_component ORM 对象，注册 MCTP 回调，启动 fork_once 异步轮询（最长 60 秒，每 100cs 检查一次）等待硬件 inventory_path 就绪，就绪后依次调用 new_responder→new_component→do_auth
- `spdm_component_collection:register_component_path(path)` :59 --- 从 Controller 路径正则提取 index，更新 m_path_map 和 component.inventory_path
- `spdm_component_collection:get_component_by_device_name(device_name)` :68 --- 遍历 m_collection 按 device_name 查找组件（O(n) 线性搜索）
- **设计意图**：组件发现集合实现"异步等待+条件触发"模式——SPDM 组件的 inventory_path（硬件 D-Bus 路径）与 SpdmComponent 配置对象可能时序不同步，通过 60 秒轮询窗口等待两者就绪后再触发认证，避免因时序竞争导致的认证失败；这种设计容忍了 openUBMC 中配置对象和硬件接口的动态先后顺序

### spdm_component_manager.lua
- `c_spdm_component:ctor(object, position, path, mdb_name)` :16 --- 从 SpdmComponent 配置对象提取 DeviceName/Position/DevBus/DevDevice/DevFunction，初始化 eid=0/phy_addr=0 待后续填充
- `c_spdm_component:init()` :31 --- 调用 get_phy_addr 将 BDF 地址转换为物理地址
- `c_spdm_component:get_phy_addr()` :35 --- 调用 mctp_lib.bdf_to_phy_addr 转换 BDF 到物理地址（用于 MCTP 端点查找）
- **设计意图**：c_spdm_component 是 SpdmComponent 配置的 ORM 映射类，将硬件描述属性（BDF 地址、设备名等）封装为可查询对象；物理地址的延迟计算（在 init 时而非 ctor 时执行）避免了构造阶段对 mctp_lib 的依赖顺序问题

### certificate_mdb.lua
- `certificate_mdb:ctor(responder_collection)` :17 --- 持有 ResponderCollection 引用用于订阅信号
- `certificate_mdb:init()` :22 --- 调用 regist_signals 建立信号监听
- `certificate_mdb:regist_signals()` :26 --- 订阅 ResponderCollection 的 cert_added 信号，收到信号自动调用 new_cert_to_mdb
- `certificate_mdb:new_cert_to_mdb(slot_id, info)` :43 --- 调用 service:CreateTrustedComponentCertificate 创建 MDB 资源，填充 16 个证书属性字段（含 ValidNotBefore/ValidNotAfter 的 UTC 时间格式化），KeyUsage 通过 key_usage_to_enum 将位掩码转为枚举数组
- **设计意图**：信号驱动 MDB 同步的典型实现——certificate_mdb 不关心证书何时获取、如何获取，仅订阅 cert_added 信号完成数据持久化；KeyUsage 的位掩码到枚举转换在写入 MDB 前完成，保证对外 API 的语义化

### component_integrity_mdb.lua
- `component_integrity_mdb:ctor(responder_collection)` :16 --- 持有 ResponderCollection 用于信号订阅
- `component_integrity_mdb:init()` :21 --- 注册信号
- `component_integrity_mdb:regist_signals()` :25 --- 订阅 integrity_added 信号
- `component_integrity_mdb:new_integrity_to_mdb(info)` :31 --- 调用 service:CreateComponentIntegrity 创建 MDB 资源；当无 measurement_info 时使用默认值（Specification="DMTF", SummaryType="TCB"）保证 MDB 数据完整性
- **设计意图**：对异常数据（无度量信息）提供降级默认值，确保 MDB 中 ComponentIntegrity 资源始终有合法的 MeasurementSet 属性，避免下游消费者读到空值异常

### measurement_mdb.lua
- `measurement_mdb:ctor(responder_collection)` :16 --- 持有 ResponderCollection 用于信号订阅
- `measurement_mdb:init()` :21 --- 注册信号
- `measurement_mdb:regist_signals()` :25 --- 订阅 measurement_added 信号
- `measurement_mdb:new_measurement_to_mdb(integrity_id, info)` :31 --- 调用 service:CreateSPDMMeasurement 按 4 级路径（ChassisId/DeviceName/IntegrityId/Index）创建度量记录资源，写入 8 个度量属性
- **设计意图**：度量 MDB 同步器是 4 个 MDB 同步器中最细粒度的，每条度量记录独立为一个 MDB 资源，支持按 Index 单独检索和更新

### trusted_component_mdb.lua
- `trusted_component_mdb:ctor(responder_collection)` :16 --- 持有 ResponderCollection 用于信号订阅
- `trusted_component_mdb:init()` :21 --- 注册信号
- `trusted_component_mdb:regist_signals()` :25 --- 订阅 component_added 信号
- `trusted_component_mdb:new_component_to_mdb(component_info)` :31 --- 调用 service:CreateTrustedComponent 创建 TrustedComponent MDB 资源，设置 Name/TargetComponent/Type 属性
- **设计意图**：TrustedComponent MDB 同步器是信任链数据写入 MDB 的入口，其资源路径下的子资源（Certificate/ComponentIntegrity）由其他同步器负责

### mctp_callbacks.lua
- `mctp_callbacks.register_dbus(dbus)` :79 --- 保存全局 D-Bus 连接句柄，用于后续创建 MCTP endpoint
- `mctp_callbacks.register_mctp_send_recv_cb(controller)` :83 --- 将 SPDM 组件控制器注册到全局 g_obj_map，并创建 mctp_send_recv 回调闭包通过 C++ 的 cbs:set_send_recv_cb 注册到 transfer 层
- **设计意图**：MCTP callbacks 是 Lua 到 C++ 的传输层桥接——libspdm 在 C++ 层需要同步收发 MCTP 消息，但实际的 D-Bus MCTP endpoint 由 Lua 层的 mctp_lib 管理；通过回调函数指针（在 C++ 侧为 optional<lua_function>），C++ 层可以同步调用 Lua 层的 MCTP 收发逻辑，实现跨语言的同步消息传递；get_endpoint 按需惰性创建 MCTP endpoint 并以 phy_addr 为缓存键

### common.h
- `time_t GetAsnDate(const ASN1_TIME *time)` :42 --- 将 OpenSSL ASN1_TIME 结构转换为 Unix 时间戳，用于证书有效期的数值化表示
- `void ConvertStringToBytes(const char *input, size_t input_len, uint8_t *output, size_t output_len)` :44 --- 十六进制字符串转字节数组，每 2 个字符解析为 1 字节
- `string ConvertBytesToString(const uint8_t *input, size_t input_len)` :46 --- 字节数组转十六进制字符串，每 1 字节格式化为 2 个字符
- `string base64Encode(const vector<uint8_t>& data)` :48 --- C++ 端 Base64 编码，用于证书公钥/指纹的编码
- **设计意图**：common.h 提供 C++ 层全局共享的工具函数和类型定义；编码转换函数是证书解析（DER→文本）和数据传输（二进制↔字符串）的基础设施；与 Lua 端 common.lua 的 base64 实现独立，各自服务于所在语言层的编码需求

### component_integrity.h
- `ComponentIntegrity()` :27 --- 默认构造函数
- `ComponentIntegrity(const string& type, const string& version, uint64_t lastUpdated)` :28 --- 带参数构造，设置完整性类型/版本/时间戳
- `int32_t InitBaseMeasurements(void *spdm_context, uint8_t slot_id)` :37 --- 初始化基础度量：调用 MeasurementSet 的 GetMeasurementSet 获取全量度量集摘要，再逐条获取子度量记录
- **设计意图**：ComponentIntegrity 是 SPDM 度量数据的 C++ 侧聚合模型——它在 SPDM 连接建立后创建（type="SPDM"），携带 SPDM 协议版本号和当前时间戳；InitBaseMeasurements 实现两阶段度量采集（先获取集合概览，再获取每条详情），对应 SPDM 协议的 GET_MEASUREMENTS 两阶段查询模式

### context_config.h
- `string GetCapabilityString(const string& cap_type, uint32_t cap)` :46 --- 将 SPDM 能力位掩码转为可读字符串（如 Version 0x13 → "1.2"，HashAlgo → "SHA-256,SHA-384,SHA-512"）
- **设计意图**：context_config.h 是 SPDM 协议能力集的集中配置点——通过预编译宏定义请求端支持的能力（证书/挑战/心跳）、度量规格（DMTF）、非对称算法（RSA-PSS 2048/3072/4096）和哈希算法（SHA-256/384/512）；测试模式下可选 ECDSA 算法支持以适配软件模拟环境

### responder.h
- `int32_t InitTransfer(uint8_t type)` :24 --- 按传输类型（MCTP/TCP/EMU）创建对应的 MsgTransfer 子类实例，将其实例指针存入 libspdm 上下文的 app_context_data_ptr
- `void ConfigCtx()` :25 --- 配置 SPDM 上下文的能力参数：CAPABILITY_CT_EXPONENT、MEASUREMENT_SPEC、BASE_ASYM_ALGO、BASE_HASH_ALGO 和 SPDM_VERSION（1.2）
- `Responder(const string& deviceName, const string& componentType, const string& inventoryPath)` :33 --- 构造函数：初始化 deviceName，创建 TrustedComponent，spdm_context/msgTransfer/componentIntegrity 初始化为 nullptr
- `int32_t InitSpdmCtx(uint8_t type)` :40 --- SPDM 上下文初始化：依次调用 InitTransfer（创建传输层）和 ConfigCtx（配置能力参数）
- `bool CheckSpdmCtx()` :41 --- 调用 libspdm_check_context 校验上下文有效性
- `void ReleaseSpdmCtx()` :42 --- 释放 spdm_context 内存
- `int32_t InitConnection()` :44 --- 调用 libspdm_init_connection 建立 SPDM 会话，获取协商后的 SPDM 版本号，创建 ComponentIntegrity
- `uint8_t GetDigests()` :45 --- 获取证书摘要槽位差分掩码（slot_diff_mask），失败时返回 0xff 兜底（由上层获取全量证书）
- `int32_t GetCertificateFromSpdm(uint8_t slot_id)` :46 --- 从 SPDM 响应端获取指定槽位的证书链
- `int32_t ChallengeAuth(uint8_t slot_id)` :48 --- 执行 CHALLENGE_AUTH 命令，使用 SPDM_REQUEST_NO_MEASUREMENT_SUMMARY_HASH 模式
- `int32_t InitMeasurements(uint8_t slot_id)` :49 --- 调用 ComponentIntegrity::InitBaseMeasurements 初始化度量采集
- **设计意图**：Responder 是 C++ 侧的 SPDM 协议会话管理器——它封装了 libspdm 上下文的完整生命周期（创建→配置→连接→操作→释放），将 libspdm 的 C API 包装为 C++ 成员方法；每个 PCB 上的 SPDM 响应端设备在 C++ 侧由一个 Responder 实例代表，处理该设备的所有协议交互

### spdm_command_impl.h
- `bool CheckContext(void *spdm_context)` :24 --- 校验 SPDM 上下文，委托 libspdm_check_context
- `size_t GetContextSize(void)` :25 --- 返回 SPDM 上下文所需内存大小（含安全会话上下文）
- `size_t GetContextSizeWithoutSecuredContext(void)` :26 --- 返回 SPDM 上下文大小（不含安全会话，用于非安全消息场景）
- `uint32_t InitContext(void *spdm_context)` :27 --- 初始化 SPDM 上下文内存区域
- `void ZeroMem(void *buffer, size_t length)` :50 --- 安全清零（委托 libspdm_zero_mem）
- `size_t GetRequiredScratchBufferSize(void *spdm_context)` :51 --- 获取 libspdm 需要的临时缓冲区大小
- `void SetScratchBuffer(void *spdm_context, void *scratch_buffer, size_t scratch_buffer_size)` :52 --- 设置临时缓冲区到 SPDM 上下文
- `size_t GetHashSize(uint32_t base_hash_algo)` :54 --- 查询指定哈希算法的摘要长度
- `uint32_t InitSpdmConnection(void *spdm_context, bool get_version_only)` :56 --- 建立 SPDM 连接（VERSION→CAPABILITY→ALGORITHM 三阶段协商）
- `uint32_t GetDigest(void *spdm_context, const uint32_t *session_id, uint8_t *slot_mask, void *total_digest_buffer)` :57 --- 获取证书槽位摘要
- **设计意图**：spdm_command_impl.h 是 libspdm C API 的 C++ 薄封装层（Thin Wrapper）——它不做额外业务逻辑，仅将 C 风格的 libspdm_* 函数调用包装为 openUBMC 规范的 C++ 函数签名；这一层的作用是隔离 libspdm API 变更的影响范围，上层业务代码仅依赖 spdm_command_impl 而非直接调用 libspdm

### trusted_component.h
- `TrustedComponent(const string& name, const string& type, const string& inventoryPath)` :27 --- 构造函数，创建 CertificateCollection 实例
- `string GetName()` :31 --- 返回组件名称（即 device_name）
- `string GetType()` :33 --- 返回组件类型（如 "Discrete"）
- `string GetInventoryPath()` :35 --- 返回 D-Bus 硬件清单路径
- **设计意图**：TrustedComponent 在 C++ 侧是证书的容器——它拥有 CertificateCollection（8 槽位证书数组），通过 GetDigests/GetCertificate 等方法与 libspdm 交互获取证书数据；C++ 侧的 TrustedComponent 对应 Lua 侧的 trusted_component 领域对象

### certificate.h
- `int32_t InitCertificateInfo(const vector<uint8_t>& der_data)` :47 --- 从 DER 编码的证书二进制数据解析出所有证书字段：调用 CertificateParser 提取 Subject/Issuer/SerialNumber 等文本字段，计算公钥指纹（SHA-256），确定证书类型和用途
- **设计意图**：Certificate 是单张证书的完整信息模型——16 个成员变量覆盖了 Redfish Certificate 模式的所有必填和可选属性；InitCertificateInfo 接收原始 DER 数据（从 libspdm get_certificate 获得），内部调用 OpenSSL 解析引擎完成字段提取

### certificate_collection.h
- `CertificateCollection()` :24 --- 构造函数，分配 MAX_SLOT_NUM（8）张 Certificate 对象数组
- `int32_t GetDigests(void *spdm_context, uint8_t *slot_diff_mask)` :27 --- 调用 libspdm_get_digest 获取所有槽位的证书摘要，返回差分掩码标识哪些槽位有新证书
- `int32_t GetCertificate(void *spdm_context, uint8_t slot_id)` :28 --- 调用 libspdm_get_certificate 获取指定槽位的完整证书链，对链中的每张证书调用 InitCertificateInfo 解析
- **设计意图**：CertificateCollection 实现增量证书同步策略——通过 GetDigests 返回的 slot_diff_mask 判断哪些槽位的证书发生变化，仅对有变化的槽位执行 GetCertificate，避免反复拉取不变的证书链，减少 MCTP 带宽消耗

### certificate_parser.h
- `tuple<int32_t, CertificateInfo> get_cert_info(const uint8_t *der_data, size_t der_size)` :79 --- 基于 OpenSSL 的 X.509 DER 证书解析引擎：d2i_X509 解码→X509_get_subject_name/X509_get_issuer_name 提取主体/颁发者→X509_get0_pubkey 提取公钥并计算 SHA-256 指纹→X509_get_signature_nid 获取签名算法→X509_get_ext_d2i 提取 KeyUsage 扩展；返回 (错误码, CertificateInfo) 元组
- **设计意图**：证书解析器是 SPDM 组件中唯一的加密学相关解析模块——它将 OpenSSL 的原生 C API 封装为结构化数据输出，通过 NidMap 实现 OpenSSL NID 到字段偏移的映射，支持 Subject/Issuer 的 Country/State/Location/Organization/OrganizationUnit/CommonName/Email 7 个子字段提取

### l_callbacks.h
- `void set_send_recv_cb(const string& device_name, optional<t_send_recv_cb> cb)` :37 --- 线程安全地注册/更新指定设备的 MCTP 收发回调函数（Lua function reference），使用 mutex 保护
- `static void register_to(lua_State *L, luawrap::stack_table &t)` :41 --- 将 LCallbacks 类注册为 Lua 可调用模块
- **设计意图**：LCallbacks 是 Lua/C++ 双向通信的关键桥接——libspdm 在 C++ 层以同步方式调用 send_recv，该静态方法通过 cb_map 查找对应设备的 Lua 回调函数并执行，完成从 C++ 到 Lua 的同步跨语言调用；mutex 保护确保多设备并发场景的线程安全

### l_responder_collection.h
- `void Init()` / `void Free()` :29-30 --- 初始化/释放所有 Responder 资源
- `int32_t GetResponderCount()` :31 --- 返回当前管理的 Responder 数量
- `void NewResponder(...)` :32 --- 创建新的 Responder 并加入集合
- `int32_t NewSpdmCtx(...)` / `InitSpdmCtx(...)` / `CheckSpdmCtx(...)` / `FreeSpdmCtx(...)` :34-37 --- SPDM 上下文生命周期管理
- `int32_t InitSpdmConnection(...)` :39 --- 建立 SPDM 连接
- `tuple<int32_t, uint8_t> GetDigests(...)` :40 --- 获取证书摘要和槽位掩码
- `luawrap::stack_value GetCertificate(lua_State *L, ...)` :41 --- 获取证书并序列化为 Lua table 返回
- `luawrap::stack_value GetIntegrity(lua_State *L, ...)` :43 --- 获取组件完整性并序列化为 Lua table
- `luawrap::stack_value GetMeasurementSet(lua_State *L, ...)` :45 --- 获取度量集并序列化为 Lua table
- `luawrap::stack_value GetSignedMeasurement(lua_State *L, ...)` :47 --- 获取签名度量并序列化为 Lua table
- **设计意图**：l_responder_collection.h 是 C++ 到 Lua 的数据序列化桥接层——所有返回 `luawrap::stack_value` 的方法都将 C++ 对象（Certificate/ComponentIntegrity/MeasurementSet）转换为 Lua table 压入 Lua 栈；这种设计将跨语言数据转换集中在 luafilter 目录下，使领域模型（responder.h/certificate.h 等）保持纯 C++ 独立性

### measurement_set.h
- `MeasurementSet(const string& specification, const string& summaryType, const string& summaryHashAlgorithm)` :32 --- 构造度量集，设置默认规格（DMTF）和摘要类型（TCB）
- `int32_t GetMeasurementSet(void *spdm_context, uint8_t slot_id)` :35 --- 调用 libspdm_get_measurement 以 GET_MEASUREMENT_REQUEST_ALL_MEASUREMENTS 操作获取全量度量记录，解析每条记录的类型/哈希算法/哈希值
- `int32_t GetSubMeasurements(void *spdm_context, const string& hash_algo, uint8_t slot_id)` :36 --- 逐条获取子度量记录，计算累积哈希并验证是否与 summaryHash 匹配
- **设计意图**：MeasurementSet 实现 SPDM 度量的完整采集和验证流程——GetMeasurementSet 获取全量度量的 Summary Hash，GetSubMeasurements 逐条获取后通过累积哈希计算验证数据完整性；这种两步验证机制确保度量记录在 MCTP 传输过程中未被篡改

### mctp_transfer.h
- `uint32_t AcquireSenderBuffer(...)` / `ReleaseSenderBuffer(...)` :36-37 --- 获取/释放发送缓冲区（0x1100 + 128 字节），通过 sendReceiveBufferAcquired 标记防止重入
- `uint32_t AcquireReceiverBuffer(...)` / `ReleaseReceiverBuffer(...)` :38-39 --- 获取/释放接收缓冲区（0x1200 + 128 字节）
- `int32_t RegisterFunctions(void *spdm_context)` :41 --- 注册 6 个回调函数（Send/Receive/Encode/Decode/AcquireSender/ReleaseSender/AcquireReceiver/ReleaseReceiver）到 libspdm 上下文，分配 scratchBuffer
- **设计意图**：MctpTransfer 实现 libspdm 要求的传输层抽象接口——libspdm 通过函数指针回调完成 MCTP 消息的收发和编解码；DeviceSendMessage 将 libspdm 构造的 SPDM 消息通过 LCallbacks 发送到 D-Bus MCTP endpoint 并同步等待响应，实现了"C++ libspdm 协议引擎 + Lua D-Bus 传输层"的跨语言同步调用

### msg_transfer.h
- `free(scratchBuffer)` :51 --- 析构函数中释放 scratchBuffer（由 RegisterFunctions 中 malloc 分配）
- **设计意图**：MsgTransfer 是传输层的抽象基类（Abstract Base），通过虚函数定义 SPDM 传输层所需的所有接口（EncodeMessage/DecodeMessage/DeviceSendMessage/DeviceReceiveMessage/AcquireSenderBuffer/ReleaseSenderBuffer/AcquireReceiverBuffer/ReleaseReceiverBuffer/RegisterFunctions）；子类 MctpTransfer 实现 MCTP 传输，EmuTransfer（测试模式）实现模拟传输，支持传输层的策略替换


## 4. 数据流

### 4.1 组件发现与认证流程

```
D-Bus SpdmComponent 配置对象上线
    │
    ▼
object_manage.on_add_object() 回调
    │
    ▼
spdm_component_collection:add_component()
    │
    ├─► 创建 c_spdm_component ORM 对象（提取 DeviceName/Position/BDF）
    ├─► 注册 MCTP 回调（mctp_callbacks.register_mctp_send_recv_cb）
    │
    └─► skynet.fork_once 异步轮询（60s 超时）
        │
        ▼
    D-Bus HardwareInterfacesAdded 信号
        │
        ▼
    spdm_component_collection:register_component_path()
        │ (匹配 Controller 路径，更新 inventory_path)
        ▼
    轮询条件满足 (path_map + collection 就绪)
        │
        ▼
    responder_collection:new_responder(chassis_id, device)
    responder_collection:new_component(chassis_id, device, path, type)
    spdm_auth:do_auth(chassis_id, device_name)
```

### 4.2 SPDM 认证与度量采集流程

```
spdm_auth:do_auth()
    │
    ├─► spdm_c:new_spdm_ctx(device_name)          [C++] malloc + InitContext
    ├─► spdm_c:init_spdm_ctx(device_name, MCTP)    [C++] InitTransfer(Mctp) + ConfigCtx()
    ├─► spdm_c:check_spdm_ctx(device_name)         [C++] libspdm_check_context
    ├─► spdm_c:init_connection(device_name)        [C++] libspdm_init_connection
    │       │
    │       ├─► MCTP: VERSION negotiation  ───► RoT 设备
    │       ├─► MCTP: CAPABILITY exchange  ───► RoT 设备
    │       └─► MCTP: ALGORITHM negotiation ──► RoT 设备
    │
    ├─► do_challenge_auth(chassis_id, device_name)
    │       │
    │       ├─► spdm_c:get_digests()  ───► slot_diff_mask (8 bits)
    │       │
    │       ├─► for slot 0..7: (mask bit = 1)
    │       │       │
    │       │       ├─► spdm_c:get_certificate(slot_id)
    │       │       │       │
    │       │       │       └─► [C++] CertificateParser::get_cert_info(DER data)
    │       │       │             └─► OpenSSL: d2i_X509 → X509_get_* → SHA256 fingerprint
    │       │       │                    │
    │       │       │                    ▼
    │       │       │               CertificateInfo → Lua table → certificate 领域对象
    │       │       │
    │       │       └─► responder_collection:add_certificate(slot_id, cert_info)
    │       │               │
    │       │               └─► signal:cert_added → certificate_mdb → MDB TrustedComponentCertificate
    │       │
    │       └─► spdm_c:challenge_auth(device_name, slot=0)
    │               │
    │               └─► [C++] libspdm_challenge() ───► RoT 设备 (挑战-应答验证)
    │
    └─► do_init_measurements(responder)
            │
            ├─► spdm_c:init_measurements(device_name, slot=0)
            │       │
            │       └─► [C++] ComponentIntegrity::InitBaseMeasurements()
            │               │
            │               ├─► MeasurementSet::GetMeasurementSet()
            │               │       └─► libspdm_get_measurement(ALL_MEASUREMENTS) ───► RoT
            │               │               │
            │               │               ▼
            │               │        MeasurementSet 摘要信息 (spec/hash_algo/summary_hash)
            │               │
            │               └─► MeasurementSet::GetSubMeasurements()
            │                       └─► for i=1..measurement_count:
            │                               libspdm_get_measurement(single, index=i) ───► RoT
            │                               │
            │                               ▼
            │                         单条 Measurement (type/hash/version)
            │
            ├─► spdm_c:get_component_integrity() → integrity_info + measurement_set_info
            │       │
            │       ▼
            ├─► responder_collection:new_integrity()
            │       │
            │       └─► signal:integrity_added → component_integrity_mdb → MDB ComponentIntegrity
            │
            └─► for i=1..measurements_count:
                    │
                    ├─► spdm_c:get_one_measurement(device_name, i)
                    │
                    └─► responder_collection:add_measurement()
                            │
                            └─► signal:measurement_added → measurement_mdb → MDB SPDMMeasurement
```

### 4.3 MCTP 消息收发数据流

```
libspdm (C++)
    │
    ▼ (函数指针回调)
MctpTransfer::DeviceSendMessage(spdm_context, msg, size, timeout)
    │
    ▼
LCallbacks::send_recv(device_name, request, request_size, response, response_size)
    │
    ▼ (mutex lock → lua_function call)
mctp_callbacks:do_mctp_send_recv(device_name, data, _, timeout)
    │
    ├─► get_endpoint(device_name):
    │       ├─► mctp_lib.bdf_to_phy_addr(bus, device, function)
    │       └─► mctp_lib.get_endpoint_and_transport(dbus, "SPDM", phy_addr, MCTP_MSG_TYPE_SPDM)
    │
    └─► endpoint:Request({}, data, timeout_ms, {}, {})
            │
            ▼ (D-Bus MCTP 消息)
        RoT 设备 (SPDM Responder)
            │
            ▼ (D-Bus MCTP 响应)
        MctpTransfer::DeviceReceiveMessage(spdm_context, msg_size, msg, timeout)
            │
            ▼
        libspdm 解析响应并返回上层
```

### 4.4 RPC 方法调用数据流

```
外部客户端 D-Bus 调用
    │
    ▼
spdm_app:ImplComponentIntegrityMeasurementSetSPDMGetSignedMeasurements()
    │
    ├─► 解析 D-Bus 路径 → chassis_id, mdb_name, integrity_id
    ├─► 转换 measurement_indices (ay array → Lua table)
    │
    └─► responder_collection:get_signed_measurement(ctx, chassis_id, mdb_name, integrity_id, indices, slot_id, nonce)
            │
            ├─► get_responder_by_mdb_name() → responder
            ├─► 参数校验 (integrity 存在性 / nonce 格式)
            │
            └─► spdm_c:get_signed_measurement(device_name, indices, slot_id, nonce)
                    │
                    └─► [C++] Responder::GetSignedMeasurement()
                            └─► MeasurementSet::GetSignedMeasurement()
                                    └─► libspdm_get_measurement_ex() ───► RoT 设备
                                            │
                                            ▼
                                    返回: version, publicKey, hashAlgorithm, signAlgorithm, measurement
```

## 5. 依赖关系

```
spdm 组件的上游依赖（本组件依赖谁）:
← spdm.service (MDB 服务基类，提供 Create* 工厂方法)
← spdm_client (D-Bus 客户端，提供 OnHardwareInterfacesAdded 信号监听)
← mc.class (Lua 面向对象基类)
← mc.singleton (Lua 单例模式)
← mc.signal (Lua 信号/事件机制)
← mc.logging (日志框架)
← mc.mdb.object_manage (MDB 对象管理，提供 on_add_object 回调)
← mc.mdb.micro_component.reboot (热重启生命周期管理)
← mc.orm.object (c_object ORM 基类)
← messages.base / messages.custom (标准化错误消息)
← utils.core (g_regex_match 等工具函数)
← class.types.types (TRANSFER_TYPE 枚举)
← mctp_lib (MCTP 传输库，提供 bdf_to_phy_addr/get_endpoint_and_transport)
← spdm_core (C++ luaclib 入口，luaopen_spdm_core)
← libspdm (DMTF 开源 SPDM 协议栈，提供 SPDM 1.2 请求端 API)
← OpenSSL (X.509 证书解析、加密算法支持)
← industry_standard/spdm.h (SPDM 协议常量定义)
← glib-2.0 / dbus-1 (D-Bus 通信运行时)
← cert_config (KeyUsage 位掩码映射表)
← skynet_config (服务名配置)

spdm 组件的下游消费者（谁依赖本组件）:
→ Chassis 管理组件: 通过 TrustedComponent D-Bus 资源查询机框内所有可信任组件的信任状态
→ 安全合规审计组件: 通过 ComponentIntegrity 和 SPDMMeasurement 资源验证固件完整性
→ RoT 信任链管理: 通过 TrustedComponentCertificate 资源建立从 RoT 到设备的信任链
→ Web/Redfish 安全面板: 通过 D-Bus 接口读取证书信息和度量数据展示在管理界面
→ 固件完整性监控: 通过 SPDMGetSignedMeasurements RPC 方法主动获取签名度量验证固件未被篡改
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| SpdmComponent.DeviceName | None | String | SPDM 设备的唯一标识名称，用作 MDB 组件名称和 D-Bus 路径中的 DeviceName 段，主键字段 |
| SpdmComponent.Position | None | String | SPDM 设备在主板上的物理插槽位置描述，用于 CSR 记录 |
| SpdmComponent.SystemId | None | U8 | 设备所在 PCIe 系统 ID（BDF 地址的 Bus 段的一部分），只读 |
| SpdmComponent.DevBus | None | U8 | 设备 PCIe BDF 地址的 Bus 号，通过 mctp_lib.bdf_to_phy_addr 转换为 MCTP 物理地址，只读 |
| SpdmComponent.DevDevice | None | U8 | 设备 PCIe BDF 地址的 Device 号，用于 MCTP 端点寻址，只读 |
| SpdmComponent.DevFunction | None | U8 | 设备 PCIe BDF 地址的 Function 号，用于 MCTP 端点寻址，只读 |
| SpdmComponent.Eid | None | U8 | MCTP Endpoint ID（端点标识符），由 mctp_lib 从 D-Bus 动态获取并回填，只读 |
| SpdmComponent.Phyaddr | None | U16 | 设备物理地址，由 DevBus/DevDevice/DevFunction 经 bdf_to_phy_addr 计算得出，用于 MCTP 路由，只读 |

> **说明**：SpdmComponent 配置对象由硬件适配层（HAL）通过 CSR 扫描自动生成并写入 MDB，SPDM 组件通过 `object_manage.on_add_object` 监听新增配置对象触发认证流程。DevBus/DevDevice/DevFunction 三字段构成 PCIe BDF 地址，是 MCTP 传输层进行物理设备寻址的基础。

## 7. 已实现创新点

### [PATENT:hybrid-lua-c-spdm] Lua/C++ 双层架构的 SPDM 协议引擎

- 将 SPDM 协议实现分为两层：Lua 层负责服务编排、状态管理、MDB 同步（业务逻辑），C++ 层（luaclib）负责 libspdm 协议栈封装、证书解析和 MCTP 传输抽象（协议引擎）。
- C++ 层通过 luawrapper 机制将 ResponderCollection 等核心类注册到 Lua，Lua 可以直接调用 `spdm_c:get_digests()` 等 C++ 方法，返回的 C++ 复杂对象通过 luafilter 层自动序列化为 Lua table。
- 反向回调：C++ 的 MctpTransfer 通过 LCallbacks 以 `lua_function` 引用方式同步调用 Lua 层的 MCTP 端点收发逻辑，实现跨语言同步消息传递。
- 效果：协议引擎性能敏感的代码在 C++ 中运行，业务编排灵活的部分在 Lua 中编写，两者通过明确定义的序列化边界解耦。

### [PATENT:signal-driven-mdb-sync] 信号驱动的 MDB 自动同步机制

- ResponderCollection 作为数据中枢定义 4 个 signal：`component_added`、`cert_added`、`integrity_added`、`measurement_added`。
- 4 个 MDB 同步器（trusted_component_mdb、certificate_mdb、component_integrity_mdb、measurement_mdb）各自订阅对应信号。
- 数据生产和 MDB 持久化完全解耦：ResponderCollection 仅负责管理数据并发射信号，MDB 同步器独立处理写入逻辑。
- 效果：新增 MDB 资源类型时仅需新增一个同步器订阅信号，无需修改核心数据流逻辑；同步器可独立测试和替换。

### [PATENT:deferred-auth-polling] 延迟轮询的组件就绪等待机制

- 在 `spdm_component_collection:add_component()` 中使用 `skynet.fork_once` 启动异步轮询协程，最长等待 60 秒（每 100cs/1 秒检查一次）直到两个条件同时满足：`self.m_collection[index]` 存在且 `self.m_path_map[index]` 存在。
- `m_collection` 从 `object_manage.on_add_object` 回调填充（配置对象入 MDB 时触发）。
- `m_path_map` 从 `HardwareInterfacesAdded` D-Bus 信号回调填充（硬件接口上线时触发）。
- 效果：容忍硬件 D-Bus 接口和 MDB 配置对象的异步时序差异，避免因时序竞争导致的认证失败；60 秒超时防止无限等待；100cs 的轮询间隔在响应性和 CPU 消耗之间取得平衡。

### [PATENT:dynamic-mctp-transport-callback] 多设备动态 MCTP 传输回调注册

- `mctp_callbacks` 维护全局 `g_obj_map`（device_name → c_spdm_component），每个设备独立注册 `mctp_send_recv` 回调闭包。
- 回调闭包通过 `get_endpoint(device_name)` 惰性创建 MCTP endpoint：首次调用时使用 `mctp_lib.bdf_to_phy_addr()` 将 BDF 地址转为物理地址，再通过 `mctp_lib.get_endpoint_and_transport()` 获取 endpoint 并缓存到 `controller.endpoint`。
- C++ 侧 `LCallbacks::cb_map` 使用 `mutex` 保护每个设备的回调引用，支持多设备并发安全访问。
- 效果：支持主板上多个 SPDM 设备并发认证，每个设备有独立的 MCTP endpoint 和回调；惰性 endpoint 创建避免未就绪时的连接失败；phy_addr 缓存避免重复 BDF 转换。

### [PATENT:cert-slot-diff-mask] 证书槽位差分掩码增量同步

- CertificateCollection::GetDigests 调用 libspdm_get_digest 获取 8 位槽位掩码（slot_diff_mask），每一位表示对应槽位的证书摘要是否与缓存不同。
- 上层 spdm_auth:do_challenge_auth 仅对掩码中为 1 的槽位执行 GetCertificate 命令获取完整证书链。
- 效果：避免每次认证都拉取全部 8 个槽位的证书链（每张证书链可能包含多张证书，DER 编码体积大），减少 MCTP 带宽消耗和认证延迟；与 DMTF SPDM 规范的增量更新语义完全对齐。

### [PATENT:two-phase-measurement] 两阶段度量采集与哈希验证

- MeasurementSet 采用两阶段采集策略：第一阶段（GetMeasurementSet）以 GET_MEASUREMENT_REQUEST_ALL_MEASUREMENTS 操作获取度量集的 Summary Hash 和度量数量；第二阶段（GetSubMeasurements）逐条获取单条度量记录并计算累积哈希。
- 累积哈希与 Summary Hash 比对，验证度量数据在传输过程中未被篡改。
- 效果：在不建立 SPDM 安全会话的前提下，通过应用层哈希验证实现对度量数据完整性的校验，兼顾安全性和会话开销。

## 8. 设计局限与改进方向

### 当前局限

1. **单一传输层支持**：当前仅实现 MCTP 传输层（TransferType=MCTP），虽然 MsgTransfer 抽象基类已定义 TCP 和 EMU 类型常量，但未实现对应的子类。在不支持 MCTP 的硬件平台上无法使用 SPDM 认证。
2. **固定算法配置**：ASYM_ALGO 和 HASH_ALGO 通过预编译宏硬编码，无法在运行时根据 RoT 设备的能力动态调整。如果设备仅支持特定算法子集且不在预定义范围内，可能导致协商失败。
3. **SPDM 版本锁死 1.2**：ContextConfig 中固定设置 `SPDM_MESSAGE_VERSION_12`，未尝试向低版本（1.0/1.1）兼容降级。对仅支持 SPDM 1.1 或更早版本的设备无法建立连接。
4. **无安全会话支持**：当前仅实现 `GetContextSizeWithoutSecuredContext`，未建立 SPDM SECURED_MESSAGE 安全会话。所有 SPDM 消息以明文在 MCTP 上传输，依赖 MCTP 链路层安全而非 SPDM 协议层加密。
5. **单一 chassis_id 硬编码**：`spdm_component_collection` 中 `CHASSIS_ID = 1` 硬编码，仅支持单机框（Chassis）场景。多机框服务器（如 Blade 机箱）无法正确为不同 chassis 下的 SPDM 设备设置正确的路径。
6. **度量采集无缓存**：每次 `do_init_measurements` 都全量拉取所有度量记录，不检查度量版本号是否变化。对于度量不变的热重启场景，重复拉取造成不必要的 MCTP 带宽消耗。
7. **slot 0 硬编码**：挑战认证和度量初始化固定使用 slot 0 证书，对使用非 slot 0 证书进行签名的设备，需要手动修改代码。缺少基于证书 KeyUsage 的自动槽位选择逻辑。
8. **MCTP endpoint 无健康检查**：`get_endpoint` 缓存 endpoint 后无断线重连机制。如果 MCTP 链路中断后恢复，缓存的 endpoint 可能已失效，导致后续所有认证请求失败。

### 改进方向

1. **多传输层适配**：实现 TcpTransfer 和 PcieVdmTransfer 子类，支持通过配置文件或 CSR 属性指定每设备的传输类型。可参考 MctpTransfer 的虚函数实现模式扩展。
2. **运行时算法协商降级**：在 CONFIG_CAPABILITY 阶段获取响应端支持的算法列表，动态调整 ASYM_ALGO/HASH_ALGO 掩码，优先使用高强度算法但支持降级到响应端支持的最强共有算法。
3. **SPDM 版本自动协商**：libspdm_init_connection 已内置版本协商能力，修改 `get_version_only=false` 即可开启。在 ConfigCtx 中设置支持的版本范围而非单一版本号。
4. **安全会话支持**：在连接建立后可选执行 KEY_EXCHANGE 建立 session，对度量采集等敏感操作启用 SPDM SECURED_MESSAGE 加密传输。
5. **多 chassis 支持**：从 inventory_path 中动态解析 chassis_id（而非硬编码为 1），使用 `string.match(path, "Chassis/(%d+)")` 提取。这需要与 Chassis HAL 组件约定路径规范。
6. **度量版本缓存**：在 ComponentIntegrity 中保存 lastUpdated 时间戳，`do_init_measurements` 前先比较版本号，仅当版本变化时才重新采集度量记录，减少不必要的 MCTP 通信。
7. **智能证书槽位选择**：遍历所有有效槽位的证书，根据 KeyUsage 字段和 ChallengeAuth 结果自动选择最合适的签名槽位，而非硬编码 slot 0。
8. **MCTP 连接健康监控**：在 get_endpoint 前调用 mctp_lib 的 endpoint 有效性检查，失效时自动重建。可增加周期性心跳（通过 SPDM HEARTBEAT 命令）维持连接活跃性并探测链路状态。
