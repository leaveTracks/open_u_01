---
component: bingo
layer: mds_framework
category: 工程工具 / 命令行工具
deps: [Python 3, conan (1.x / 2.x), mako, git, luajit, pyyaml, jsonschema, skynet, protobuf]
consumed_by: [所有openUBMC组件仓（build/gen/test/deploy/check/analysis）, manifest仓（产品集成构建/publish/fetch/diff）]
primary_lang: [Python, Shell, Lua模板, C]
---

# bingo -- openUBMC 一站式工程工具命令行

## 1. 职责概述

bingo 是 openUBMC 生态的工程工具集，为 BMC 固件开发提供统一的命令行入口，覆盖组件从创建到发布的完整生命周期。版本号 0.6.189，入口 `bingo=bmcgo.bmcgo:run`。

核心职责：
- **组件生命周期**：创建（`new`）、代码生成（`gen`，支持 Lua 和 C）、构建（`build`，基于 conan create）、测试（`test`，单元/集成/Fuzz/Mock/地址消毒/覆盖率）、部署（`deploy`，到 temp/rootfs）
- **产品集成构建**：基于 manifest 仓库，通过 Frame 任务调度器编排全量并行构建（personal / publish / app / install_sdk 多目标）
- **版本与发布**：组件版本发布、产品发布包、版本 diff、源码拉取（`fetch`）
- **分析与检查**：组件依赖分析（`analysis`）、BMC Studio 语法与模型一致性静态检查（`check`）
- **环境与配置**：自升级（`upgrade`，同步更新 Studio/Qemu）、Conan 1.x/2.x 自适应切换、BMC Studio 启停（`studio`）、配置管理（`config`）
- **辅助功能**：HPM 签名（CMS/Ecc）、CSR/WBD 构建打包、增量覆盖率、统一错误诊断分析

bingo 是 openUBMC 开发流程的中枢工具，组件开发和产品集成均强依赖此工具。

## 2. 对外接口

| 命令 | 可用场景 | 说明 |
|------|---------|------|
| `bingo build` | 组件/产品 | 组件 bazel 构建（conan create）或产品集成构建（Frame 多任务并行） |
| `bingo gen` | 组件 | 代码生成：Lua（model.json + Mako 生成 ORM/接口/消息/客户端），C（XML 接口定义生成客户端/服务端代码） |
| `bingo test` | 组件 | 开发者测试：-ut 单元/-it 集成/-ft Fuzz/-mt Mock/-as 地址消毒/-cov 覆盖率 |
| `bingo deploy` | 组件 | 构建并部署组件及依赖到 temp/rootfs |
| `bingo new` | 通用 | 按模板创建组件骨架（-t application -l lua -n name） |
| `bingo fetch` | manifest | 基于 manifest 快照拉取全量/部分组件源码 |
| `bingo diff` | manifest | 对比两个产品版本的组件变更并输出合并记录 |
| `bingo publish` | manifest | 构建版本发布包（-sc 指定 ToSupportE 编码） |
| `bingo analysis` | 组件/manifest | 依赖图分析、接口依赖校验、SR 文件校验 |
| `bingo check` | 组件/manifest | BMC Studio 语法正确性与模型一致性检查 |
| `bingo studio` | 通用 | BMC Studio 启动/停止操作 |
| `bingo upgrade` | 通用 | 自升级，支持版本范围（如 bingo>=0.6.x），同步更新 Studio/Qemu |
| `bingo config` | 通用 | 参数配置管理 |
| `bingo help` | 通用 | 根据仓库类型动态显示可用命令组 |

## 3. 内部模块

```
bmcgo/
├── __init__.py              # 版本 0.6.189
├── bmcgo.py                 # 入口 run()
├── misc.py / errors.py      # 常量枚举 / 自定义异常
├── logger.py / worker.py    # 日志 / 多进程任务调度
├── frame.py                 # 产品级构建框架（解析 targets/*.yml → 任务调度并行执行）
├── bmcgo_config.py          # 配置文件解析（.bmcgo/config 或 .bingo/config）
│
├── cli/cli.py               # Command 类：命令注册/分发/帮助，Conan 1.x/2.x 自适应
│
├── component/               # 组件级命令核心
│   ├── build.py             # BuildComp：生成 conanbase.py 配方 → conan create 编译
│   ├── gen.py               # GenComp：代码生成入口，按 language 分发 C/Lua
│   ├── test.py              # TestComp：DT 全流程（构建→部署→单元/集成/Fuzz 测试→覆盖率→消毒）
│   ├── deploy.py            # DeployComp：部署至 temp/rootfs
│   ├── package_info.py      # 包版本/channel/user/stage/build_type 解析
│   ├── analysis/            # 依赖分析（build_deps / intf_deps / sr_validation）
│   ├── fixture/             # D-Bus Mock 工具（自动用例生成/类型转换/Mock 服务）
│   ├── coverage/            # 增量覆盖率报告
│   └── template/            # conanbase.py.mako 配方模板（v1/v2）
│
├── codegen/                 # 代码自动生成引擎
│   ├── c/                   # C 代码生成（XML 接口 → client/server/public 源文件）
│   │   ├── interface.py / method.py / property.py / signal.py / argument.py  # XML 解析
│   │   ├── renderer.py / helper.py                                          # 模板渲染 / Git 辅助
│   │   └── template/        # Mako 模板：client.c/h, server.c/h, public.c/h, interface.introspect.xml
│   └── lua/                 # Lua 代码生成（model.json + MDS → Lua 业务代码）
│       ├── codegen.py       # 入口，管理 conan 依赖、调用生成脚本
│       ├── script/          # 生成脚本：template.py（主控）、gen_*_json.py（中间表示）、render_utils/（各模块渲染）
│       └── templates/       # Mako 模板：app/class/client/controller/db/model/service/orm/ipmi...
│
├── ipmigen/                 # IPMI 代码生成器（ipmi.json → C 命令代码）
│
├── functional/              # 功能命令插件（通过 if_available + command_info 动态注册）
│   ├── new.py / fetch.py / diff.py / upgrade.py / config.py  # 通用命令
│   ├── analysis.py / check.py / bmc_studio_action.py         # 分析/检查/Studio
│   ├── conan_index_build.py / conan_lock.py / hpm_signer.py  # Conan 索引/签名
│   ├── csr_build.py / wbd_build.py / openubmc_sdk_build.py   # CSR/WBD/SDK 构建
│   └── ...（maintain/git_history/full_component/schema_valid 等 15+ 个命令）
│
├── tasks/                   # Frame 调度的构建任务（task_build_conan/task_download_dependency/task_sign_and_pack_hpm 等）
│
├── error_analyzer/          # 统一错误诊断（日志解析 + cases.yml 案例匹配）
│
└── utils/                   # 工具函数（tools/config/fetch_component_code/firmware_packager/install_manager 等）
```

## 4. 数据流

**组件开发流程：**
```
bingo new -n bios -l lua → 模板生成骨架
bingo gen -w             → model.json → gen_*_json.py → 中间 JSON → Mako 渲染 → gen/bios/*.lua
bingo build -bt debug    → 生成 conanbase.py → conan create → 编译 + 可选上传
bingo test -ut -it -cov  → 构建 DT 包 → 部署 rootfs → lua/skynet 运行测试 → luacov/lcov 覆盖率报告
```

**产品集成构建流程：**
```
manifest/ → Frame 解析 targets/personal.yml → 任务调度器
  → task_prepare (环境准备)
  → task_download_dependency (全量下载依赖)
  → task_build_conan (并行编译全部组件)
  → task_buildhpm_ext4 → task_sign_and_pack_hpm → output/rootfs_xxx.hpm
```

**C 代码生成数据流：**
```
interface.xml → XmlInterfaces 解析（interface/method/property/signal）
  → Mako 模板渲染 → server.c/h, client.c/h, public.c/h, interface.introspect.xml
```

**Lua 代码生成数据流：**
```
mds/model.json + mds/service.json + mdb_interface/json/intf/*.json
  → gen_db_json / gen_intf_json / gen_feature_json / gen_mdb_json → 中间 JSON
  → template.py (Mako) → gen/<项目名>/ (class/client/controller/db/model/service/orm/entry/plugin...)
```

## 5. 依赖关系

```
                   ┌──────────────────┐
                   │  manifest 仓库     │  ← bingo build/publish/fetch/diff
                   └────────┬─────────┘
                            │
                   ┌────────▼─────────┐
                   │      bingo        │  工程中枢
                   └────────┬─────────┘
                            │ bingo build/gen/test/deploy/check/analysis
              ┌─────────────┼─────────────┐
              ▼             ▼             ▼
        ┌──────────┐ ┌──────────┐ ┌──────────┐
        │  组件 A   │ │  组件 B   │ │  组件 C   │  ← 所有 openUBMC 组件
        └──────────┘ └──────────┘ └──────────┘
```

*所有 openUBMC 组件都是 bingo 的下游消费者，同时所有产品 manifest 仓库也强依赖 bingo 进行集成构建和发布。*

外部工具链依赖：Conan (1.62/2.13)、Mako、skynet (Lua 运行时)、git、clang-format、lcov/genhtml、luacov、BMC Studio (可选)。

## 6. 配置项

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `conan.version` (bmcgo.conf) | 自动检测 | Conan 版本（1.x/2.x），从 conanfile.py 或 conan 配置推断 |
| `conan.remote` | `openubmc_dev` | Conan 远程仓别名 |
| `conan.user` | `openUBMC` | Conan 包 user 字段 |
| `env.http_proxy/https_proxy` | 空 | HTTP 代理配置 |
| `env.json_checker` | 空 | JSON 校验器路径 |
| `env.hpm_signer` | 空 | HPM 签名器配置 |
| `plugins_path` | `~/.bmcgo/plugins` | 自定义插件路径 |
| `debug.py::DEBUG_COMMAND` | `bingo help` | VSCode 调试命令 |
| `mds/service.json::language` | `lua` | 组件语言（lua/c），C 组件须显式配置 |
| `mds/service.json::name` | 必填 | 组件名 |
| `mds/service.json::codegen` | 空 | 自动生成配置（XML 接口文件/IPMI JSON 文件列表） |
| `mds/service.json::dependencies` | 空 | Conan 依赖声明（test/build 分组） |

## 7. 已实现创新点

1. **Conan 版本自适应**：运行时检测 conanfile.py 的 `required_conan_version`，自动 pip install 切换 1.x/2.x，无需人工干预
2. **插件式命令动态注册**：`functional/` 下每个 .py 通过 `if_available() + command_info` 声明式注册，按仓库类型（组件/manifest/conan_index/SDK）动态暴露可用命令
3. **MDS 模型驱动代码生成**：基于 `model.json` + Mako 模板，一键生成完整 Lua/C 业务代码（ORM/接口/消息/IPMI 命令等），消除手写样板代码
4. **产品级并行构建调度**：Frame 模块基于 YAML 配置的 DAG 任务图，通过 multiprocessing 并行编译组件
5. **统一错误诊断**：构建/测试失败时自动采集日志，与 `cases.yml` 案例库匹配输出原因和修复建议
6. **增量覆盖率门禁**：基于 Git diff 的增量行覆盖率计算，低于阈值直接拦截
7. **自升级生态联动**：`bingo upgrade` 同步更新 bingo + BMC Studio + Qemu 三个工具链组件
8. **HPM 双签名方案**：集成 CMS 签名和 Ecc 签名两种方案，含 CRL 吊销检查

## 8. 设计局限与改进方向

1. **APT 源依赖**：安装强依赖华为云 APT 源，外部用户仅能通过 PyPI 使用
2. **目录强绑定**：命令可用性依赖 `.bmcgo/config` 和 `mds/service.json`，初学者易困惑
3. **无增量代码生成**：`bingo gen` 全量生成，大规模项目耗时长
4. **Python 版本无上限控制**：Python 大版本演进有兼容性风险
5. **debug.py 硬编码**：调试参数需手动编辑文件，不如命令行/环境变量灵活
6. **并发资源竞争**：多进程构建时 IO/网络竞争可能导致偶发失败，缺乏细粒度资源控制
7. **错误案例库静态打包**：案例更新需发布新版本，远程拉取机制尚不完善
8. **Shell 脚本 Linux 绑定**：`tools/deb/` 和 demo 脚本依赖 Linux 工具链，跨平台兼容性有限
