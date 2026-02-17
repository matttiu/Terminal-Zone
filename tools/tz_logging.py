"""Centralized logging for the Zone engine.

Provides structured logging with debug/info/warning/error levels.
All functions are module-level for easy import.
"""
from __future__ import annotations
import sys
from typing import Optional

_debug_enabled = False


def debug(msg: str, *args, **kwargs) -> None:
    if _debug_enabled:
        try:
            formatted = msg % args if args else msg
        except Exception:
            formatted = f"{msg} {args}"
        print(f"[DEBUG] {formatted}", file=sys.stderr)


def info(msg: str) -> None:
    print(f"[INFO] {msg}")


def warning(msg: str) -> None:
    print(f"[WARN] {msg}", file=sys.stderr)


def error(msg: str) -> None:
    print(f"[ERROR] {msg}", file=sys.stderr)


def log_exception(msg: str, e: Optional[Exception] = None) -> None:
    try:
        import traceback
        if e:
            print(f"[EXCEPTION] {msg}: {e}", file=sys.stderr)
        else:
            print(f"[EXCEPTION] {msg}", file=sys.stderr)
        traceback.print_exc()
    except Exception:
        print(f"[EXCEPTION] {msg}", file=sys.stderr)


def set_debug(enabled: bool) -> None:
    global _debug_enabled
    _debug_enabled = enabled


class TZLogger:
    """Logger class for backward compatibility."""
    
    def __init__(self, name: str = "zone", debug_enabled: bool = False):
        self.name = name
        self._debug_enabled = debug_enabled
    
    def debug(self, msg: str, *args, **kwargs) -> None:
        debug(msg, *args, **kwargs)
    
    def info(self, msg: str) -> None:
        info(msg)
    
    def warning(self, msg: str) -> None:
        warning(msg)
    
    def error(self, msg: str) -> None:
        error(msg)
    
    def log_exception(self, msg: str, e: Optional[Exception] = None) -> None:
        log_exception(msg, e)


log = TZLogger("zone")

__all__ = ["TZLogger", "log", "debug", "info", "warning", "error", "log_exception", "set_debug"]
