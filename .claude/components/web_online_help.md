---
component: web_online_help
layer: mds_framework
category: 静态内容
deps: []
consumed_by: [webui]
primary_lang: [HTML, CSS]
---

# web_online_help -- BMC WebUI 联机帮助文档

## 1. 职责概述

web_online_help 是为 openUBMC Web 前端（webui）提供联机帮助文档的静态内容组件。它将 BMC 管理系统各功能模块的操作用户说明书以 HTML 页面形式组织，通过 Web 服务器静态托管，供最终用户在浏览器端点击"帮助"按钮时弹出查阅。组件不包含任何可执行代码，纯由 HTML 页面、截图图片和公共样式资源组成，经 Conan 打包后部署到 BMC 设备的 `/opt/bmc/web/htdocs/help/` 目录下。

帮助文档覆盖 BMC WebUI 核心功能区域：系统信息概览、硬件资源监控、告警与事件管理、用户与安全配置、远程控制台操作、BMC 网络与服务设置、固件升级、电源控制等。每个功能页面提供界面元素说明、操作步骤引导和注意事项提示，采用带截图的标准操作手册风格。

组件支持多语言本地化，按语言子目录（zh-cn / en-us）分别存放各语种 HTML 副本，当前已发布 67 篇中文帮助页面及对应的英文翻译。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `/help/zh-cn/bmc_help_*.html` | 入站 | HTTP GET | 中文帮助页面，按主题编号组织 |
| `/help/en-us/bmc_help_*.html` | 入站 | HTTP GET | 英文帮助页面，结构与中文对应 |
| `/help/zh-cn/figure/*` | 入站 | HTTP GET | 帮助页面引用的截图和插图（中文区共用） |
| `/help/en-us/figure/*` | 入站 | HTTP GET | 帮助页面引用的截图和插图（英文区共用） |
| `/help/zh-cn/public_sys-resources/*` | 入站 | HTTP GET | 公共样式 CSS 与提示图标 |
| `/help/en-us/public_sys-resources/*` | 入站 | HTTP GET | 公共样式 CSS 与提示图标（英文区） |

说明：以上接口由宿主的 Web 服务器（nginx/lighttpd）静态资源路径提供，非组件自身暴露 API。webui 前端通过内嵌 iframe 或新标签页引用这些 URL 展示帮助内容。

## 3. 内部模块

```
src/
└── openUBMC/                          # 板卡级根目录（与 board_name 选项对应）
    ├── openUBMC_cn/                   # 简体中文帮助资源
    │   ├── bmc_help_0001.html         # 欢迎使用联机帮助（主题首页）
    │   ├── bmc_help_0002.html         # 功能介绍（功能导航页）
    │   ├── bmc_help_0006.html         # 首页（主面板说明）
    │   ├── bmc_help_0006_simple.html  # 首页 - 简洁版皮肤
    │   ├── bmc_help_0006_standard.html# 首页 - 标准版皮肤
    │   ├── bmc_help_0006_beautiful.html# 首页 - 美观版皮肤
    │   ├── bmc_help_*.html            # 其余 60+ 功能模块帮助页
    │   ├── figure/                    # 161 张截图/插图（PNG、JPG）
    │   └── public_sys-resources/      # 公共样式 & 提示图标
    │       ├── commonltr.css          # 主要样式表
    │       ├── commonltr_print.css    # 打印样式表
    │       ├── commonrtl.css          # RTL 样式表
    │       └── *.png/*.gif            # 提示等级图标（注意/说明/警告/危险）
    └── openUBMC_en/                   # 英文帮助资源（结构与中文镜像一致）
        ├── bmc_help_*.html
        ├── figure/
        └── public_sys-resources/
```

### 模块详情

**HTML 帮助页面**：每篇采用统一的 HTML 4.01 Transitional 文档结构，使用 GB2312 编码。页面包含 DC 元数据（DC.Type、DC.Title、DC.Identifier、DC.Language），通过 `<link>` 引用公共 CSS，内容以 `<h1>` 标题、`<div class="section">` 小节、`<table>` 参数说明表、`<div class="note">` 注意事项等语义化标签组织。帮助主题之间通过相对路径 `<a href="bmc_help_XXXX.html">` 互相链接形成网状目录体系。

**figure 目录**：存放帮助页面引用的产品界面截图和示意图。文件命名遵循 `zh-cn_image_<12位数字ID>.<png|jpg>` 的格式。中文和英文各有自己的 figure 目录（当前均为 161 张图片）。

**public_sys-resources 目录**：跨页面共享的样式表和提示图标。`commonltr.css` 控制整体排版和字号，提示图标（`note_3.0-zh-cn.png`、`caution_3.0-zh-cn.png`、`warning_3.0-zh-cn.png`、`danger_3.0-zh-cn.png` 等）用于区分说明、注意、警告、危险 4 个等级的提示框。

## 4. 数据流

```
[最终用户浏览器]
    |
    | 点击 WebUI 导航栏的"帮助"按钮
    v
[webui Vue 前端]
    |
    | 根据当前语言选项拼接帮助 URL:
    | /help/<lang>/bmc_help_<topic>.html
    v
[Web 服务器 (nginx/lighttpd)]
    |
    | 静态文件读取，直接返回 HTML 内容
    v
[web_online_help 部署目录]
    /opt/bmc/web/htdocs/help/<lang>/
    ├── bmc_help_XXXX.html  → 返回给浏览器渲染
    ├── figure/*.png        → 页面内嵌图片请求
    └── public_sys-resources/* → CSS & 图标请求
```

整个数据流属于纯静态文件传递，不经过任何服务端动态处理。帮助页面由专业文档团队编写后直接提交到本仓库，经 Conan 打包为压缩包，随 BMC 固件版本一同发布和部署。

## 5. 依赖关系

```
web_online_help (本组件)
    ↑ 被引用
webui (BMC 前端 Web 管理界面)
    ↑
最终用户浏览器
```

web_online_help 无任何代码级依赖，仅被 webui 组件消费。webui 在其"帮助"功能中通过 URL 拼接方式引用本组件提供的静态页面。二者通过约定的目录路径（`/help/<lang>/`）达成接口契约，没有 API 耦合。

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| board_name | `openUBMC` | Conan option | 板卡名称，决定打包时选取 `src/<board_name>/` 下的资源目录 |
| help 部署路径 | `/opt/bmc/web/htdocs/help/` | 部署约定 | help 资源的 Web 服务根路径，各语言子目录挂在其下 |
| 语言子目录 | `zh-cn` / `en-us` | 部署约定 | 分别对应中文、英文帮助内容 |
| 目录权限 | `550` | 文件系统 | 帮助目录递归权限，owner/group 为 uid 98 gid 98 |
| 文件权限 | `440` | 文件系统 | HTML/图片/CSS 文件权限，owner/group 为 uid 98 gid 98 |

说明：permissions.ini 中 figure 和 public_sys-resources 子目录设 550 权限，确保 Web 服务器进程（uid 98）可遍历并读取文件但不能写入。

## 7. 已实现创新点

- **多语言内容分离**：每种语言独立的 HTML 目录，允许不同语言版本独立迭代和发布，新增语种只需新增对应目录
- **公共资源复用**：同语种的所有帮助页面共享 CSS 和提示图标，减少冗余，统一视觉风格
- **皮肤变体支持**：首页（0006 页）针对 WebUI 的不同皮肤（简约/标准/美观）提供 3 套专门的帮助页面
- **声明式打包**：通过 conanfile.py 的 patterns 列表描述 5 种语言的部署映射，新增语言只需增加一行 copy 声明
- **内容与前端解耦**：帮助文档以纯 HTML 静态文件传递，不依赖 webui 的前端框架版本，向后兼容性好

## 8. 设计局限与改进方向

- **编码格式陈旧**：当前 HTML 文件使用 GB2312 编码，现代浏览器需要元数据声明才能正确渲染，存在乱码风险，建议统一迁移到 UTF-8
- **HTML 标准落后**：使用 HTML 4.01 Transitional 标准，缺乏语义化标签和移动端适配能力，建议升级至 HTML5
- **缺少版本关联**：帮助页面标题元数据中无版本号字段，当 BMC 固件升级后页面 UI 变更时，帮助内容可能滞后于实际界面，建议引入版本校验机制
- **图片冗余**：中文和英文 figure 目录各含 161 张图片且完全重复，可抽取公共图片至共享目录并按需保留语言特定图片
- **无索引搜索**：缺少帮助内容的 JSON 索引或搜索功能，用户只能逐页浏览，查找效率低
- **语言覆盖不全**：conanfile.py 声明了 5 种语言路径（zh-cn/en-us/fre-fr/jap-ja/ru-ru），但目前仅有中英文实际内容，法语/日语/俄语目录为空
