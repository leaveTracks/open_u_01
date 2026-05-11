---
component: webui
layer: northbound
category: WebUI
deps: [bmc_backend_rest_api]
consumed_by: [end_user_browser]
primary_lang: [TypeScript, Vue3, SCSS]
---

# webui — BMC 前端 Web 管理界面

## 1. 职责概述

webui 是 openUBMC 的北向 Web 前端，为运维人员提供基于浏览器的 BMC 图形化管理界面。它承载 **登录认证、硬件监控、系统配置、维护诊断、用户管理、服务管理、远程控制** 等全套带的带外管理功能。部署后通过反向代理与 BMC 后端 REST API 通信，是用户感知 openUBMC 功能的第一入口。

前端采用 Vue 3 + TypeScript + Vite 技术栈构建，依赖 Element Plus 与 OpenDesign V2 两套 UI 组件库，支持 5 种语言的国际化，兼容 Edge / Chrome / Firefox / Safari 主流浏览器。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `/UI/Static/` | 入站 | HTTPS | 前端静态资源入口（Vite base 路径） |
| `/UI/Rest/Login` | 出站 | HTTPS REST | 登录/注销/会话查询 |
| `/UI/Rest/Sessions/{sid}` | 出站 | HTTPS REST | 会话管理（注销指定会话） |
| `/UI/Rest/KeepAlive` | 出站 | HTTPS REST | 会话保活心跳 |
| `/UI/Rest/GenericInfo` | 出站 | HTTPS REST | 通用能力查询（特性开关、设备概要） |
| `/UI/Rest/AccessMgnt/*` | 出站 | HTTPS REST | 用户权限、高级安全、LDAP、密码策略 |
| `/UI/Rest/System/*` | 出站 | HTTPS REST | 系统信息（处理器、内存、FRU、BIOS、功耗、散热） |
| `/UI/Rest/Services/*` | 出站 | HTTPS REST | 服务配置（端口、Web、KVM、VMM、SNMP） |
| `/UI/Rest/BMCSettings/*` | 出站 | HTTPS REST | BMC 管理（NTP、语言、导入/导出配置） |
| `/UI/Rest/FirmwareInventory` | 出站 | HTTPS REST | 固件升级文件上传 |
| `/UI/Rest/KVMHandler` | 出站 | HTTPS/WebSocket | KVM 远程控制台 |
| `/UI/Rest/MutualHandler` | 出站 | HTTPS REST | 双因子认证 |
| `/UI/Rest/KerberosHandler` | 出站 | HTTPS REST | Kerberos SSO |
| `/task` | 出站 | HTTPS REST | 异步任务状态查询（Vite 代理） |
| `/download` | 出站 | HTTPS REST | 文件下载（Vite 代理） |
| `/extern` | 出站 | HTTPS REST | 外部资源（Vite 代理） |

## 3. 内部模块

### 3.1 文件树（关键路径）

```
webui/
├── build/                    # Vite 构建插件与 Rollup 配置
├── mds/
│   └── service.json          # MDS 编译期选项（特性开关）
├── mock/                     # 前端 Mock 数据与服务
├── public/                   # 纯静态资源
├── scripts/                  # 构建辅助脚本
├── src/
│   ├── api/
│   │   ├── api.ts            # 后端 REST API 路径常量（~65 个端点）
│   │   └── reqPath.ts        # 请求路径辅助函数
│   ├── apps/app-bmc/         # 【应用壳】BMC 主应用
│   │   ├── BmcApp.vue        # 根布局组件
│   │   ├── router/           # Vue Router 路由表 + 权限路由映射
│   │   ├── guard/            # 导航守卫（40+ 个特性开关守卫）
│   │   ├── store/            # 菜单 Pinia store
│   │   ├── Login/            # 登录、修改密码、安全公告
│   │   └── Navigate/         # 主导航（Home/System/Maintance/User/Service/Manager）
│   ├── pages/                # 【页面层】业务页面模块
│   │   ├── Home/             # 首页仪表盘
│   │   ├── System/           # 系统管理（Info/Monitor/Storage/Power/Fans/BIOS/Pod/Partity）
│   │   ├── Maintance/        # 维护诊断（Alarm/Report/Video/Fdm/Telemetry/Asset/Worknote）
│   │   ├── User/             # 用户与安全（LocalUser/LDAP/Kerberos/TwoFactor/Security/Certificate/TPCM）
│   │   ├── Service/          # 服务管理（Port/Web/KVM/VMM/VNC/SNMP/3DUI）
│   │   ├── Manager/          # BMC 管理（Network/NTP/Upgrade/Language/License/IBMA/SP/USB）
│   │   └── VirtualControl/   # 远程控制（KVM H5 / VNC H5 / VideoPlayer）
│   ├── components/           # 【组件层】50+ 可复用业务组件
│   ├── services/             # 【服务层】业务逻辑封装
│   ├── model/                # TypeScript 接口/枚举/数据模型
│   ├── stores/               # 全局 Pinia stores
│   ├── hooks/                # 组合式函数（useTable/useLeftNav）
│   ├── directive/            # 自定义指令（权限/剪贴板/鼠标事件/保活）
│   ├── utils/                # 工具函数（HTTP 封装/i18n/状态存取/加解密）
│   ├── validators/           # 表单校验规则
│   ├── assets/               # 静态资源（样式/图片/国际化数据/时区数据/SVG）
│   ├── static/               # 字体/图标字体/全局样式
│   ├── App.vue               # 应用根组件
│   └── main.ts               # 应用入口（初始化插件/主题/语言/图表）
├── tests/                    # Vitest 单元测试
├── types/                    # 全局类型声明
├── vite.config.ts            # Vite 构建/代理/Mock/测试配置
├── package.json              # 依赖与脚本
├── tsconfig.json             # TypeScript 配置
└── conanfile.py              # Conan 打包配置
```

### 3.2 模块详情

#### 3.2.1 应用壳（apps/app-bmc）

BMC 主应用的初始化与编排中心：

- **BmcApp.vue**：根布局，包含顶部导航栏（NavBar）、左侧菜单（LeftNav）、内容区 router-view、底部版权栏（Footer）。
- **router/**：Vue Router 配置，使用 `createWebHashHistory` 哈希模式。`routes.ts` 定义了 ~100 条路由及其所需权限。每个 Navigate 模块有独立的路由子文件。
- **guard/**：基于 Vue Router `beforeEnter` 的导航守卫体系，分为两类：
  - **权限守卫**：`authorize.guard.ts` 验证登录状态、路由合法性、用户权限。
  - **特性守卫**：40+ 个守卫文件（如 `fans.guard.ts`、`kvm.guard.ts`、`license.guard.ts`），根据后端 `/UI/Rest/GenericInfo` 返回的 `IGeneric` 对象控制功能模块的显示/隐藏。
- **store/**：`menu.ts` (Pinia) 管理 6 大主菜单及子菜单的可见性，通过 `setChildMenu` action 响应特性开关。
- **Login/**：登录页（含 SSO/双因子/二次认证/首次修改密码/安全公告弹窗）。

#### 3.2.2 页面模块（pages/）

按功能域分为 7 组，共 ~300+ 个 .vue/.ts 文件：

| 域 | 模块 | 功能 |
|----|------|------|
| **Home** | Dashboard | 设备概览、健康状态、快速入口、资源监控卡片、电源/UID 状态 |
| **System** | Info | CPU/内存/网卡/存储/FRU/传感器/离散传感器/产品信息/PCIe 设备 |
| | Monitor | CPU/内存/磁盘/网络性能实时曲线（ECharts） |
| | Storage | 存储盘管理、RAID 卷创建/编辑/删除、热备盘管理 |
| | Power | 功耗信息/曲线、电源控制（开关机/重启/下电）、功率封顶、节能模式、电源转换器 |
| | Fans | 风扇信息与传感器监控 |
| | BIOS | BIOS 配置（BIOS/CPU/启动项设置）、配置导入导出 |
| | Pod/Partity | 超级 Pod 配置、Fusion 分区管理 |
| **Maintance** | AlarmEvent | 告警事件列表（含过滤/确认/导出）、告警邮件/Trap 上报配置 |
| | Report | 系统日志（Syslog 配置、Syslog 数据库查询）、诊断日志下载 |
| | Video | 录像回放 |
| | Telemetry | 遥测数据可观测 |
| | AssetMaintance | 资产维护（资产报废/变更/清册） |
| | Worknote | 维护工作记录 |
| | IbmcPages | BMC 操作/运行/安全日志查询 |
| | Fdm | 故障诊断管理 |
| **User** | LocalUser | 本地用户增删改查、密码策略 |
| | LDAP | LDAP 目录服务配置与证书管理 |
| | Kerberos | Kerberos 认证配置 |
| | TwoFactor | 双因子认证（Root/Client） |
| | OnlineUser | 在线用户会话管理 |
| | Security | 安全增强（密码复杂度/锁定策略）、登录规则、权限角色管理、安全公告 |
| | Certificate | 证书管理（自动更新/SSL 证书/CA 证书） |
| | TPCM | 可信计算平台管理 |
| **Service** | Port | 管理服务端口配置 |
| | Web | Web 服务配置（SSL/超时/CSR 导出） |
| | KVM | 虚拟控制台配置与启动 |
| | VMM | 虚拟媒体挂载 |
| | VNC | VNC 服务配置 |
| | SNMP | SNMP v1/v2c/v3/Trap 配置 |
| | threeDui | 3D 数字孪生界面（Three.js） |
| **Manager** | Network | 网络接口/IP/VLAN/DNS 配置 |
| | NTP | NTP 时间同步配置 |
| | Upgrade | 固件升级（手动/自动） |
| | ConfigUpdate | 配置导入导出 |
| | Language | 界面语言切换 |
| | License | License 管理 |
| | IBMA | 智能 BMC 管理代理 |
| | SP | 智能电源管理 |
| | USB | USB 端口管理 |
| **VirtualControl** | KvmH5 | HTML5 远程控制台（WebSocket、虚拟键盘、鼠标同步、录屏） |
| | VncH5 | HTML5 VNC 客户端 |
| | VideoPlayer | 录像回放播放器 |

#### 3.2.3 公共组件（components/）

50+ 个可复用组件，覆盖以下类别：
- **布局**：LeftNav（左侧导航）、NavBar（顶部导航）、Footer（页脚）、TabsView（标签页）
- **表单**：IpInput（IP 地址输入）、SearchInput（搜索框）、FileUpload（文件上传）、Editor（代码编辑器）
- **反馈**：Dialog（对话框）、CustAlert（自定义提示）、Loading（加载态）、ProgressBar（进度条）
- **业务**：PowerState（电源状态）、UidState（UID 指示灯）、BootOrder（启动顺序）、AlarmAlert（告警横幅）
- **定制化**：Customize（主题/Logo/登录页定制工具）、LangSwitch（语言切换）

#### 3.2.4 服务层（services/）

封装可复用的业务逻辑，供 pages 调用：
- `customize/`：主题定制化服务（颜色、Logo、背景图）
- `header/`：顶部导航数据（健康状态、电源状态）
- `system/`：系统信息聚合服务
- `*-service.ts`：证书、配置导入导出、全局存储、帮助关系、语言、本地用户、NTP、端口、安全增强、用户信息、视频、Web 等专项服务

#### 3.2.5 HTTP 通信层

- **http-service.ts**：Axios 单例封装（`IbmcHttp` 类），提供 `get/post/patch/put/delete` 方法。
  - 请求拦截：自动注入 `From: WebUI` 头、CSRF Token
  - 保活机制：业务请求可附带 `keepAlive: true` 以触发会话续期
  - 错误处理：连续 3 次网络错误触发会话超时；401 超时事件广播；非 GET 请求自动弹出操作失败消息
  - 请求池：可取消所有进行中的请求
- **sensitive.ts**：敏感字段端到端加密（密码、密钥等），支持 RSA 公钥加密后传输
- **api.ts**：所有后端 REST 端点路径的常量定义（~65 个常量 + 若干路径工厂函数）

#### 3.2.6 状态管理

- **composables (hooks/)**：`useTable`（通用表格逻辑）、`useLeftNav`（左侧菜单折叠逻辑）
- **Pinia stores**：菜单状态（`menu.ts`）、用户信息本地化存取（`composition.ts` 中的 `getStoreData/setStoreData` 操作 localStorage）
- **事件总线**：通过 `setStoreData('event', 'error401', ...)` 模式实现跨组件事件通知（会话超时、路由错误）

## 4. 数据流

```
┌─────────────────────────────────────────────────────────────────┐
│ 浏览器                                                          │
│  ┌──────────┐    ┌────────────┐    ┌──────────────────────┐     │
│  │ URL 变更  │───▶│ Vue Router │───▶│ 导航守卫链            │     │
│  └──────────┘    │ (Hash模式)  │    │ 1. pageStyleGuard    │     │
│                  └────────────┘    │ 2. authorizeGuard     │     │
│                                    │ 3. 特性守卫 (40+)     │     │
│                                    └──────────┬───────────┘     │
│                                               │ 放行              │
│                                    ┌──────────▼───────────┐     │
│                                    │ 路由组件渲染            │     │
│                                    └──────────┬───────────┘     │
│                                               │                  │
│  ┌────────────────────────────────────────────▼────────────┐    │
│  │ 页面组件 (pages/)                                        │    │
│  │  onMounted → service 调用 → $http.get/post/...          │    │
│  └────────────────────────────────────────────┬────────────┘    │
│                                               │ Axios            │
│  ┌────────────────────────────────────────────▼────────────┐    │
│  │ http-service.ts (IbmcHttp)                              │    │
│  │  - 注入 From 头 + CSRF Token                             │    │
│  │  - keepAlive 保活                                        │    │
│  │  - 错误计数 / 401 超时广播                               │    │
│  └────────────────────────────────────────────┬────────────┘    │
└───────────────────────────────────────────────┼─────────────────┘
                                                │ HTTPS
┌───────────────────────────────────────────────▼─────────────────┐
│ BMC 后端                                                        │
│  /UI/Rest/*  REST API 层                                        │
│  → 路由到各后端组件 (bmc_restful, bmc_system, ...)              │
└─────────────────────────────────────────────────────────────────┘
```

### 关键数据流说明

1. **启动初始化**（`main.ts`）：
   `Promise.all([getLoginInfo(), getStyleInfo(), getStyleConfig()])` 并行获取登录信息、主题样式、定制化配置 → 初始化语言 (vue-i18n) → 初始化主题 (ECharts color set) → 挂载 Vue app。

2. **登录流程**：
   用户提交凭据 → `localLoginSensitive()` RSA 加密 → `POST /UI/Rest/Login` → 获取 Token/SessionID → `getPrivils()` 获取用户权限列表 → `getPwdCheck()` 获取安全策略 → 跳转 Home。

3. **菜单渲染**：
   `GET /UI/Rest/GenericInfo` 返回 `IGeneric` 对象 → Pinia menu store 根据各字段（`fanSupport`、`kvmSupported`、`vncSupported` 等）设置子菜单 `hide` 属性 → LeftNav 组件根据 `hide` 过滤渲染。

4. **会话保活**：
   业务请求携带 `keepAlive: true` 参数 → `IbmcHttp.keepAlive('Activate')` 防抖 10s → `POST /UI/Rest/KeepAlive {Mode: 'Activate'}`。

5. **会话超时**：
   连续 3 次请求失败（Network Error 或 status=0） → 广播 `error401` 事件 → BmcApp 监听 → 强制跳转登录页。

## 5. 依赖关系

```
                              end_user_browser
                                     │
                                     ▼
                                ┌─────────┐
                                │  webui   │
                                └────┬────┘
                                     │ HTTPS REST (/UI/Rest/*)
                                     ▼
                         ┌──────────────────────┐
                         │   BMC 后端 REST API    │
                         │  (bmc_restful 等组件)  │
                         └──────────────────────┘
```

**上游（被谁消费）：**
- 终端用户浏览器（直连或反向代理）

**下游（消费谁）：**
- BMC 后端 REST API 网关（`/UI/Rest/*`，必选依赖，页面所有数据均来自后端）
- `/UI/Rest/Login`：登录认证
- `/UI/Rest/GenericInfo`：特性开关与设备概要
- `/UI/Rest/Sessions`：会话管理
- `/UI/Rest/System/*`：系统硬件信息
- `/UI/Rest/AccessMgnt/*`：用户与安全管理
- `/UI/Rest/BMCSettings/*`：BMC 配置管理
- `/UI/Rest/Services/*`：服务配置
- `/UI/Rest/KVMHandler`：远程控制台（WebSocket）
- `/UI/Rest/KeepAlive`：会话保活

**编译期依赖（npm）：**
- `vue 3.5` + `vue-router 4.4` + `pinia 2.2`：核心框架
- `element-plus 2.8`：基础 UI 组件库
- `@computing/opendesign2`：符合 OpenDesign 规范的定制组件库
- `@computing/opendesign-icons`：图标库
- `axios 1.15`：HTTP 客户端
- `echarts 5.5` + `echarts-gl 2.0`：数据可视化
- `vue-i18n 11.1`：国际化
- `@antv/x6 3.1`：图形编辑（拓扑等）
- `vite 4.1`：构建工具
- `vitest 0.28` + `happy-dom`：单元测试

## 6. 配置项

### 6.1 MDS 编译期选项（mds/service.json）

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `ldap_enabled` | `true` | boolean | 是否启用 LDAP 认证模块 |
| `energy_enabled` | `true` | boolean | 是否启用功耗/能耗管理模块 |
| `vtpcm_enabled` | `false` | boolean | 是否启用可信计算 (TPCM) 模块 |
| `three_dui_enabled` | `false` | boolean | 是否启用 3D 数字孪生界面 |
| `webvnc_enabled` | `false` | boolean | 是否启用 WebVNC 远程控制 |

### 6.2 环境变量（.env.* 文件）

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `VITE_APP_PRODUCTION` | `IBMC` | string | 产品标识 |
| `VITE_USE_MOCK` | `false` | boolean | 是否启用前端 Mock 服务 |
| `VITE_SOURCE_MAP` | `false` | boolean | 生产构建是否生成 SourceMap |
| `VITE_BUNDLE_VISUAL` | `false` | boolean | 是否生成 Bundle 分析报告 |
| `VITE_CUSTOM_TOOL` | `true` | boolean | 开发模式是否显示定制化工具入口 |

### 6.3 运行时配置（Vite 代理，vite.config.ts）

| 代理路径 | 目标 | 说明 |
|----------|------|------|
| `/UI/Rest` | BMC 后端 (生产时为空，由外部反代处理) | REST API 代理 |
| `/task` | BMC 后端 | 异步任务查询代理 |
| `/download` | BMC 后端 | 文件下载代理 |
| `/help` | BMC 后端 | 帮助文档代理 |
| `/extern` | BMC 后端 | 外部资源代理 |

### 6.4 构建配置

| 配置项 | 值 | 说明 |
|--------|-----|------|
| `base` | `/UI/Static/` | 静态资源部署基础路径 |
| `build.target` | `es2015` | JS 编译目标 |
| `build.cssTarget` | `chrome64` | CSS 兼容目标 |
| `build.sourcemap` | 环境变量控制 | 生产环境默认关闭 |
| `build.rollupOptions` | 手动分包（vue/element-plus/echarts/opendesign） | 优化包体积 |
| `css.preprocessorOptions.scss` | 自动注入全局变量文件 | SCSS 全局变量 |

## 7. 已实现创新点

- **两套 UI 组件库并存**：Element Plus 提供通用交互（表单/表格/对话框），OpenDesign V2 提供符合华为设计规范的定制化组件（导航/按钮/布局），两者在 Vue 3 生态下无缝协作。
- **细粒度特性开关体系**：通过后端 `GenericInfo` 返回的 50+ 布尔字段，结合 40+ 路由守卫动态控制菜单和功能的可见性。同一套前端代码可覆盖不同硬件型号（单系统/双系统、有/无风扇、有/无 KVM、有/无 License 等），无需重新编译。
- **多层权限控制**：路由级（`checkRouteIsValid` + `checkHasPrivil` 拦截非法访问）、菜单级（`menu-list.ts` 按 hide 过滤）、元素级（`privilDirective` 自定义指令控制按钮/输入框显隐），三层串联实现 RBAC 权限模型。
- **端到端敏感字段加密**：`sensitive.ts` 封装了 RSA 公钥协商 + AES 加密流程，登录密码、LDAP 密码等敏感字段在浏览器端加密后传输，不依赖 HTTPS 作为唯一防护。
- **会话保活与容错**：智能防抖保活（10s 内不重复）、连续 3 次失败自动进入超时态、请求资源池可一键取消，在网络不稳定的带外管理场景下保证了可靠性。
- **多主题与定制化**：支持 Dark/Light 主题切换，支持页面风格定制（beautiful/default/simple/standard 四种），定制工具可通过浏览器实时预览 Logo/颜色/背景图修改效果。
- **国际化覆盖**：中/英/日/法/俄 5 种语言，vue-i18n 管理翻译文本，国际化 key 遵循 `模块_页面_语义` 命名（如 `COMMON_SYSTEM_INFO`），错误信息按 `.errorMessage` / `.attrMessage` / `.message` 三级策略降级翻译。
- **KVM H5 远程控制**：基于 WebSocket 的 HTML5 虚拟控制台，实现键盘/鼠标/虚拟媒体同步，支持多种鼠标模式（绝对/相对）、录屏功能、虚拟键盘布局。
- **静态资源 Gzip 预压缩**：`post-build` 阶段对 dist 输出进行 gzip level 9 压缩，配合 nginx `gzip_static` 可减少 70%+ 传输体积。

## 8. 设计局限与改进方向

- **未做微前端拆分**：当前为单体 Vite 应用。虽然 `src/apps/` 和 `src/pages/` 目录分离清晰，但构建产出仍为单一 bundle。未来可考虑按功能域（System/Maintance/User/Service/Manager）拆分为独立子应用，实现独立部署与灰度发布。
- **路由守卫过于分散**：40+ 个特性守卫文件每个仅包含数行代码，维护成本高。建议合并为单文件或使用声明式配置表驱动。
- **状态管理不统一**：目前同时使用 Pinia store（menu）和直接读写 localStorage（composition.ts），缺乏单向数据流的约束。应让 Pinia 接管所有全局状态，localStorage 仅作为持久化插件。
- **HTTP 请求层未剥离为独立包**：`IbmcHttp` 类与业务耦合在同一个仓库，不利于其他前端项目复用。可抽离为 `@openubmc/http-client` 独立 npm 包。
- **测试覆盖率低**：虽有 vitest 配置与少量单元测试，但页面级组件和业务流程缺乏自动化测试覆盖。建议引入 Playwright/Cypress 做 E2E 回归。
- **TypeScript 严格模式未开启**：tsconfig 未启用 `strict: true`，部分类型声明使用了 `any`（如 `IbmcHttp` 中的请求池）。逐步收敛可为后续重构提供安全保障。
- **三种构建模式差异未文档化**：`build` / `build:dev` / `build:test` / `build:custom` 使用不同 Vite mode，但差异仅体现在环境变量文件，缺少一览表说明各模式下的功能差异。
- **3D 数字孪生界面处于实验阶段**：threeDui 模块依赖 `three_dui_enabled` 开关控制，默认关闭，功能和性能尚未达到生产级标准。
