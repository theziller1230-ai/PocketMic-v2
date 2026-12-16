# PocketMic V2.2

把一只 **谷歌 Chromecast 蓝牙语音遥控器** 变成 Windows 语音输入外设：
按住遥控器语音键说话，松开后文字经豆包输入法上屏；其余按键映射为快捷键、方向键或鼠标滚轮。

当前版本：**2.2.2**，仅支持 Windows 10/11 x64。电量每 15 分钟刷新一次。更新记录见 [docs/更新记录.md](docs/更新记录.md)。

- **界面（V2.2 重构）**：Apple 极简平面风格——浅灰底、白卡、1px 细边、单一 Apple 蓝强调色；去掉阴影、渐变、毛玻璃和动画。
- **V2.2.1 小功能**：主窗口底部新增「开机自启」开关（复用 `startup_windows`，后台启动）、「复制诊断」、托盘悬停显示状态/电量、电量 ≤20% 提醒一次；并记住主窗口位置和上次页面。测试语音按钮去掉麦克风小图标，只保留文字。
- **应用图标**：深墨底白羽 squircle（与界面墨色 `#1D1D1F` 一致）；窗口标题栏、窗口/任务栏和右下角托盘统一使用同款深墨底白羽图标。图标可用 `build\make_icon.py --style ink|white|blue` 重新生成。
- **托盘小窗**：左键点托盘图标弹出 320×220 紧凑面板：
  电量、2×2 四灯、语音来源切换、测试语音；点其他窗口/再点托盘即收起。日常不打开主窗口也够用。
- **主窗口**：纯 tkinter，720×560，左侧图标导航 + 状态卡 + 按键映射；按需创建，不打开就不构造。
- 架构：桌面进程内运行桥接（in-process bridge），另派生 `--chromecast-worker` 子进程做 BLE/ETW/Frida 接收。
- 数据目录沿用旧名 `%LOCALAPPDATA%\RemoteMic\RC003\`，以保留升级前的配置和日志；这是兼容路径，不代表仍支持小米 RC003。

## 工作原理

```mermaid
flowchart LR
    R[Chromecast 遥控器] -->|BLE HID / ATVV| W[chromecast-worker<br/>ETW + Frida 接收]
    W -->|校验后的本地管道| B[PocketMic 桥接进程]
    B -->|ATVV PCM 解码| C[CABLE Input]
    C --> D[豆包输入法<br/>CABLE Output]
    B -->|按键映射| K[SendInput / 鼠标]
    B -->|运行状态| U[托盘小窗 / 主窗口]
```

1. 遥控器按键和语音包由独立接收进程捕获并校验，通过本地命名管道交给主进程。
2. 主进程把 ATVV 音频解码为 16 kHz PCM，写入 **VB-CABLE** 的 `CABLE Input`。
3. 豆包输入法从 `CABLE Output` 取音并转写；语音键同时触发配置好的豆包快捷键。
4. 普通按键由主进程映射为键盘、鼠标或程序动作。

## 安装与运行

### 1. 下载后需要自己装什么

Release 里的 zip **已经包含可执行文件和全部运行库，不需要 Python、不需要编译**。
但语音链路依赖下面三个外部组件，必须在本机装一次：

| 项目 | 说明 | 是否可一键 |
| --- | --- | --- |
| VB-CABLE 虚拟声卡 | 从 [VB-Audio](https://vb-audio.com/Cable/) 下载安装，装完重启一次。程序不捆绑驱动。 | 否，需先装驱动并重启 |
| 豆包输入法 | 麦克风选 `CABLE Output`，开启免按模式；默认快捷键右 Alt。 | 否，需单独安装 |
| 遥控器配对 | Windows 蓝牙设置中与 `Chromecast Remote` 配对一次。 | 否，系统蓝牙设置里完成 |

装好这三项之后，日常使用就是“双击 `PocketMic.exe` → 管理员授权”，没有其他步骤。
首次启动若提示安装 HID helper，按提示授权；它只用于接收进程的窄范围提权。

### 2. 启动

- 下载 Release 中的 `PocketMic-<版本>-portable-unsigned.zip`，解压到任意目录（**不要只把 exe 单独拖出来**，
  它需要同目录的 `程序文件\`）。
- **右键 `PocketMic.exe` → 以管理员身份运行**。GATT、ETW/Frida 注入和键注入都需要管理员权限。
- 关窗口 = 隐藏到托盘；托盘右键「退出程序」才真正退出。
- zip 根目录有 `使用说明.txt`，就是上面这些步骤的精简版。

### 3. 托盘小窗（V2.2）

- **左键单击托盘羽毛**：弹出 320×220 的紧凑小窗，显示电量、2×2 四灯、语音来源、测试语音。
- **右键托盘**：菜单里「打开主窗口」进入完整设置；「退出」退出程序。
- 小窗里点语音来源即可切换，点「测试语音」检查通道；点其他窗口、再点一次托盘或按 Esc 会收起。
- 小窗位置跟随托盘图标：默认在图标正上方，空间不足时自动落到下方并收进工作区。
- 小窗宽度按内容自适应，最大 340px；不打开主窗口时，主窗口对象不会构造。

### 4. 语音设置

- 主窗口「语音设置」里选择输出端点：必须是 WASAPI 的
  `CABLE Input (VB-Audio Virtual Cable)`。MME 同名项是 31 字符截断版，可能导致识别为空。
- 语音来源：`遥控器` / `内置麦克风` / `外接麦克风`（检测到额外麦克风时出现）。
  切换会重启豆包输入法并重新挂载钩子，约 1 秒内桥接会丢弃按键，等提示「可以说话了」再按。
- 录音时限可选；语音键固定为按住型（hold-to-talk）。

### 5. 豆包输入法版本适配

程序支持的是**豆包输入法（Doubao IME）**，不是任意“豆包”网页/客户端。语音注入依赖
`ImeService.exe` 的具体构建，当前内置按 SHA-256 适配以下版本：

| 豆包输入法版本 | 状态 |
| --- | --- |
| 0.9.0.0 / 0.9.1.22 / 0.9.2.7 / 0.9.3.20 / 1.0.0.23 | 已内置适配 |

- 豆包自动升级后，如果语音键不再出字，先看 `app.log` 里是否出现
  `ImeService.exe version is not verified` / `unsupported_version`。
- 新版本不需要等程序重新发版：在 `PocketMic.exe` 同目录放一个
  `doubao_profiles.json`（格式见 `src/pm/doubao_rpc.py` 的 `_merge_external_profiles`
  文档），填入新 `ImeService.exe` 的哈希、RVA 和特征字节，重启程序即可。
- 不会修改豆包安装目录；适配失败时只影响语音注入，普通按键仍然可用。

## 从源码构建

必须使用仓库内 `.venv`，并严格按 `requirements-build.txt` 锁定版本
（尤其 `winrt-*==3.2.1`；4.x 会导致遥控器枚举失败、四灯全灰）。

```bat
:: 在仓库根目录执行（不要写死盘符）
cd /d <你的仓库目录>
.venv\Scripts\python.exe -m pip install -r requirements-build.txt

:: 可选：换应用图标配色（默认 ink 深墨底白羽；换完重新构建 exe 即可）
.venv\Scripts\python.exe build\make_icon.py --style ink

:: 先退出正在运行的 PocketMic（需要管理员）
powershell -NoProfile -Command "Start-Process powershell -ArgumentList '-NoProfile','-Command','Stop-Process -Name PocketMic -Force' -Verb RunAs -WindowStyle Hidden -Wait"

rmdir /s /q dist build\pyinstaller-work
.venv\Scripts\python.exe -m PyInstaller build\PocketMic.spec --noconfirm --distpath dist --workpath build\pyinstaller-work

:: 启动（必须管理员；相对当前目录）
powershell -NoProfile -Command "Start-Process -FilePath '.\dist\PocketMic\PocketMic.exe' -Verb RunAs"
```

构建前可先跑无窗口烟测：

```bat
cd src
..\.venv\Scripts\python.exe -m pm --dry-run
```

成功输出：`dry-run: all pm modules imported successfully`。

## 目录

```
PocketMic-v2/
├─ src/launcher.py         打包入口（参数透传 / 重复启动叫起已有窗口）
├─ src/pm/                 桥接、BLE、HID、语音、配置
│  ├─ ui/                  tkinter 外壳：app/window/tray_panel/state/theme/widgets/win32/voice_source
│  └─ frida_assets/        Frida Gadget（构建必需，spec 校验 SHA-256）
├─ build/PocketMic.spec    PyInstaller 配置（不含 Qt）
├─ device-profiles/        Chromecast 设备档案
├─ docs/                   交接、审查与排障记录
├─ requirements-build.txt  唯一构建依赖清单（版本锁定）
└─ dist/PocketMic/         构建产物：PocketMic.exe + 程序文件\
```

## 日志与排障

运行期文件在用户目录，不在程序目录：

```
%LOCALAPPDATA%\RemoteMic\RC003\
├─ logs\app.log                    主日志
├─ logs\app.log.1                  轮转后的上一份
├─ logs\pocketmic-crash.log        未捕获异常 / 崩溃栈
├─ bridge-runtime-status-s1.json   四灯、电量、语音状态原始数据（界面每秒读取）
├─ config.json                     配置；当前设备设置位于 remote_settings.records
└─ key_bindings.json               按键映射
```

| 现象 | 先看 |
| --- | --- |
| 四灯有灰/红 | `bridge-runtime-status-s1.json` 的 `state` / `raw_input_state` / `hid_tap_state` / `voice_key_physicalizer_state` / `voice_runtime_state` |
| 双击没窗口 | `logs\pocketmic-crash.log` 与 `app.log` 末尾 |
| 语音不出字 | `voice_runtime_state`：`output_open_failed`=端点打不开，`host_*_failed`=豆包侧注入失败，`audio_empty`=没收到音频 |
| 电量一直未知 | 搜 `app.log` 的 `chromecast battery` 行 |
| 遥控器没反应 | 先按任意键唤醒（闲置会休眠断流），再看 `raw_input_state` 是否为 `chromecast_ready` |

## 已知限制

- 豆包升级可能断 Frida 钩子；钩子按版本适配，当前锁定版本见 `src/pm/doubao_input_profile_windows.py`。
- 遥控器深度睡眠后需按任意键唤醒；唤醒前不会广播。
- 源码模式不保证完整 HID/驱动注入，涉及输入链路的改动必须打包后验证。
- 语音来源切换需要重启豆包输入法，约 1 秒内按键会被主动丢弃。
- 无代码签名；Windows SmartScreen 可能提示，需手动允许。

## 许可与归属

本项目按 **GPL-3.0-only** 发布，全文见 [LICENSE.md](LICENSE.md)，归属说明见 [COPYRIGHT.md](COPYRIGHT.md)。

- 底座来自 `theziller1230-ai/vibe-coding-voice-remote`（GPL-3.0-only）。
- ATVV 协议常量与编解码为互操作事实的独立实现，参考了
  `xxb26553663-star/remote-bridge-hub`（GPL-3.0-only）与 vRemoter（MIT）；
  未复制上游源码行。
- 打包内含 Frida Gadget，遵循其 wxWindows Library Licence。
