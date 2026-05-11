---
component: infrastructure
layer: mds_framework
category: CI/CD & 社区运营工具链
deps: []
consumed_by:
  - 全部社区仓库（CI 门禁）
  - DTS（每日构建与发布平台）
  - 社区官网（build log 静态托管）
  - openUBMC Studio（插件市场发布）
primary_lang:
  - python
  - shell
oneliner: 社区 CI/CD 编制的骨干——提供从 PR 门禁、自动建仓、每日构建、制品发布到看板同步的全自动化基础设施流水线。
---

# infrastructure — 社区 CI/CD 与运营自动化枢纽

## 1. 职责概述

infrastructure 组件由 infrastructure SIG 维护，是 openUBMC 社区工程效率的核心支柱。它承接所有代码仓库的 Webhook 事件，驱动从 PR 触发 CI 门禁（构建/测试/静态扫描）、按评论指令推进 Issue 状态机、自动创建和配置新仓库，到每日构建大包、Conan 制品上传 OBS 以及 APT 源发布的完整自动化链路。此外，该组件还负责看板数据同步回写仓库文档、SBOM 物料清单生成与发布、Docker 基础镜像构建和 BMC SDK 打包等运营任务。所有操作结果以 HTML 评论形式回写至对应的 PR/Issue，形成闭环可追溯的工作流。[COMPONENT:infrastructure]

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| GitCode Webhook 事件消费 | 入站 | HTTP POST | 接收 MR 合并/评论事件，触发 CI 流水线或工作流变更 |
| GitCode REST API | 出站 | HTTPS | 调用 GitCode API 完成仓库 CRUD、PR 评论、标签管理、看板查询 |
| OBS 对象存储 API | 出站 | HTTPS (S3 兼容) | 上传构建日志、源码归档、SBOM、制品到华为云 OBS |
| MaJun 代码扫描 API | 出站 | HTTPS | 提交 PR 源码到 MaJun 平台执行 SAST 静态安全扫描 |
| LiBing 仓库管理 API | 出站 | HTTPS | 创建新仓库时同步注册到 LiBing 平台 |
| Conan 远程仓库 | 出站 | HTTPS | 构建阶段从 devrepo 拉取依赖；发布阶段上传制品到 opensource 仓库 |
| 流水线引擎 API | 出站 | HTTPS | 查询 Pipeline 运行详情、Step 产出、下载构建日志 |

## 3. 内部模块

```
infrastructure/
├── data/
│   ├── issue_workflow.yaml          # Issue 状态机：需求/缺陷的流转规则与角色权限矩阵
│   ├── user.yaml                    # 社区成员清单（GitCode ID + 所属公司）
│   └── openubmc_ci_domains.json     # CI 网络出口白名单（50+ 域名）
├── scripts/
│   ├── auto_config_repo/            # 监听 community 仓库 PR，自动创建/修改新仓库
│   ├── auto_release_plan/           # 从 GitCode 看板拉取数据，自动更新版本计划 Markdown 并提 PR
│   ├── bmc_sdk/                     # BMC SDK 构建与 GitCode Tag 管理
│   ├── common_scripts/              # 共享工具函数：OBS 上传下载、Conan 缓存、SBOM 发布
│   ├── docker_image/                # Docker 编译基础镜像构建
│   ├── publish_pipeline/
│   │   ├── prepare/                 # 事件过滤与流水线预处理（克隆仓库、准备标签/PR 标题）
│   │   ├── check_build/             # CI 守门：调度流水线、收集结果、渲染评论、打标签
│   │   ├── dailybuild/              # 每日构建：HPM 大包、CPIO、SBOM、邮件通知
│   │   ├── publish_as_apt_source/   # 发布制品为 APT 源（仓颉/Bingo/QEMU/Studio）
│   │   ├── publish_by_comment/      # 按 PR 评论指令触发发布动作
│   │   ├── publish_conan/           # Conan 制品上传到开源仓库
│   │   ├── publish_package/         # 正式发布大包与社区制品
│   │   ├── publish_plugin_market/   # 插件市场上传
│   │   ├── publish_rule_engine/     # 规则引擎 Conan 制品发布
│   │   ├── publish_rulepack/        # Studio 规则集发布
│   │   └── publish_manifest_metadata/ # Manifest 元数据发布
│   └── utils/                       # 内部工具库（GitCodeHelper, ObsHelper, PipeLineHelper, MaJunHelper 等）
└── docs/                            # 流水线详设文档与运维手册
```

### 模块详情

- **`scripts/auto_config_repo/`** — 社区建仓自动化入口。解析 community 仓库 PR 中 `sigs/*/repo-info.yaml` 的变更，调用 GitCode API 创建或修改仓库，并同步注册到 LiBing 平台。
- **`scripts/auto_release_plan/`** — 看板到文档的双向同步桥。从 GitCode 看板 API 拉取 Issue 列表，转换为 Markdown 表格写入指定文档，自动提交并创建 PR。
- **`scripts/publish_pipeline/prepare/`** — 流水线入口守卫。过滤 Webhook 事件类型（仅响应 MR 合并），解析 payload 提取仓库/分支/PR 信息，克隆代码到工作区并合并 PR 分支为可构建的快照。
- **`scripts/publish_pipeline/check_build/`** — CI 门禁核心。轮询流水线引擎获取构建/测试阶段状态，下载日志上传 OBS，同时触发 MaJun 代码扫描，汇总结果后以 HTML 模板评论到 PR 并设置 ci-successful/ci-failed 标签。
- **`scripts/publish_pipeline/dailybuild/`** — 每日构建入口集。按产品类型分支（HPM/CPIO/SBOM）执行完整构建流程，支持构建完成后邮件/IM 通知。
- **`scripts/publish_pipeline/publish_as_apt_source/`** — APT 源发布通道。将构建产物（仓颉/Bingo/QEMU/Studio）上传至 OBS 托管的 APT 仓库，包含 GPG 签名管理和仓库元数据更新。
- **`scripts/common_scripts/common.sh`** — 构建环境基座。提供 `prepare_software`、`prepare_conan`、`build_component`、`upload_conan` 等标准函数，是所有构建脚本的公共依赖。
- **`data/issue_workflow.yaml`** — 声明式工作流定义。以 YAML 描述需求（待办的→已接纳→开发中→转测中→待验收→已完成）和缺陷（待修复→修复中→待验收→已修复）的完整状态机及每个变迁的权限控制。

## 4. 数据流

```
GitCode Webhook (MR Merge / Comment)
        │
        ▼
  ┌─────────────────┐
  │  filter_event   │  过滤事件类型：仅 MR merge 或带特定 command 的 comment 放行
  └────────┬────────┘
           │
           ▼
  ┌─────────────────┐
  │  prepare_env    │  克隆目标仓库 + 切到 PR 分支 + merge base → 构建快照
  │  prepare_label  │  解析 payload 生成 package/branch 信息
  │  prepare_tag    │  按规则生成发布 Tag
  └────────┬────────┘
           │
           ▼
  ┌─────────────────┐
  │  触发 CI 流水线  │  调度构建/测试 Job（外部流水线引擎）
  └────────┬────────┘
           │
           ▼
  ┌─────────────────┐
  │ check_and_comment│  ── 轮询 pipeline run status
  │   (聚合结果)     │  ── 下载 log → 渲染 HTML → 上传 OBS
  │                  │  ── 调用 MaJun SAST 扫描
  │                  │  ── 汇总 build/test/scan 三项结果
  └────────┬────────┘
           │
           ▼
  ┌─────────────────┐
  │  comment + label │  PR 评论 HTML 报告 + 设置 ci-successful / ci-failed 标签
  └─────────────────┘
```

对于自动建仓链路，数据流简化为：community 仓库 PR merge → 解析 `repo-info.yaml` → GitCode API 创建仓库 → LiBing API 注册仓库 → 评论成功/失败。

对于发布链路：CI 构建产物通过 `upload_conan`/`upload_obs` 上传至 Conan 开源仓库和 OBS 对象存储，APT 发布管线再将 OBS 中的 deb 包组装为 APT 仓库并刷新元数据。

## 5. 依赖关系

```
infrastructure 自身无上游组件依赖（独立运维工具链）

infrastructure
  │
  ├── GitCode (REST API + Webhook)  —— 代码托管、PR/Issue 管理、看板 API
  ├── OBS (华为云对象存储)            —— 日志归档、源码包、SBOM、APT 仓库托管
  ├── 流水线引擎 (外部 CI 平台)       —— 实际执行构建/测试 Job
  ├── MaJun (代码安全扫描)            —— SAST 静态分析
  ├── Conan (制品仓库)               —— devrepo(拉取依赖) + opensource(发布制品)
  ├── LiBing (平台管理)               —— 仓库创建同步
  └── Docker Registry               —— 基础镜像构建与推送
```

*下游消费者列表*

| 消费者 | 消费方式 | 说明 |
|--------|----------|------|
| 全部社区代码仓库 | Webhook → CI 门禁 | 每个 PR merge 触发构建/测试/扫描，结果回写评论和标签 |
| DTS（每日构建平台） | Shell 脚本调用 | `dailybuild/` 脚本由 DTS 定时调度，产出 HPM/CPIO/SBOM |
| 社区官网 | OBS 静态托管 | 构建日志 HTML 托管在 OBS，官网通过 OBS static endpoint 直链引用 |
| APT 用户 | `apt install` | 发布后的 deb 包通过 OBS APT 源供外部安装 |
| openUBMC Studio | Conan 仓库 | 规则集和插件通过 Conan 发布通道分发 |
| 社区文档仓库 | Git PR | `auto_release_plan` 自动提交版本计划更新 |
| 各公司贡献者 | YAML 数据 | `user.yaml` 作为社区成员与所属公司的权威注册表 |

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `gitcode_token` | (无) | env | GitCode API 访问令牌；缺失则所有 API 调用失败 |
| `gitcode_api_domain` | (无) | env | GitCode API 域名（如 `api.gitcode.com`） |
| `gitcode_domain` | (无) | env | GitCode Web 域名，用于拼接 PR URL |
| `WEBHOOK_PAYLOAD` | (无) | env | CI 平台注入的 Webhook JSON；脚本入口统一从此变量读取事件 |
| `ak` / `sk` | (无) | env | 华为云 OBS 访问密钥对；用于日志上传和源码归档 |
| `obs_endpoint` / `obs_static_endpoint` | (无) | env | OBS API 端点与静态托管端点；日志 HTML 上传至 API 端点后通过 static 端点提供公网访问 |
| `obs_bucket_name` | `openubmc-repo` | env | OBS 存储桶名；代码中 `REAL_OBS_BUCKET_NAME` 常量覆盖 |
| `majun_token` / `majun_domain` | (无) | env | MaJun 代码扫描平台认证；缺失则跳过 SAST 检查 |
| `addrepo_ak` / `addrepo_sk` | (无) | env | LiBing 平台 API 密钥对；用于建仓后同步注册 |
| `openlibing_domain` | (无) | env | LiBing 平台域名 |
| `conan_username` / `conan_password` | (无) | env | Conan 制品仓库认证；构建阶段拉取依赖与发布阶段上传制品共用 |
| `kanban_name` | (无) | env | GitCode 看板名称；`auto_release_plan` 用于定位目标看板 |
| `file_path` | (无) | env | 版本计划 Markdown 文件在目标仓库中的路径 |
| `issue_workflow.yaml` | 内嵌 | 静态配置 | 工作流流转规则与权限矩阵；修改后需重新部署脚本 |
| `user.yaml` | 内嵌 | 静态配置 | 社区成员注册表；新成员加入需手动更新 |
| `openubmc_ci_domains.json` | 内嵌 | 静态配置 | CI 环境网络出口白名单；新增外部依赖域名需在此文件中声明 |
| `repo.json` | 内嵌 | 静态配置 | 源码归档发布清单，定义每个 repo 名称与对应的 component 映射及默认分支 |

## 7. 已实现创新点

- **[PATENT:comment-driven-workflow]** Issue 状态机通过 PR/Issue 评论中的 slash 命令（如 `/todo2accepted`、`/developing2testing`）驱动变迁，结合 YAML 声明的角色权限矩阵实现细粒度访问控制。参见 `data/issue_workflow.yaml`。
- **[PATENT:ci-result-html-snapshot]** 构建/测试日志从流水线引擎拉取后渲染为带 JS (jQuery) 的完整 HTML 页面，上传 OBS 静态托管，PR 评论引用 OBS 链接而非内嵌日志，实现日志与 PR 生命周期解耦、可独立访问和历史归档。参见 `scripts/publish_pipeline/check_build/check-and-comment.py`。
- **[PATENT:kanban-to-markdown-sync]** 从 GitCode 看板 API 提取需求状态，自动转换为 Markdown 表格，通过 Git 操作写回指定文档并创建 PR，实现看板数据到文档仓库的双向同步闭环。参见 `scripts/auto_release_plan/auto_pr.py`。
- **[PATENT:repo-as-code]** 新仓库的创建、配置、权限全部通过 community 仓库中的 YAML 文件（`sigs/*/repo-info.yaml`）声明，PR merge 后脚本自动执行建仓和平台注册，实现基础设施即代码的仓库管理。参见 `scripts/auto_config_repo/auto_config_repo.py`。
- **[PATENT:multi-platform-source-archive]** 源码归档流程从 manifest 依赖树自动推导所有组件的精确版本分支，克隆全部关联仓库后打包上传 OBS 并生成 SHA256 校验文件，保证发布源码包的完整性和可追溯性。参见 `scripts/publish_pipeline/check_build/prepare-source.py`。
- **[PATENT:domain-whitelist-ci]** CI 环境网络出口由 `data/openubmc_ci_domains.json` 白名单严格控制，所有外部域名（包括镜像站、包管理器、API 网关）需显式声明后才能访问，结合基础设施 SDL 规范中的纵深防御原则减少攻击面。

## 8. 设计局限与改进方向

### 当前方案局限

1. **GitCode 平台强耦合**：所有 API 调用硬编码指向 GitCode，缺少 Git 平台抽象层。若迁移至 GitLab/GitHub 需大量重写。
2. **凭证管理依赖环境变量明文注入**：token/ak/sk 全部通过环境变量传递，未集成 HashiCorp Vault 等密钥管理服务，存在泄露风险。
3. **流水线结果轮询模式低效**：`check_and_comment` 使用固定间隔 `time.sleep(10)` 轮询流水线状态，高并发下浪费 CI runner 资源和增加反馈延迟。
4. **缺乏流水线可观测性**：无统一的执行成功率、平均耗时、失败原因分布等指标统计；排查问题需手动翻阅 OBS 上的 HTML 日志。
5. **错误恢复有限**：多数脚本在异常时仅评论失败信息后退出，缺少幂等重试机制。网络抖动导致 OBS 上传或 API 调用失败后需人工重跑。

### 改进方向

1. **[PATENT:git-platform-abstraction-layer]** 抽象 Git 平台接口（`interface GitPlatform { create_repo, get_pr, create_comment, ... }`），提供 GitCode/GitLab/GitHub 插件实现，通过配置切换。
2. **[PATENT:secrets-manager-integration]** 对接外部密钥管理服务，脚本仅持有临时凭证句柄，敏感信息全程不落盘不进入环境变量。
3. **[PATENT:webhook-driven-pipeline-callback]** 将轮询模式升级为回调模式：流水线引擎在 Job 完成时主动回调 infrastructure 端点，消除无效轮询开销。
4. **[PATENT:pipeline-telemetry-dashboard]** 流水线指标采集与展示面板，记录每次执行的时间线、资源消耗、失败分类，支持 SLA 监控和回归检测。
5. **[PATENT:checkpoint-resume-pipeline]** 在流水线关键节点（clone、build、test、upload）写入检查点文件，失败重跑时从上次断点恢复，避免重复执行已成功的阶段。
