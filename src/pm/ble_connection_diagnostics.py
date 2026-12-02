"""Privacy-safe exception fields for device-scan diagnostics.

Only exception type names and real numeric codes may leave the process; native
exception text is never formatted or persisted.
"""
from __future__ import annotations

import re

_MARKER = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,79}\Z")


def exception_fields(error):
    """Only real numeric codes and type names; never format native exceptions."""
    rows, seen = [], set()
    for _ in range(2):
        if error is None or id(error) in seen:
            break
        seen.add(id(error))
        name = type(error).__name__
        row = {"error_type": name if _MARKER.fullmatch(name) else "Exception"}
        for key in ("winerror", "hresult", "errno"):
            try:
                value = getattr(error, key, None)
                if type(value) is int and -(2 ** 31) <= value <= 0xFFFFFFFF:
                    row[key] = value
            except Exception:
                pass
        rows.append(row)
        try:
            error = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
        except Exception:
            break
    return {"errors": rows, "native_text": "not_collected", "error_chain_limited": error is not None}
