---
component: vnc_proxy
layer: northbound
category: [protocol-bridge, remote-console]
deps: [mc.class, mc.logging, mc.mdb, mc.service_app_base, mc.client_app_base, skynet, skynet.manager, skynet.socket, skynet.crypt, vnc_proxy.service, vnc_proxy.db, vnc_proxy.orm_classes, class.model, websocket.protocol, websocket.server]
consumed_by: [Web BMC 管理界面, 任何通过 WebSocket 访问 VNC 远端控制台的浏览器客户端]
primary_lang: [lua]
---

# vnc_proxy -- VNC 协议桥接代理（TCP <-> WebSocket）

## 1. 职责概述

vnc_proxy 是一个协议桥接代理服务，运行在 BMC 的 northbound 层。其核心职责是将 VNC 服务器的 TCP 端口数据转换为 WebSocket 协议，使现代浏览器能够通过 WebSocket 访问远端 VNC 控制台。

- **监听端口**：在本机 127.0.0.1:46100 上监听 WebSocket 连接（浏览器侧）。
- **转发目标**：将每个 WebSocket 连接的数据双向转发到 127.0.0.1:26100（remote_console VNC 服务）。
- **协议实现**：完整实现了 RFC 6455 定义的 WebSocket 帧协议，包括握手、分片、掩码、控制帧（ping/pong/close）。
- **生命周期管理**：每个 WebSocket 连接对应一个独立的 ws_handler 实例，负责该连接的 VNC socket 打通、双向数据转发、健康检查和资源回收。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| vnc_proxy | 导出 | Lua Module | 应用入口服务，继承自 vnc_proxy.service (app_base.Service)，注册为 skynet 服务名 `vnc_proxy` |
| ws_message_handler | 导出 | Lua Module | 单个 WebSocket 连接的消息处理器，负责 VNC TCP 连接打通与双向数据转发 |
| ws | 导出 | Lua Module | RFC 6455 WebSocket 帧协议编解码库，导出 `recv_frame` 和 `send_frame` |
| websocket | 导出 | Lua Module | WebSocket 服务器，处理 HTTP Upgrade 握手和事件循环 |

## 3. 内部模块

E:\openUBMC2\vnc_proxy\src\lualib\
    ├── vnc_proxy_app.lua  # [lua] 应用主服务，继承 service 基类，监听 46100 端口，为每个 WebSocket 连接创建 ws_server 实例
    └── ws_handler.lua  # [lua] 单连接消息处理器，连接 VNC 服务端（26100），启动双向协程转发，含健康检查

E:\openUBMC2\vnc_proxy\src\lualib\websocket\
    ├── protocol.lua  # [lua] RFC 6455 帧协议实现，含 recv_frame（解析帧头/掩码/负载）和 send_frame（构建帧/掩码）
    └── server.lua  # [lua] WebSocket 服务器实现，HTTP Upgrade 握手、事件循环（接收/分发帧、ping/pong 应答）、关闭管理

E:\openUBMC2\vnc_proxy\src\service\
    └── main.lua  # [lua] skynet 服务入口，注册 uniqueservice、dispatch lua 消息、实例化 vnc_proxy_app


### vnc_proxy_app.lua
- `vnc_proxy:ctor()` :24 -- 构造函数（空实现，依赖父类初始化）
- `vnc_proxy:init()` :28 -- 初始化：安全加载 ws_handler 模块，监听 127.0.0.1:46100，为每个接入的 WebSocket 客户端连接创建 ws_server 实例并用 ws_handler 处理
- *设计意图：通过 acceptor 回调模式为每个 WebSocket 连接创建独立的 ws_handler 实例与协程，实现连接级隔离。*

### ws_handler.lua
- `ws_message_handler:ctor(opt)` :12 -- 构造：保存 headers/ws/app 引用，初始化 VNC 连接状态（vnc_connected=false, vnc_fd=nil）
- `ws_message_handler:on_open()` :22 -- WebSocket 握手成功后：连接 127.0.0.1:26100 的 VNC 服务，发送 X-real-ip 头部，启动双向协程转发
- `ws_message_handler:on_error(err)` :38 -- WebSocket 通信错误时打印日志并清理资源
- `ws_message_handler:on_close(reason)` :43 -- WebSocket 正常关闭时打印日志并清理资源
- `ws_message_handler:on_message(data, typ)` :48 -- 收到 WebSocket 消息：仅处理 binary 帧，将数据原样转发至 VNC socket；非 binary 帧静默忽略
- `ws_message_handler:start_vnc_to_ws_forward()` :64 -- 启动协程（skynet.fork）：循环读取 VNC socket 数据，通过 `ws:send(data, true)` 以 binary 帧转发至浏览器
- `ws_message_handler:start_ws_to_vnc_forward()` :88 -- 启动协程（skynet.fork）：每秒执行 VNC 连接健康检查（空写探测），检测连接断开时触发清理
- `ws_message_handler:cleanup()` :104 -- 资源回收：关闭 VNC socket、关闭 WebSocket 连接、置空引用
- *设计意图：双向桥接核心。VNC->WS 为阻塞读+转发协程，WS->VNC 由 on_message 驱动，健康检查协程为空写探测看门狗。三方协程独立运行。*

### main.lua
- `CMD.exit()` :23 -- 优雅退出命令，记录退出日志
- *设计意图：标准 skynet 服务入口模板，注册 uniqueservice、启动 vnc_proxy_app、设置 lua dispatch。CMD 表预留扩展点。*

### protocol.lua
- `ws.recv_frame(sock, max_payload_len, force_masking)` :31 -- 从 socket 接收并解析一个完整的 WebSocket 帧：读取 2 字节帧头 → 解析 fin/opcode/mask → 解析扩展长度（126/127）→ 校验控制帧约束 → 解掩码 → 返回 payload、帧类型、分片标记
- `ws.send_frame(sock, fin, opcode, payload, max_payload_len, masking)` :260 -- 构建并发送一个 WebSocket 帧：构建帧头（fin+opcode）→ 编码长度字段 → 可选掩码 → socket 写入
- *设计意图：RFC 6455 帧协议的底层实现。支持 7/16/31bit 三级长度编码和掩码/解掩码，对控制帧做碎片化与长度校验。*

### server.lua
- `websocket:ctor(opt)` :142 -- 构造：保存 fd/cls/app/nodelay 配置
- `websocket:set_timeout(timeout)` :150 -- 设置握手超时时间（默认 300 即 3 秒）
- `websocket:set_path(path)` :158 -- 设置路径验证（握手时校验 HTTP 请求 path）
- `websocket:start()` :166 -- 启动 WebSocket 服务：HTTP Upgrade 握手 → 校验 Upgrade/Version/Key → 发送 101 Switching Protocol 响应 → 实例化消息处理类 → 调用 on_open → 进入帧接收循环（recv_frame）→ 分发 text/binary/close/ping → 异常/关闭时调用 on_error/on_close
- `websocket:close()` :248 -- 关闭底层 socket fd，置空引用
- *设计意图：WebSocket 服务端实现。握手阶段做 HTTP Upgrade 协商（Version 13, SHA1+Base64+Magic GUID），事件循环对 text/binary 帧异步分派到 on_message，ping 帧自动回复 pong。*

## 4. 数据流

```
[浏览器客户端]                     [vnc_proxy 组件]                    [VNC 服务端]
                                    
  WebSocket                          46100 端口                          26100 端口
  (ws://BMC_IP:46100)                (127.0.0.1)                        (127.0.0.1)
       |                                 |                                    |
       |--- WS 握手 (HTTP Upgrade) ---->|                                    |
       |<-- 101 Switching Protocol -----|                                    |
       |                                 |                                    |
       |                                 |--- TCP 连接 + X-real-ip --------->|
       |                                 |<-- VNC 数据流 ------------------->|
       |                                 |                                    |
  [双向转发阶段]                                                           
       |                                 |                                    |
       |--- binary 帧 (键盘/鼠标) ----->|                                    |
       |                                 |--- 原始 TCP 数据 ---------------->|
       |                                 |                                    |
       |                                 |<-- 屏幕帧缓冲数据 ----------------|
       |<-- binary 帧 (画面数据) -------|                                    |
       |                                 |                                    |
  [健康检查]                         |                                    |
       |                                 |--- 空写探测 (每秒) -------------->|
       |                                 |   (检测 VNC 连接是否存活)          |
       |                                 |                                    |
  [关闭阶段]                                                                 
       |--- close 帧 ------------------>|                                    |
       |                                 |--- TCP close -------------------->|
       |<-- close 帧 + 1000 ------------|                                    |
```

核心流程：
1. 浏览器 WS 连接 46100，握手后 vnc_proxy 向 26100 建立 TCP 连接并发送 X-real-ip。
2. 双向转发：浏览器 binary 帧经 `on_message` → `socket.write(vnc_fd)` 到 VNC；VNC 帧缓冲经 `start_vnc_to_ws_forward` 协程读取后以 binary WS 帧发回浏览器。
3. `start_ws_to_vnc_forward` 协程每秒空写探测 VNC socket，写入失败则触发 cleanup 关闭两端连接。

## 5. 依赖关系

框架依赖：`skynet`, `skynet.manager`, `skynet.socket`, `skynet.crypt`, `skynet.socketdriver`
工具库依赖：`mc.class`, `mc.logging`, `mc.mdb`, `mc.service_app_base`, `mc.client_app_base`, `mc.context`, `mc.class_mgnt`
自动生成：`vnc_proxy.service`, `vnc_proxy.db`, `vnc_proxy.orm_classes`, `vnc_proxy.local_db`, `class.model`
运行时依赖：`sd_bus`（D-Bus 总线）、`websocket.protocol`、`websocket.server`

下游消费者：**Web BMC 管理界面**（通过 WebSocket 获取远端 VNC 控制台）。vnc_proxy 是 northbound 终端组件，无内部组件消费者。

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| webvnc_proxy_port | 46100 | number | WebSocket 监听端口，浏览器连接此端口 |
| webvnc_port | 26100 | number | VNC 服务（remote_console）TCP 端口，vnc_proxy 向后端转发此端口 |
| default_max_payload_len | 65535 | number | 单帧最大负载字节数，防止超大帧攻击 |
| check_time | 100 | number | VNC 连接健康检查间隔（单位：百分之一秒，即 1 秒） |
| listen_address | 127.0.0.1 | string | 监听地址，仅本机回环，不对外暴露 |
| nodelay | true | boolean | TCP_NODELAY 选项，减少转发延迟 |
| ws_handshake_timeout | 300 (3秒) | number | HTTP Upgrade 握手超时 |

## 7. 已实现创新点

- **Bi-directional coroutine forwarding**：VNC->WS（阻塞读+转发）与 WS->VNC（on_message 事件驱动）分别运行在独立的 skynet 协程中，充分利用 Actor 并发模型，互不阻塞。
- **Health check watchdog**：独立协程每秒对 VNC socket 做空写探测（`socket.write(vnc_fd, "")`），比 TCP keepalive 更快发现连接断开，避免半开连接泄漏。
- **Strict RFC 6455 compliance**：protocol.lua 实现完整三级长度编码（7/16/31bit）与掩码/解掩码，控制帧强制校验 fin 位和 payload 上限，close 帧解析 2 字节状态码。
- **Connection-level isolation**：每个 WebSocket 连接拥有独立的 ws_handler 实例和 VNC socket fd，单连接异常不影响其他会话。
- **Security hardening**：仅监听 127.0.0.1 回环地址，WebSocket 握手强制 Version 13 + Sec-WebSocket-Key 校验。

## 8. 设计局限与改进方向

- **无 MDB 数据模型**：mds/model.json 为空，在 MDB 总线上无属性/方法/信号注册。建议未来通过 MDB 接口暴露 VNC 代理运行时状态（活跃连接数、带宽统计等）。
- **无认证/鉴权**：WebSocket 握手阶段未实现 Token/Cookie 认证，依赖上层网关做访问控制。WS 层权限校验缺失。
- **binary-only 转发语义**：on_message 中仅处理 binary 帧，text 帧被静默丢弃。这对标准 VNC 客户端无影响（VNC 使用二进制协议），但协议语义不透明，建议对非 binary 帧至少记录警告日志。
- **健康检查与配置局限**：空写探测无法检测 VNC 应用层僵死，建议增加应用层心跳；端口 46100/26100 硬编码，应迁移至配置或 MDS schema。
- **无 SSL/TLS**：仅支持 ws://，加密传输需在反向代理层终止 TLS。
- **测试覆盖不足**：现有单元测试（test/unit/test.lua）和集成测试（test/integration/test_vnc_proxy.lua）均为自动生成的骨架代码，不包含实际的业务逻辑测试。
