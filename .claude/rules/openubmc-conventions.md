# openUBMC 编码约定

## Lua
- require 使用单引号: `require 'module.name'`
- 实例方法用冒号: `function M:method(args)`
- 静态方法用点号: `function M.method(args)`
- 单例返回: `return singleton(module)`
- 类返回: `return class_instance`
- 可选依赖: `pcall(require, 'optional_mod')`

## C/C++
- 内部头文件用双引号: `#include "driver.h"`
- 框架头文件用尖括号: `#include <mc/engine.h>`
- 纯虚接口: `virtual ret name(params) = 0;`
- 构建系统: Meson (shared_library/static_library) 或 CMake (find_package/target_link_libraries)

## MDS 配置
- 组件模型在 `mds/model.json`
- 接口定义在 `mdb_interface/json/intf/`
- 属性字段: `baseType`, `readOnly`, `default`, `description`
- 方法字段: `req` (请求参数), `rsp` (响应参数)
- 权限: `ReadOnly`, `BasicSetting`, `ConfigureSelf`, 以及自定义权限名

## 组件命名
- 组件目录名即为组件名，小写+下划线
- Lua 模块名与组件名对应
- MDB 接口全限定名格式: `bmc.<domain>.<Resource>`
