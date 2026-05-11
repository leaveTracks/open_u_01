---
component: libirc
layer: mds_framework
category: 通信基础设施 / BMC远程管理
deps: [Boost.Beast, Boost.ASIO, Boost.SSL, Boost.JSON, Boost.Filesystem, Boost.Variant, OpenSSL]
consumed_by: [KVM 远程控制台应用, BMC Web 管理前端]
primary_lang: [c/cpp]
---

# libirc -- KVM 独立远程控制台客户端库

## 1. 职责概述

libirc（IRC = Independent Remote Console）是一个 C++ 静态库，封装 BMC KVM（键盘、视频、鼠标）
远程控制台客户端的完整交互链路。其将 HTTPS 认证、安全 WebSocket 通信、二进制协议编解码、
虚拟媒体挂载/SCSI 处理、远程电源与启动项管理统一在一个可复用库中。

核心工作流：HTTPS 创建 Redfish 会话获取 token 和端口号 → WSS 建立长连接 → 自定义二进制协议
（KVMMessage/VMMMessage）通信 → 心跳维持活性 → 断连时 HTTPS 删除会话回收资源。KVM 与 VMM
分走两条独立 WebSocket 连接实现协议层关注点分离。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| KvmClient::OpenKvm | 客户端→BMC | HTTPS + WSS | 创建认证会话、建立WebSocket、发送KVM连接请求 |
| KvmClient::CloseKvm | 客户端→BMC | WSS + HTTPS | 断开WebSocket、删除会话 |
| KvmClient::GetBootOption | 客户端→BMC | WSS自定义协议 | 获取BIOS启动项设置 |
| KvmClient::SetBootOption | 客户端→BMC | WSS自定义协议 | 设置BIOS启动项 |
| KvmClient::PowerControl | 客户端→BMC | WSS自定义协议 | 远程电源操作（开关机、重启等） |
| KvmClient::OpenVmm | 客户端→BMC | WSS + SCSI | 挂载虚拟媒体镜像（ISO） |
| KvmClient::CloseVmm | 客户端→BMC | WSS + SCSI | 卸载虚拟媒体 |

## 3. 内部模块

```
KvmClient (主入口，继承 WebSocketClient)
  ├── AuthClient/          HTTP REST 认证层
  │     ├── AuthenticationManager   会话生命周期（create + delete）
  │     ├── ClientAuthentication   创建会话 (POST .../Sessions)
  │     ├── DeleteSession          删除会话 (DELETE)
  │     └── ClientBaseHttp         HTTPS 请求基类 (SSL + JSON + Basic Auth)
  ├── WebSocketClient/     WSS 传输层
  │     └── WebSocketClient        SSL WebSocket 异步客户端 (send队列 + io_context)
  │     └── HeartbeatManager       steady_timer 周期心跳
  ├── Message/             自定义二进制协议编解码
  │     ├── KVMMessage            KVM 消息 (8B头 + 变长body, big-endian)
  │     ├── VMMMessage            VMM 消息 (8B头 + 变长body)
  │     └── PackData              高层打包 API (语义化调用 → 二进制帧)
  ├── VirtualMedia/        虚拟媒体子系统
  │     ├── VmmClient             VMM WebSocket 客户端 (继承 WebSocketClient)
  │     ├── ImageDevice           镜像文件 I/O (ifstream, 2048B 块)
  │     ├── ScsiProcessor         SCSI 指令处理器 (TEST UNIT READY/READ/READ TOC/INQUIRY...)
  │     └── GetVmmInfo            通过 KVM 通道查询 VMM 使能状态和端口号
  ├── Settings/            远程管理功能
  │     ├── BootOptionManager     获取/设置启动项 (同步等待 + CV)
  │     └── PowerCtrl             电源控制 (同步等待 + CV)
  ├── Image/               KVM 视频流处理
  │     └── ImageProcess          注册处理 CMD_SEND_IMAGE_REQ_S 消息
  └── Public/              公共定义
        ├── Defines.hpp           错误码 + 命令字 + VMM opcode/sack + SCSI 状态码 + 枚举
        └── Utils.hpp/.cpp        C 字符串安全拷贝/拼接 + 文件类型检测
```

### 3.1 关键模块设计意图

**KvmClient** -- 库的入口。通过 `unordered_map<uint16_t, std::function>` 注册不同命令字的收发
handler，外部模块（BootOptionManager、PowerCtrl、GetVmmInfo、ImageProcess）在构造时自动注册各自
的处理器，实现面向切面的消息路由。使用 `mutex + condition_variable` 将异步 WebSocket 响应转为
同步 API 调用。

**AuthenticationManager** -- 管理 Redfish 会话创建/删除。异常断开时利用缓存凭据调用
HttpDeleteSession() 完成资源回收，避免孤儿会话。

**ScsiProcessor** -- 完整 SCSI Primary Commands 子集实现。将 BMC 发来的 SCSI 指令转换为本地
ImageDevice 的块读取操作。内置 LBA 级缓存（128KB 缓冲区，记录上次读取地址），减少重复 IO。
支持 INQUIRY、TEST UNIT READY、READ(10/12)、READ CAPACITY、READ TOC（Format 0/1/2）、
MODE SENSE、START STOP UNIT 等命令。

**PackData** -- 组合 KVMMessage/VMMMessage 与 Defines.hpp 命令字，提供 `ConnectKvm`、
`PowerControl`、`CreateDevice`、`SffDataPack` 语义化方法，将意图转为二进制帧。

## 4. 数据流

**创建 KVM 连接**：OpenKvm → HttpCreateSession(HTTPS POST) → Connect WSS → Send(ConnectKvm token) → [等待 CMD_CONNECT_RSP_S] → ProcessConnectRsp → StartHeartbeat → 返回

**同步请求-响应（GetBootOption）**：GetBootOption → BootOptionManager::SendGetBootOptionReq → Send(binary) → [cv.wait] on_read → CMD_GET_BOOT_OPTION_RSP_S → RecvGetBootOptionRsp → cv.notify_one() → 返回

**虚拟媒体挂载**：OpenVmm → GetVmmInfo(KVM通道查询 VMM端口/使能) → VmmClient::OpenVmm → ImageDevice::SetFilePath → WSS 连接 → CONNECT → CREATE_DEV → ACTIVE (ScsiProcessor 就绪)

## 5. 依赖关系

```
libirc
  ├── Boost.Beast   (HTTP + WebSocket)
  ├── Boost.ASIO    (异步I/O + SSL + steady_timer)
  ├── Boost.JSON    (JSON 解析)
  ├── Boost.Variant (HttpResInfo = variant<HttpSuccInfo, HttpFailInfo>)
  ├── Boost.Filesystem (文件扩展名/类型检测)
  └── OpenSSL       (TLS 加密)
```

下游消费者：上层应用使用 `KvmClient`，构造 `ImageProcess`/`BootOptionManager`/`PowerCtrl`/
`GetVmmInfo` 注册消息处理器，激活子系统。

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| HEARTBEAT_INTERVAL | 5 | int (秒) | 心跳间隔 |
| RESPONSE_TIMEOUT | 5 | int (秒) | OpenKvm/OpenVmm 连接响应超时 |
| MAX_READ_BUFFER | 16MB | size_t | WSS 读缓冲区上限 |
| MAX_WRITE_BUFFER | 1MB | size_t | WSS 写缓冲区上限 |
| BLOCK_LENGTH | 2048 | int | 虚拟光驱扇区大小 |
| READ_BUFFER_SIZE | 128KB | int | ScsiProcessor 缓存大小 |
| READ_ERR_LIMIT | 2 | int | SCSI 读错误重试上限 |
| MAX_PACKET_SIZE | 32768 | int | SCSI 数据包最大长度 |

## 7. 已实现创新点

- **消息处理器注册表**：KvmClient 通过 `unordered_map<uint16_t, std::function>` 实现命令字→
  回调映射，外部模块在构造时自动注册，符合对扩展开放、对修改封闭原则
- **同步请求-响应模型**：`mutex + condition_variable` 将异步 WebSocket 应答同步化，简化调用方
- **双通道架构**：KVM 与 VMM 走独立 WebSocket 连接，VMM 端口通过 KVM 通道动态查询获取
- **SCSI 读缓存**：LBA 级别缓存，避免同一区域重复 IO
- **统一错误码映射**：Defines.hpp 中 `ERROR_CODE_MAP` 将 Redfish 错误字符串映射为库内 int 码

## 8. 设计局限与改进方向

- **同步阻塞**：OpenKvm/OpenVmm 使用阻塞等待，高并发场景可改为 future/promise 或回调模式
- **密码安全**：`OpenKvm` 接受 `const char* password`，库内部未强制清零拷贝，建议改用临时
  缓冲区并主动清理
- **单 VMM 连接**：仅持有一个 VmmClient 成员，不支持同时挂载多个虚拟设备
- **MountType 未完全实现**：`OpenVmm` 仅支持 `IsoImage`，`File`/`Folder` 枚举已定义但未落地
- **缺少自动化测试**：仅有 `example/` 下的交互式手动 demo
- **内存管理**：authManager_ 内部使用裸 `new`，建议改用 `std::unique_ptr` 或栈分配
- **CMake 不够完善**：缺少 `find_package(Boost REQUIRED COMPONENTS ...)` 依赖声明
