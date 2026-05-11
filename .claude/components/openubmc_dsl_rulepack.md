---
component: openubmc_dsl_rulepack
layer: mds_framework
category: devkit/sdk
deps: []
consumed_by: [bmcstudio_dsl]
primary_lang: [TypeScript]
---

# openubmc_dsl_rulepack -- CSR 校验规则开发 SDK 与规则包

## 1. 职责概述

`openubmc_dsl_rulepack`（Git 仓库 `openubmc-csr-devkit`，npm 包 `@openubmc/csr-devkit`，Conan 包 `openubmc-studio-rulepack`）是用于开发 openUBMC CSR 校验规则的 SDK。它提供 TypeScript 类型定义、测试工具和内置语义规则，产出 `.mjs` 规则模块供 Meridarc 引擎（LSP/CLI）通过 `externalRulesDir` 动态加载执行。

核心职责：
- 定义 `CsrRule` 接口契约：规则通过 `meta` + `create(context): RuleHooks` 工厂方法实现
- 提供 `RuleContext` 上下文：含诊断报告、路径解析、微语法 AST、依赖图管理等运行时 API
- 内置 7 条语义规则（csr-015 ~ csr-030），覆盖父子关系、静态/动态引用、数据同步等校验
- 提供 `RuleTester` 单元测试工具与 CLI 端到端测试基础设施
- 通过 Conan 包分发规则产物（`res/csr-rules-dist/*.mjs`）与 SDK 类型定义（`res/npm-sdk/`）

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `CsrRule` | 产出 | TS 类型 | 规则唯一契约，含 `meta` + `create(context)`，默认导出 |
| `RuleContext` | 提供 | TS 接口 | 运行时查询 API：`report/getNodePath/getMicroSyntaxAST/hasObject/queryObjectClassName` 等 |
| `RuleHooks` | 提供 | TS 接口 | 钩子集：生命周期、CsrObjects 路由、拓扑、层次、微语法（#/ / <=/ / ${} / expr）、低级 StringLiteral |
| `RuleTester` | 提供 | TS 类 | 结构化单元测试，支持 valid/invalid 用例矩阵 |
| `index.d.ts` | 产出 | TS 声明 | npm 主入口（~720 行），导出全部公共类型 |
| `testing.ts` | 产出 | TS 模块 | 测试辅助工具入口（`TestCase` 接口 + `RuleTester` 类） |
| `rules/dist/*.mjs` | 产出 | ESM 模块 | esbuild 打包的规则模块，供 Meridarc `import()` 动态加载 |
| Conan `res/` | 产出 | 文件目录 | `csr-rules-dist/`（规则）.mjs + `npm-sdk/`（类型定义）供下游消费 |

## 3. 内部模块

```
openubmc_dsl_rulepack/
├── index.d.ts                 # 核心类型契约（CsrRule/RuleContext/RuleHooks/~720 行）
├── testing.ts                 # RuleTester 测试工具
├── package.json               # npm 元数据 / pnpm 脚本 / peerDeps
├── conanfile.py               # Conan 2 打包（pnpm install → build:rules → 复制产物至 res/）
├── tsconfig.json / vitest.config.ts
├── rules/core/semantics/       # 7 条语义规则（Phase 1，不依赖 MDS）
│   ├── csr-015-parent-object-exists.rule.ts      # @Parent 对象存在且非自身
│   ├── csr-016-static-ref-allowed-variables.rule.ts # ${ctx} 白名单（9 字段）
│   ├── csr-017-dynamic-ref-object-exists.rule.ts # #/ 对象存在 + 自身引用 + ##/ #// 格式
│   ├── csr-020-sync-target-object-exists.rule.ts # <=/ 对象存在 + <<=/ <==/ <=// 格式
│   ├── csr-021a-sync-target-must-be-property.rule.ts # 同步目标须含属性段
│   ├── csr-021b-sync-no-self.rule.ts             # 禁止同步到自身对象属性
│   └── csr-030-no-dynamic-ref-to-scanner.rule.ts # 禁止动态引用 Scanner 对象
├── scripts/
│   ├── build-rules.mjs        # esbuild 打包：rule.ts → dist/*.mjs (node18/esm)
│   └── license-header.mjs     # Mulan PSL v2 许可证头模板
├── tests/
│   ├── cli-e2e.test.ts        # E2E 测试：spawn Meridarc CLI validate
│   └── fixtures/cli-e2e-valid.sr
├── examples/                  # 冒烟样例 + devkit-rule-cases/（按规则拆分的最小校验用例）
└── docs/动态规则开发.md        # 动态加载规则开发指南（中文）
```

### 模块详情

**`index.d.ts`** 是 SDK 核心契约，定义：
- `CsrRule`：规则唯一接口，含 `meta`（id/description/category）与 `create(context: RuleContext): RuleHooks`
- `RuleContext`：运行时上下文，提供 `report/node` 定位诊断、`getNodePath`/`getNodeValue` AST 查询、`hasObject`/`queryObjectClassName` 对象查找、`getReferencedObjectNameFromTargetPath`/`parseMicroSyntaxTargetObjectAndLeaf` 路径解析、`getMicroSyntaxAST` 微语法解析、`deps.findCycles` 循环检测
- `RuleHooks`：五层粒度的钩子集 -- 生命周期（`onWalkStart/End`）、对象路由（`CsrObjects` 按类名、`CsrObjectProperties` 按类名+属性名）、拓扑（`TopologyBusChipDeclaration`/`TopologyChipSubBuses`）、层次（`CsrHierarchyParent`/`CsrHierarchyDefault`）、微语法（`MicroSyntaxDynamicRef/SyncRef/StaticRef/Expr`）、低级钩子（`Property`/`StringLiteral`/`ObjectExpression`）
- 辅助类型：`MicroSyntaxAST`（Chevrotain CST/AST）、`CycleInfo`、`PropertyInfo`、`MicroSyntaxTargetObjectLeaf`、`HostObjectProperty`

**规则模块**（`rules/core/semantics/`）全部遵循 `CsrRule` 接口，从 `index.d.ts` 导入类型。每条规则订阅 1-2 个钩子实现校验。csr-016 维护了 9 个合法静态变量的白名单集合。csr-017/020 额外订阅 `StringLiteral` 低级钩子检测格式错误字符串模式。

## 4. 数据流

```
开发者编写              构建管线               运行时
*.rule.ts              esbuild                 Meridarc CLI/LSP
(CsrRule)         ──>  rules/dist/*.mjs  ──>  dynamic import()
                          │                   --rules-dir <path>
                          │ CONAN             CSR__CORE__RULES__EXTERNALRULESDIR
                          v
                    Conan res/
                     ├─ csr-rules-dist/
                     └─ npm-sdk/ (index.d.ts)
```

规则开发流程：编写 `*.rule.ts` 实现 `CsrRule` 并默认导出 → `pnpm run build:rules` 打包为 `.mjs` → Meridarc 引擎通过 `externalRulesDir` 动态加载 → 遍历 CSR AST 触发钩子 → `context.report()` 产出诊断。

Conan 分发：`conan create` 内执行 `pnpm install` + `build:rules`，`package()` 复制 `.mjs` 至 `res/csr-rules-dist/`、SDK 文件至 `res/npm-sdk/`，下游通过 Conan 依赖获取。

## 5. 依赖关系

- **上游依赖**（devDeps）：`esbuild`（打包）、`typescript`（编译）、`vitest`（测试）、`jsonc-parser`（peerDep，类型引用）
- **下游消费者**：`bmcstudio_dsl`（Meridarc 工具链），通过 `--rules-dir` 加载本组件的 `rules/dist/*.mjs` 产物
- **间接消费者**：各产品线 VPD/CSR 仓库，通过 Conan 依赖获取 SDK 类型定义与内置规则包

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `pnpm run build:rules` | - | CLI 命令 | esbuild 打包全部 `*.rule.ts` 为 `rules/dist/*.mjs` |
| `pnpm run setup` | - | CLI 命令 | pnpm install + build:rules（首次环境初始化） |
| `pnpm run setup:conan` | - | CLI 命令 | setup + `conan create`（全量构建） |
| `--rules-dir <绝对路径>` | 无 | CLI 参数 | Meridarc validate 的规则加载目录 |
| `CSR__CORE__RULES__EXTERNALRULESDIR` | 无 | 环境变量 | 引擎级规则加载路径 |
| `csr.languageSupport.externalRulesDir` | 无 | VS Code 设置 | VS Code LSP 规则路径 |
| `MERIDARC_ROOT` | `../bmcstudio_dsl` | 环境变量 | E2E 测试中 Meridarc 工具链根目录 |

## 7. 已实现创新点

- **动态热加载**：规则与引擎解耦，独立编译为 ESM `.mjs` 模块，通过 `externalRulesDir` 热加载，新增规则无需重编译 Meridarc
- **CsrRule 单一契约**：通过 `index.d.ts` 将规则接口抽象为 `meta` + `create(context)` 模式，引擎内部适配层对外透明，规则开发者仅依赖类型文件
- **五层钩子粒度**：生命周期 → 对象/属性路由 → 拓扑 → 微语法 → 低级字面量钩子，兼顾易用性与灵活性
- **Phase 1 独立于 MDS**：7 条规则不需 MDS 模型数据即可执行，可在缺少产品侧模型的早期阶段校验基础语义
- **双通道分发**：Conan 包为 C++ 构建管线服务，npm 类型包为 JS/TS 规则开发服务
- **双重验证**：`RuleTester` 单元测试（无需 CLI）+ CLI 端到端测试（真实引擎链路）

## 8. 设计局限与改进方向

- **Phase 1 无 MDS 感知**：内置规则仅做语义基础校验。需产品侧提供 MDS `manifest` 数据后，可补充 `CsrObjects`/`CsrObjectProperties` 类属性类型/父子关系合法性校验
- **规则类别单一**：当前仅 semantics 类别有内置规则。syntax 类由引擎层 schema 覆盖，topology 类（总线拓扑等）需 MDS 数据支撑后扩充
- **引擎 API 契约同步**：规则模块通过 esbuild 打包时外部化引擎 API，运行时依赖引擎注入。引擎 API 签名变更时需确保规则与引擎版本匹配
- **测试体系待完善**：`RuleTester` 当前为静态桩（仅 JSON 校验 + 入参断言），未真正调用 `rule.create(context)` 执行规则逻辑，有效测试仍依赖 E2E
- **规则生态扩展**：当前仅支持 TypeScript 编写规则，未来可考虑 DSL 或声明式配置生成规则模块
