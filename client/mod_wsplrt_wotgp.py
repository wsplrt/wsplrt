# -*- coding: utf-8 -*-
"""Lesta production gui/mods entry point (mod_*.pyc -> init/fini)."""


def _report_exception():
    """Last-resort diagnostic boundary: never raise into BigWorld gui/mods."""
    try:
        import traceback
        traceback.print_exc()
    except Exception:
        pass


def init():
    try:
        from wsplrt_wotgp.runtime import get_client
        get_client().init()
    except Exception:
        # Import errors happen before WotgpClient.init() and its _fail handler.
        # Keep them out of the client's mod loader and preserve a diagnostic.
        _report_exception()


def fini():
    try:
        from wsplrt_wotgp.runtime import get_client
        get_client().fini()
    except Exception:
        _report_exception()
