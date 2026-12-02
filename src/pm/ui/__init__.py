"""PocketMic 的 tkinter 界面外壳。

约定：
- 只用标准库：tkinter/ttk + ctypes（Win32 托盘、圆角、DPI）。
- 后端（pm 包里的蓝牙/HID/豆包钩子模块）保持后端职责，本包只读状态、调动作。
- 视觉常量集中在 theme.py；Win32 细节集中在 win32.py。
"""
