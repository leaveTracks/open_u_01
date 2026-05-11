---
component: irc_client
layer: northbound
category: desktop-client
deps: []
consumed_by: [运维人员, 终端用户]
primary_lang: [TypeScript, Vue, SCSS]
---

# irc_client -- BMC 远程虚拟控制台桌面客户端

## 1. 职责概述

`irc_client`（产品名 Remote Virtual Console）是一个基于 Electron + Vue 3 的跨平台桌面应用程序，为运维人员提供 BMC 的远程 KVM（Keyboard/Video/Mouse）访问能力。通过 HTTPS REST 登录 BMC、WebSocket 承载 KVM 二进制协议，实现对远程服务器桌面的实时操控，同时集成虚拟媒体挂载、电源控制、启动项设置等带外管理功能。

核心职责：
- **多标签连接管理**：通过 WebContentsView 实现多台 BMC 独立会话并存，支持新建、切换、关闭标签。
- **KVM 远程桌面**：WebSocket 承载私有二进制协议，传输视频流并接收键鼠输入，支持鼠标加速、单鼠标模式。
- **会话生命周期**：完整的登录 -> KVM 会话建立 -> 心跳保活 -> 退出/超时/踢出销毁流程。
- **虚拟媒体**：通过 VMM 协议将本地 ISO/IMG 镜像或文件夹挂载为远程服务器的虚拟光驱/软驱。
- **电源与启动控制**：支持上电、强制下电、重启、PXE/硬盘/光驱启动项切换。
- **信任站点管理**：自签名证书场景下的站点信任列表持久化与 CRUD。
- **国际化**：中英文界面切换，Element Plus + vue-i18n 方案。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| BMC REST API (/UI/Rest/Login) | 出向 | HTTPS | 登录 BMC，获取 X-CSRF-Token、Session、Cookie |
| BMC REST API (/UI/Rest/Sessions/{id}) | 出向 | HTTPS | 退出 KVM/Web 会话 |
| BMC REST API (/UI/Rest/Services/KvmLogin) | 出向 | HTTPS | 建立 KVM 会话，获取 KVM IP/Port/Token |
| BMC REST API (/UI/Rest/GenericInfo) | 出向 | HTTPS | 查询 BMC 通用信息，判断单/双主机模式 |
| KVM WebSocket (wss://{ip}:{port}/websocket/kvm) | 出向 | WSS | KVM 二进制协议通道，传输视频流、键鼠数据、控制指令 |
| IPC: fetch-data | 内部(渲染->主) | Electron IPC | 渲染进程通过主进程代理发起 HTTPS 请求 |
| IPC: websocket-connect/send/disconnect | 内部(渲染->主) | Electron IPC | 渲染进程通过主进程管理 WebSocket 连接 |
| IPC: dialog-show-* | 内部(渲染->主) | Electron IPC | 打开编辑/删除/信任列表/帮助等子窗口 |
| IPC: tab-view-* | 内部(主->渲染) | Electron IPC | 管理 WebContentsView 标签页生命周期 |

## 3. 内部模块

```
irc_client/
├── src/main/index.ts                    # Electron 主进程（窗口管理、WS/HTTP 代理、IPC）
├── src/preload/index.ts                 # contextBridge 暴露 API 给渲染进程
├── src/renderer/src/
│   ├── main.ts / App.vue                # Vue 入口，注册 ElementPlus/Router/i18n
│   ├── router/index.ts                  # Hash 路由（/home /login /client 等 7 条）
│   ├── i18n/                            # vue-i18n 初始化 + {zh,en}.json 语言包
│   ├── model/                           # 枚举（CmdType/VmmCmdType）与接口定义
│   ├── utils/packet.ts + packData.ts    # KVM 二进制协议封包/解包（含 AES 加密帧）
│   ├── components/                      # 通用组件（Dialog, FileUpload, SvgIcon）
│   └── views/
│       ├── Home/Home.vue                # 主页面：左侧连接列表 + 右侧多标签 WebContentsView
│       ├── Login.vue                    # 登录页：IP/端口/凭据 + 信任站点检查
│       ├── KvmH5/Client.vue             # KVM 视图（Canvas + 工具栏 + 虚拟键盘）
│       ├── KvmH5/classes/               # KVM 核心类（kvmclient/communication/display/
│       │                                #   mouse/keyboard/toolbar/statusbar/virtualmedia/
│       │                                #   massStorageDevice/scsiProcessor/udfImageBuilder）
│       ├── KvmH5/virtualKeyboard/       # 虚拟键盘（美式/日式/法式布局）
│       ├── Connection/                  # 连接编辑 & 删除对话框
│       ├── TrustList/TrustedSitesList.vue
│       └── Help.vue                     # 帮助页面
├── electron.vite.config.ts              # 构建配置
├── electron-builder.yml                 # 打包配置（Win/Mac/Linux）
└── package.json                         # Electron38 + Vue3.5 + ElementPlus + ws8
```

## 4. 数据流

```
[登录阶段]
  Login.vue -> [IPC: fetch-data] -> 主进程 POST /UI/Rest/Login (HTTPS->BMC)
  <- 返回 SessionID, XCSRFToken, Cookie
  -> POST /UI/Rest/Services/KvmLogin <- KVM IP/Port/Token
  -> [IPC: session-save] 缓存会话到主进程 tabConnectionInfos -> 路由跳转 Client.vue

[KVM 运行阶段]
  Client.vue -> [IPC: session-get] 恢复会话 -> openKvm() -> Communication.start()
  -> [IPC: websocket-connect] -> 主进程 ws 连接 wss://{kvmIP}:{port}/websocket/kvm
  <-> KVM WebSocket 二进制帧循环:
      上行: 键鼠输入/电源指令/启动项/VMM 指令 (渲染->主->BMC)
      下行: 视频图像(0x0100)/键盘灯(0x0201)/鼠标模式(0x0209)/启动项(0x0403) (BMC->主->渲染)

[关闭阶段]
  -> delete /UI/Rest/Sessions/{id} (退出 KVM + Web 会话)
  -> [IPC: websocket-disconnect] -> [IPC: session-clear]

[信任站点]
  登录 -> [IPC: is-trusted-site] -> 未信任则弹框 -> 确认后 add-trusted-site 保存磁盘JSON

[多标签]
  Home 新建标签 -> WebContentsView 创建 -> 加载 Login -> 独立 KVM 会话 -> 绑定 tabId 独立清理
```

## 5. 依赖关系

```
irc_client (Electron 桌面端)
  |
  +-- @computing/opendesign2       (UI 组件库)
  +-- @computing/opendesign-icons  (图标库)
  +-- element-plus 2.11            (UI 框架)
  +-- vue 3.5 / vue-router 4.6     (前端框架)
  +-- vue-i18n 11.1                (国际化)
  +-- axios 1.13                   (HTTP 客户端)
  +-- ws 8.18                      (主进程 WebSocket 客户端)
  +-- electron-updater 6.3         (自动更新)
  +-- electron-vite 4.0            (构建工具)
```

*本组件是终端应用程序，不被其他组件引用，直接面向运维人员使用。*

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| 窗口尺寸 | 1440x900 (min: 1440x900) | number | 主窗口默认/最小尺寸 |
| 语言 | zh (中文) | enum(zh/en) | 界面语言，存储于 localStorage `user-language` |
| 信任站点列表 | `[]` | JSON | 持久化于 `userData/trusted-sites-list.json`，每项含 id/ip/createdAt/updatedAt |
| 保存的连接列表 | `[]` | JSON | 持久化于 localStorage `saved-connections`，每项含 id/ip/port/label |
| 菜单栏 | 生产环境下隐藏 | boolean | `autoHideMenuBar: !(is.dev || __DEBUG_MENU__)` |
| 证书验证 | 信任站点跳过，其余启用 | boolean | `rejectUnauthorized` 根据站点是否在信任列表中决定 |
| 编辑器端口 | 443 | number | 登录表单默认端口 |
| KVM 登录模式 | Shared | enum(Shared/Exclusive) | 共享式/独占式 KVM 会话 |
| 主机选择 | 1 | number(1/2) | 双主机 BMC 场景下的主机编号 |
| electron-builder 目标 | Win/Mac/Linux | - | `electron-builder.yml` 中 `win/mac/linux` 三平台配置 |
| 自动更新源 | generic `https://example.com/auto-updates` | string | electron-updater 更新检查地址 |

## 7. 已实现创新点

- **WebContentsView 多标签架构**：利用 Electron 的 WebContentsView 为每个 BMC 连接创建独立渲染进程标签，实现多台服务器并发的 KVM 会话隔离，崩溃不影响其他标签。
- **主进程代理模式**：所有 HTTPS 和 WSS 通信统一由主进程代理，渲染进程仅通过 IPC 调用，支持证书信任策略、FormData 文件上传、请求日志集中管理。
- **KVM 二进制协议自研封装**：实现了完整的私有 KVM 协议栈（packData/unpackData），包括 AES 加密帧、心跳保活、视频 I/P 帧解析、鼠标绝对/相对坐标、键码映射。
- **UDF 虚拟媒体**：支持将本地目录或镜像文件构建为 UDF 文件系统并通过 SCSI over VMM WebSocket 隧道挂载到远程服务器，实现无代理的远程系统安装/文件注入。
- **信任站点证书管理**：针对企业自签名证书场景，提供可视化信任列表管理（增/删/改/查），信任状态影响 TLS 证书校验行为，持久化到磁盘文件。
- **优雅关闭与会话清理**：应用退出（before-quit）时依次通知所有渲染进程、断开全部 WebSocket、主动调用 REST API 退出所有 KVM/Web 会话，避免 BMC 侧残留僵尸会话。
- **双主机 BMC 支持**：通过 GenericInfo 接口检测 SystemIds，支持单双主机模式的自动适配，登录和 KVM 连接时传递 SystemId 参数。

## 8. 设计局限与改进方向

- **类型安全不足**：多处使用 `any` 类型（如 KvmClient 的 scope、showMessage 参数），建议抽象 `IKvmContext` 接口并传递具体类型。
- **全局对象耦合**：Home.vue 通过 `(window as any).setTabConnectionInfo = ...` 暴露函数供主进程调用，违反封装原则，应通过 IPC 事件体系替代。
- **WebSocket 监听器管理**：Communication.ts 中每次 `_CreateConnection` 都重新注册 `websocket-status/message/error` 监听器，前一次调用 `removeAllListeners` 是粗粒度清理，可能影响同页其他连接。建议按 `connectionId` 细粒度管理。
- **错误提示机制**：KVM 侧使用 `showMessage` 回调透传字符串 key 到 Vue 层翻译，链路冗长。可考虑在 KVM class 层直接访问 i18n。
- **测试缺失**：当前仓库无任何单元测试或 E2E 测试。
- **自动更新地址**：`electron-builder.yml` 中 `publish.url` 为占位地址 `https://example.com/auto-updates`，正式发布前需替换。
- **VMM 端口依赖轮询**：虚拟媒体端口号依赖服务端下发的 VMM_PORT_RSP_S 消息，若该消息丢失可能导致 VMM 无法初始化，建议增加主动重试机制。
- **日志体系**：仅依赖 `console.log/error`，缺少分级日志和本地日志文件持久化，线上故障排查困难。
