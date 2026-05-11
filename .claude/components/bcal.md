---
component: bcal
layer: device_interface
category: hardware_abstraction
deps: [dlfcn.h, driver.h, linux/can.h, memory, mutex, optional, stdexcept, stdint.h, string, unordered_map, vector, chrono]
consumed_by: [ipmi_mgmt, devmon, chassis, power_mgmt, compute_mgmt, event_mgmt, bios, network_adapter, pcie_device, general_hardware, bmc_upgrade_mgmt, fructrl, frudata, account, lcd_console, manufacture, rack_mgmt]
primary_lang: [c/cpp]
---

# bcal — BMC 芯片抽象层（BMC Chip Abstract Layer）

## 1. 职责概述

bcal 是 openUBMC 的**硬件抽象层**，屏蔽不同 BMC SoC 芯片之间的差异，向上层业务组件提供统一的驱动访问接口。其核心设计遵循**接口-实现分离**的插件架构：

- **IDriver**：所有硬件驱动的抽象基类，定义了 `init` / `config` / `lock` / `unlock` / `free` 等公共生命周期方法。每个 IDriver 子类实例管理一类硬件设备的所有实例（通过 `index` 区分）。
- **IDriverFactory**：单例模式的驱动工厂，负责以 `dlopen` 方式按需加载 `lib<driver_name>.so`（默认路径 `/opt/bmc/bcal`），管理驱动的加载、查询、卸载全生命周期。
- **一个驱动一个 so**：每种硬件驱动独立编译为共享库，由驱动厂商实现 BCAL 接口后放置到指定目录即可被上层发现。
- **命名空间约定**：驱动 `Xyz` 的名空间为 `DRIVER_XYZ`，沿用 libsoc_adapter 的命名惯例。

上层组件通过 `IDriverFactory::get_instance().get_driver("Xyz")` 获取驱动引用，加锁后执行读写操作，对底层硬件差异透明。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `IDriver::init(void*, uint32_t)` | 回调 | C++ 纯虚 | 驱动初始化，由厂商实现 |
| `IDriver::config(int32_t, void*, uint32_t)` | 回调 | C++ 纯虚 | 驱动实例配置，config 完成后才能调用其他方法 |
| `IDriver::lock(int32_t)` | 回调 | C++ 纯虚 | 设备读写锁（进程锁），同一设备的锁跨 IDriver 实例共享 |
| `IDriver::unlock(int32_t)` | 回调 | C++ 纯虚 | 设备解锁 |
| `IDriver::get_version()` | 回调 | C++ 纯虚 | 获取驱动版本信息字符串 |
| `IDriver::free()` | 回调 | C++ 虚（默认空实现） | 驱动资源释放，析构时自动调用 |
| `IDriverFactory::get_instance()` | 静态工厂 | C++ | 获取驱动工厂单例 |
| `IDriverFactory::set_driver_path()` | 配置 | C++ 纯虚 | 设置 .so 存放路径，默认 /opt/bmc/bcal |
| `IDriverFactory::get_driver(name)` | 按需加载 | C++ 纯虚 | 加载 `lib<name>.so` 并返回驱动实例，失败抛 std::runtime_error |
| `IDriverFactory::get_driver_list()` | 查询 | C++ 纯虚 | 获取所有已加载驱动名称列表 |
| `IDriverFactory::get_driver_load_info()` | 查询 | C++ 纯虚 | 获取所有驱动的加载状态/耗时/错误信息 |
| `IDriverFactory::remove_driver(name)` | 卸载 | C++ 纯虚 | 调用 destroy_driver 销毁实例并 dlclose 卸载 so |
| `create_driver` | C-ABI 入口 | 函数指针 | 每个 .so 必须导出，签名 `IDriver* (*)()` |
| `destroy_driver` | C-ABI 入口 | 函数指针 | 每个 .so 必须导出，签名 `void (*)(IDriver*)` |

### 子类驱动接口一览

BCAL 定义了 22 种硬件驱动接口，全部继承自 IDriver：

| 驱动类 | 命名空间 | 命名空间 | 典型操作 |
|--------|---------|---------|
| `Adc` | DRIVER_ADC | 模数转换 | `read(index) -> uint32_t` (mV) |
| `Bt` | DRIVER_BT | IPMI BT 总线 | `read/write/setatn` |
| `Canbus` | DRIVER_CANBUS | CAN 总线 | `read/write/set_speed/set_filter/reset` |
| `Edma` | DRIVER_EDMA | 增强 DMA | 数据传输 |
| `Efuse` | DRIVER_EFUSE | 电子保险丝 | 读写 |
| `Gpio` | DRIVER_GPIO | 通用 IO | `read/write/set_interrupt/get_interrupt` |
| `I2c` | DRIVER_I2C | I2C 总线 | `read/write/slave_cache_read/slave_cache_write/reset` |
| `Ipmb` | DRIVER_IPMB | IPMB 协议 | `read/write/request_response` |
| `Jtag` | DRIVER_JTAG | JTAG 调试 | `read/write/tap_reset/set_speed` |
| `Kcs` | DRIVER_KCS | KCS 接口 | `read/write/setatn` |
| `Localbus` | DRIVER_LOCALBUS | 本地总线 | `read/write/get_config/set_config` |
| `Mctp/PcieVdm` | DRIVER_PCIEVDM | MCTP over PCIe | `write/read/reset` |
| `Mdio` | DRIVER_MDIO | MDIO 管理 | `read/write` |
| `Mem` | DRIVER_MEM | 内存映射 | `read/write/unmap` |
| `Mmc` | DRIVER_MMC | MMC/SD 卡 | 存储操作 |
| `Peci` | DRIVER_PECI | PECI 接口 | `reset/read` (CPU 诊断) |
| `Pwm` | DRIVER_PWM | 脉宽调制 | `read/set_duty/set_polarity/enable` |
| `Sol` | DRIVER_SOL | 串口-over-LAN | `open/close/read/write/set_share` |
| `Spi` | DRIVER_SPI | SPI 总线 | `read/write` (带片选 cs) |
| `Trng` | DRIVER_TRNG | 真随机数 | `reset/read/get_rand_seed` |
| `Uart` | DRIVER_UART | 串口 | `open/close/read/select_read/write/send_break/set_baud_rate/connect` |
| `UsbDrd` | DRIVER_USB_DRD | USB 双角色 | `set_role/get_role` |
| `Usb` | DRIVER_USB | USB 复合设备 | `connect/disconnect/is_connected` (含 Mouse/Keyboard/Cdrom/Floppy/FlashDrive 子类) |
| `Wdt` | DRIVER_WDT | 看门狗 | `clear/set_feed_mode/enable_wdt/abnormal_reset` |

## 3. 内部模块

```
E:\openUBMC2\bcal\include\bcal/
    ├── driver.h         # IDriver 基类 & IDriverFactory 工厂 & driver_load_info 结构
    ├── adc.h            # ADC 模数转换驱动接口
    ├── bt.h             # IPMI BT (Block Transfer) 驱动接口
    ├── canbus.h         # CAN 总线驱动接口
    ├── edma.h           # 增强 DMA 驱动接口
    ├── efuse.h          # 电子保险丝驱动接口
    ├── gpio.h           # GPIO 驱动接口
    ├── i2c.h            # I2C 驱动接口
    ├── ipmb.h           # IPMB 协议驱动接口
    ├── jtag.h           # JTAG 调试驱动接口
    ├── kcs.h            # KCS 驱动接口
    ├── localbus.h       # 本地总线驱动接口
    ├── mctp.h           # MCTP over PCIe VDM 驱动接口
    ├── mdio.h           # MDIO 管理接口驱动
    ├── mem.h            # 内存映射驱动接口
    ├── mmc.h            # MMC/SD 卡驱动接口
    ├── peci.h           # PECI 驱动接口
    ├── pwm.h            # PWM 驱动接口
    ├── sol.h            # Serial-over-LAN 驱动接口
    ├── spi.h            # SPI 驱动接口
    ├── trng.h           # 真随机数生成器驱动接口
    ├── uart.h           # UART 驱动接口
    ├── usb_drd.h        # USB Dual Role Device 驱动接口
    ├── usb_driver.h     # USB 复合设备驱动接口 (Mouse/Keyboard/Cdrom/Floppy/FlashDrive)
    └── wdt.h            # 看门狗驱动接口

E:\openUBMC2\bcal\src/
    └── driver.cpp       # driver_factory 实现：dlopen 加载、dlsym 符号解析、C++/C-ABI 桥接
```

### driver.h
- **`IDriver` 基类**：定义 `init()` / `config()` / `lock()` / `unlock()` / `get_version()` / `free()` 六个生命周期方法，所有硬件驱动类必须继承并实现纯虚接口。
- **`IDriverFactory` 工厂**：单例模式，管理驱动的加载路径、按名加载 `get_driver()`、卸载 `remove_driver()`、查询已加载列表 `get_driver_list()` 和加载详情 `get_driver_load_info()`。
- **`driver_load_info` 结构**：记录各驱动的加载状态（成功/失败）、加载耗时（毫秒）、错误信息。
- **C-ABI 桥接**：`create_driver_func` 和 `destroy_driver_func` 函数指针类型，保证跨编译器二进制兼容。
- **设计意图**：通过纯虚接口 + dlopen 插件模式，实现编译期解耦——上层业务组件编译时只依赖头文件，运行时通过工厂加载实际的 .so 实现，不同芯片平台只需替换 so 即可迁移。

### mctp.h
- `virtual int32_t write(int32_t index, const string_view_t &data)` 发送 MCTP over PCIe VDM 消息，返回 0 表示成功。
- `virtual string_t read(int32_t index, size_t len)` 读取 MCTP over PCIe VDM 消息，返回接收到的数据。
- `virtual void reset(int32_t index)` 复位 PCIe VDM 控制器。
- **设计意图**：实现基于 PCIe Vendor Defined Message 的 MCTP (Management Component Transport Protocol) 通信（参见 DMTF DSP0238），用于 BMC 与主机之间通过 PCIe 通道的管理数据传输。`MctpPcieMsg` 结构体映射 MCTP over PCIe VDM 的消息格式（路由、类型、格式、请求者 ID、目标 ID 等）。

### trng.h
- `int32_t get_rand_seed(uint32_t real_seed[], uint32_t len)` C 链路函数，从硬件 TRNG 获取真随机种子，返回 0 成功。
- `virtual void reset() const` 复位真随机数模块。
- `virtual vector<uint32_t> read(uint32_t count)` 读取指定数量的随机数。
- **设计意图**：封装 BMC SoC 内置的 TRNG（True Random Number Generator）硬件，为上层安全组件（如 TLS/SSL 证书生成、加密密钥生成、SSH 等）提供真随机熵源。`get_rand_seed` 提供 C 语言兼容接口，方便 C 和 C++ 代码混用。

### uart.h
- `virtual uint32_t get_host_baud_rate(int32_t index)` 获取主机侧 UART 的波特率，用于自适应通信速率匹配。
- `virtual void uart_connect_uart(uint32_t src_uart, uint32_t dst_uart)` 建立 UART 到 UART 的内部转发，用于虚拟串口（如 BMC UART <-> Host UART）数据透传。
- `virtual void uart_connect_port(uint32_t src_uart, uint32_t dst_port)` 建立 UART 到 PORT 的转发（如 BMC UART <-> 外部网口），实现远程串口访问。
- `virtual void port_connect_port(uint32_t src_port, uint32_t dst_port)` 建立 PORT 到 PORT 的转发，约等于网络端口转发，支持灵活的串口重定向拓扑。
- **设计意图**：UART 驱动不仅提供基本的 `open/close/read/write/send_break/set_baud/set_parity/set_data_bits/set_stop_bits` 操作，还提供 `connect` / `query_connection` 系列方法实现**可编程的串口路由拓扑**，使得 BMC 可以在运行时动态配置哪些 UART 相互连接、哪些 UART 映射到网络端口，支撑 SOL (Serial over LAN) / 虚拟串口等高级特性。`get_host_baud_rate` 用于识别主机端速率，避免手动配置。

### usb_drd.h
- `void set_role(int32_t index, uint32_t role)` 设置 USB DRD 角色（0: Device，1: Host），支持运行时切换。
- `uint32_t get_role(int32_t index)` 查询当前 USB DRD 角色。
- **设计意图**：封装 USB Dual Role Device 控制器，允许 BMC 在 USB Device（被主机识别为设备）和 USB Host（主动连接 USB 设备）两种模式之间切换。典型场景：BMC 虚拟媒体功能——BMC 作为 USB Device 向主机提供虚拟光驱/软驱/闪存；或 BMC 作为 USB Host 读取外部 U 盘。

### usb_driver.h
- `UsbMouse`：`write(index, key, x, y)` 发送鼠标事件（左/右/中键 + 绝对/相对坐标），`set_mode()` 切换绝对/相对模式。
- `UsbKeyboard`：`write(index, keys)` 发送键盘按键（USB HID Usage Tables），`get_key_state()` 读取 Caps/Num/Scroll Lock 灯状态。
- `UsbCdrom`：`write(index, data)` 发送 SFF 协议光驱命令。
- `UsbFloppy`：`write(index, data)` 发送 UFI 协议软驱命令。
- `UsbFlashDrive`：`write(index, data)` 发送 BBB 协议闪存命令。
- **设计意图**：实现 USB 虚拟外设的复合接口。BMC 通过 USB 模拟键盘、鼠标、光驱、软驱、闪存等设备，为主机提供远程 KVM 和虚拟媒体功能。四个存储类虚拟设备（Cdrom/Floppy/FlashDrive）各自实现不同协议族（SFF/UFI/BBB），覆盖虚拟媒体的主要使用场景。

## 4. 数据流

```
上层业务组件 (ipmi_mgmt, devmon, power_mgmt, ...)
    │
    │  #include "bcal/xxx.h"
    │  IDriverFactory::get_instance().get_driver("Xyz")
    ▼
IDriverFactory (单例 driver_factory)
    │
    │  1. 检查 m_drivers 缓存
    │  2. 未命中则 dlopen("libXyz.so")
    │  3. dlsym("create_driver") 获取工厂函数
    │  4. 调用 create_driver() 创建驱动实例
    │  5. 缓存到 m_drivers map
    ▼
IDriver 子类实例 (XyzImpl)
    │
    │  lock(index) / read(index, ...) / write(index, ...) / unlock(index)
    ▼
BMC SoC 硬件寄存器 (通过 /dev/xxx, mmap, ioctl 等)
```

**调用时序**：
1. 初始化阶段：组件调用 `get_driver("Xyz")` 触发 .so 加载 → 驱动实例创建 → `init()` → `config(index, ...)`
2. 正常运行阶段：业务线程 `lock(index)` → `read/write` → `unlock(index)`，同一设备的 lock 跨 IDriver 实例共享
3. 卸载阶段：组件或平台调用 `remove_driver("Xyz")` → `destroy_driver()` → `dlclose()`

**关键约定**：
- init/config/open 类初始化操作在读写前完成，一般是单线程
- lock/unlock 使用进程锁（适应 openUBMC 的基本运行单位为组件而非进程/线程的架构）
- 读写类操作是并发加锁的主要场景
- close/free 类销毁操作在读写完全停止后执行

## 5. 依赖关系

```
← dlfcn.h          (运行时动态加载驱动 .so)
← driver.h         (自引用，所有子类头文件依赖)
← linux/can.h      (canbus 驱动引用 can_frame)
← memory           (std::shared_ptr 管理驱动生命周期)
← mutex            (std::mutex 保护工厂内部 map 并发访问)
← optional         (I2C 读操作返回值)
← stdexcept        (加载失败抛 std::runtime_error)
← stdint.h         (固定宽度整数类型)
← string           (string_t / string_view_t 类型别名)
← unordered_map    (m_drivers 和 m_load_info 的容器)
← vector           (驱动列表和加载信息列表)
← chrono           (测量 dlopen 加载耗时)
```

**下游消费者**：openUBMC 所有需要访问硬件的业务组件均通过 bcal 间接操作硬件，包括但不限于：
- `ipmi_mgmt` — IPMI 命令处理（通过 Kcs/Bt/Ipmb 驱动与 Host 通信）
- `devmon` — 设备监控（通过 I2c/Adc/Gpio/Pwm 读取传感器）
- `chassis` — 机箱管理（通过 Gpio/Wdt 控制电源和复位）
- `power_mgmt` — 电源管理（通过 Adc/Gpio/Pwm 监控和控制电源）
- `compute_mgmt` — 计算节点管理（通过 Peci/Uart 与 CPU 通信）
- `event_mgmt` — 事件管理（通过 Gpio 中断接收硬件事件）
- `bios` — BIOS 通信（通过 Kcs/Bt/Localbus）
- `pcie_device` — PCIe 设备管理（通过 Mctp/Edma）
- `general_hardware` — 通用硬件管理
- `manufacture` — 生产制造（通过 Efuse/Mem）
- `bmc_upgrade_mgmt` — BMC 固件升级（通过 Spi/Mmc）
- 以及 `account`, `fructrl`, `frudata`, `lcd_console`, `network_adapter`, `rack_mgmt` 等

## 6. 配置项

bcal 本身无运行时配置文件。配置由各驱动实现的 `config(int32_t index, void *config, uint32_t size)` 方法承载，具体配置结构体由各子类头文件定义：

| 配置结构体 | 所属驱动 | 关键字段 | 默认值 | 说明 |
|-----------|---------|---------|--------|------|
| `driver_path` | IDriverFactory | 字符串路径 | `/opt/bmc/bcal` | .so 存放路径，通过 `set_driver_path()` 修改 |
| `AdcConfig` | Adc | rate, volt_ref_src, volt_ref_val | — | ADC 采样率、参考电压源（外部/内部）、参考电压值 (mV) |
| `I2cConfig` | I2c | speed, mode, addr, use_smbus | — | I2C 速率 (100/400/3400 kbps)、主从模式、从机地址、SMBus 模式 |
| `GpioConfig` | Gpio | direction | — | GPIO 方向 (0: 输入, 1: 输出) |

其他驱动（如 Canbus、Spi、Uart、Wdt 等）通过各自专用的 setter 方法配置速率/模式等参数，而非统一 config 结构体。

## 7. 已实现创新点

1. **纯头文件驱动的插件体系**：bcal 本身编译为一个很小的 `libbcal.so`（仅含 driver_factory 实现），22 种驱动接口完全通过头文件定义 + dlopen 加载实现。新增驱动类型只需增加头文件，不影响现有编译产物。
2. **C++ / C-ABI 双桥接**：通过 `create_driver` / `destroy_driver` 两个 C 链接符号，屏蔽 C++ ABI 的不兼容问题，驱动 .so 可以使用不同编译器/标准库版本编译。
3. **跨实例共享锁**：`lock(index)` / `unlock(index)` 的锁在**不同的 IDriver 实例**之间共享同一设备的锁，确保了无论上层如何获取驱动实例，同一硬件设备的并发访问都被正确保护。
4. **加载可观测性**：`driver_load_info` 结构记录每个驱动的加载成功/失败状态、精确到微秒的加载耗时、错误信息字符串，提供了运维排障所需的可观测性。
5. **驱动列表自描述**：`get_driver_list()` / `get_driver_load_info()` 允许上层在调用前检查驱动可用性，支持优雅降级——平台不支持的驱动不加载对应 .so，业务逻辑通过返回值/异常处理兼容。
6. **UART 可编程路由**：UART 驱动的 `connect` 系列方法提供了硬件级串口路由配置能力，支持 UART-to-UART、UART-to-PORT、PORT-to-PORT 三种拓扑，为实现 SOL 和虚拟串口提供了底层抽象。
7. **USB 虚拟设备复合**：USB 驱动以继承层次（Usb → UsbMouse/UsbKeyboard/UsbCdrom/UsbFloppy/UsbFlashDrive）统一管理 BMC 作为 USB 复合设备的各种外设模拟，覆盖了 KVM 和虚拟媒体的完整场景。

## 8. 设计局限与改进方向

1. **驱动并发度受 factory 单 mutex 限制**：`get_driver` / `remove_driver` 等工厂操作全部被一个 `std::mutex` 串行化。在大量驱动并行加载场景下可能成为瓶颈。改进方向：引入读写锁（shared_mutex）或分段锁，允许并发加载不同驱动。
2. **config 参数类型不安全**：`config(int32_t, void*, uint32_t)` 使用 `void*` + `size` 传递配置，完全依赖文档约定，缺乏编译期类型检查。改进方向：考虑模板化或至少提供 constexpr 类型 ID 校验。
3. **驱动实例生命周期管理依赖 shared_ptr + 原始 dlopen handle**：`m_drivers` 中存储 `std::pair<shared_ptr<IDriver>, void*>`，两部分生命周期耦合但无强关联保证。若 handle 被 dlclose 但 shared_ptr 仍被外部持有将导致悬空指针。改进方向：使用自定义 deleter 将 dlclose 绑定到 shared_ptr 的析构。
4. **头文件中声明但未暴露的基础设施接口不完整**：如 `edma.h`, `efuse.h`, `localbus.h`, `mem.h`, `mmc.h`, `pwm.h`, `sol.h`, `mdio.h`, `jtag.h`, `ipmb.h` 等头文件已在 meson.build 中声明安装，但接口定义抽象度和可扩展性参差不齐。建议统一审查各头文件的完整度。
5. **驱动发现仅基于文件系统**：仅通过 `driver_path/lib<name>.so` 发现驱动，无驱动签名校验、版本匹配机制。改进方向：增加 so 内嵌版本号 + 兼容性矩阵，加载时校验。
6. **缺少异步/非阻塞接口**：所有驱动接口（除 UART 的 select_read 外）均为同步阻塞调用。对于需要高吞吐或低延迟的场景（如 CAN bus、SPI 批量传输），建议增加基于回调或 future 的异步接口。
7. **TRNG C/C++ 接口不一致**：trng.h 的 Trng 类提供 `reset()`/`read()` 方法，而 C 链路 `get_rand_seed()` 独立于类之外，接口设计不统一。建议 C 链路封装进统一的 Facade 类。
