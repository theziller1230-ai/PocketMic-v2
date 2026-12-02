"""Standalone PyInstaller entry point (XRBM-021 In-scope item 1).

PyInstaller's ``Analysis()`` executes its entry script as a top-level
module with NO parent package, regardless of where that script lives on
disk or what package it is a sibling of - see the red baseline recorded in
the XRBM-021 task book. Analyzing ``pm/__main__.py`` directly was
therefore always broken for a frozen build: that file legitimately uses
package-relative imports (``from . import ...``, correct for its OTHER
entry point, ``python -m pm``), and those imports raise
``ImportError: attempted relative import with no known parent package`` the
moment the frozen executable actually runs - even though the PyInstaller
*build* itself completes without error, since static analysis never
executes the script.

This launcher is intentionally NOT part of the ``pm`` package (it
lives outside ``src/pm/``, as a sibling of it under ``src/``) and
contains nothing but a single absolute import plus a call - it never has a
parent package either, but an ABSOLUTE import does not need one.
build/RemoteMicRC003.spec's ``Analysis()`` now points here instead of
at the package's own ``__main__.py``, which keeps every module inside the
package on ordinary package-relative imports (unchanged, including
``__main__.py`` itself) while giving PyInstaller a true top-level script
that can actually run once frozen.
"""

from __future__ import annotations

import sys

if len(sys.argv) >= 4 and sys.argv[1] == "--list-remote-devices":
    import remote_scan_bootstrap
    remote_scan_bootstrap.activate()
    remote_scan_bootstrap.mark("entrypoint_import")

from pm.__main__ import main

def _raise_existing_window() -> bool:
    """已经在运行时，双击只把已有窗口叫到前台（不重启服务、不静默退出）。"""

    if len(sys.argv) > 1 and sys.argv[1:] != ["--settings"]:
        return False
    try:
        from pm import config, single_instance

        if not single_instance.application_instance_running():
            return False
        # 用请求文件而不是窗口属性/事件：跨完整性级别、跨构建都可靠。
        (config.config_root() / "pocketmic-show.request").write_text(
            str(__import__("time").time()), encoding="utf-8"
        )
        return True
    except Exception:  # noqa: BLE001
        return False


if __name__ == "__main__":
    if _raise_existing_window():
        raise SystemExit(0)
    main()
