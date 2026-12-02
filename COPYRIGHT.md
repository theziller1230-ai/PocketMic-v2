# 版权与第三方归属（PocketMic V2）

PocketMic V2 以 **GPL-3.0-only** 发布。完整许可文本见 `LICENSE.md`。

## 本项目

Copyright (C) 2026 PocketMic V2 contributors

- 原始底座：`theziller1230-ai/vibe-coding-voice-remote`（GPL-3.0-only）
- 本版本（1.0.110 起）重写了界面与语音链路，并移除了旧的小米 RC003 运行时。

## 协议与算法参考

- **ATVV（Android TV Voice-over-BLE）**：`src/pm/atvv_protocol.py`、
  `src/pm/atvv_session.py` 为互操作事实（GATT UUID、控制 opcode、IMA/DVI ADPCM 表）的独立实现。
  参考项目：
  - `xxb26553663-star/remote-bridge-hub`（GPL-3.0-only）
  - vRemoter（MIT）
  未复制上述项目的源码行。
- **HID/Frida 注入思路**：参考 `remote-bridge-hub` 的 HID tap 方向；
  Chromecast 接收进程使用独立的 Frida Gadget 注入实现。

## 运行时依赖

| 组件 | 许可 | 说明 |
| --- | --- | --- |
| Frida / Frida Gadget | wxWindows Library Licence | 打包内含 `frida-gadget-*.dll.xz` |
| Python | PSF License | 由 PyInstaller 打包 |
| ctypes/winrt 等 Windows 组件 | 各自许可 | 通过 `requirements-build.txt` 安装，不随源码再分发 |
| VB-CABLE | VB-Audio 自有许可 | **不随本项目分发**，需用户自行安装 |

## 字体与图标

界面使用系统字体与仓库内 `src/pm/assets/icons/` 图标；未嵌入第三方字体文件。

## 上游 GPL 说明

本项目是 GPL-3.0-only 程序的衍生作品。分发二进制时须同时提供
`LICENSE.md`、本归属文件与对应源码；修改后的源码同样按 GPL-3.0-only 提供。
