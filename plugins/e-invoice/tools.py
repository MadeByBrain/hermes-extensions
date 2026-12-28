"""Tool handlers: always JSON, never an exception."""
from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict

from . import service

logger = logging.getLogger("hermes.plugins.e_invoice")


def _settings(setting: Callable[[str, Any], Any]) -> Dict[str, Any]:
    try:
        mb = int(setting("max_file_mb", 20) or 20)
    except (TypeError, ValueError):
        mb = 20
    seller = setting("seller", {}) or {}
    return {"max_bytes": max(1, min(mb, 200)) * 1024 * 1024, "language": str(setting("language", "auto") or "auto"),
            "out_dir": str(setting("output_dir", "") or ""), "seller": seller if isinstance(seller, dict) else {}}


def _dump(obj: Dict[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _guard(fn: Callable[[], Dict[str, Any]]) -> str:
    try:
        return _dump(fn())
    except Exception as exc:  # noqa: BLE001  tools never raise
        logger.warning("e-invoice tool failed: %s", type(exc).__name__, exc_info=True)
        return _dump({"ok": False, "error": "Unexpected error (%s)." % type(exc).__name__, "error_type": "internal",
                      "next_step": "Report this to the plugin maintainer with the file type; do not retry in a loop."})


def make_handlers(setting: Callable[[str, Any], Any]) -> Dict[str, Callable[..., str]]:
    def read(args: Dict[str, Any], **kw) -> str:
        args = args if isinstance(args, dict) else {}
        s = _settings(setting)
        return _guard(lambda: service.read_result(str((args or {}).get("path") or ""), str((args or {}).get("xml") or ""), s["max_bytes"], s["language"]))

    def check(args: Dict[str, Any], **kw) -> str:
        args = args if isinstance(args, dict) else {}
        s = _settings(setting)
        return _guard(lambda: service.check_result(str((args or {}).get("path") or ""), str((args or {}).get("xml") or ""), s["max_bytes"], s["language"]))

    def view(args: Dict[str, Any], **kw) -> str:
        args = args if isinstance(args, dict) else {}
        s = _settings(setting)
        return _guard(lambda: service.view_result(str((args or {}).get("path") or ""), str((args or {}).get("xml") or ""), s["out_dir"], s["max_bytes"], s["language"]))

    def create(args: Dict[str, Any], **kw) -> str:
        args = args if isinstance(args, dict) else {}
        s = _settings(setting)
        spec = (args or {}).get("invoice")
        if isinstance(spec, str):
            try:
                spec = json.loads(spec)
            except ValueError:
                return _dump({"ok": False, "error": "invoice must be an object, not text.", "error_type": "bad_input"})
        if not isinstance(spec, dict):
            return _dump({"ok": False, "error": "Parameter 'invoice' is missing.", "error_type": "missing_input",
                          "next_step": "Collect the invoice data from the user and call again with the object 'invoice'."})
        return _guard(lambda: service.create_result(spec, s["seller"], s["out_dir"], s["language"]))

    return {"einvoice_read": read, "einvoice_check": check, "einvoice_create": create, "einvoice_view": view}
