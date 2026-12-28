"""e-invoice: read, check, view and create EU e-invoices (XRechnung, ZUGFeRD / Factur-X, EN 16931) in Hermes Agent.

Four tools (einvoice_read, einvoice_check, einvoice_create, einvoice_view), the CLI command ``hermes e-invoice``,
the slash command ``/e-invoice <path>`` and one skill. Standard library only. Files are read only when the
model or the user names a path; nothing is sent over the network.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from . import schemas, service
from .tools import make_handlers

logger = logging.getLogger("hermes.plugins.e_invoice")

_SKILL = Path(__file__).resolve().parent / "skills" / "handle-invoice" / "SKILL.md"
_SKILL_DESCRIPTION = ("E-invoice (XRechnung, ZUGFeRD, Factur-X) to read, check or create? Before web_search, use tool_search for the einvoice tools.")


def _cli_setup(parser) -> None:
    sub = parser.add_subparsers(dest="einvoice_cmd")
    for name, help_text in (("read", "Read an e-invoice and print a summary"), ("check", "Check an e-invoice against EN 16931 / XRechnung"),
                            ("view", "Write a readable HTML page")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("file", help=".xml or .pdf file")
        p.add_argument("--json", action="store_true", help="print the full JSON result")
    c = sub.add_parser("create", help="Create an e-invoice XML from a JSON file")
    c.add_argument("file", help="JSON file with the invoice data (same fields as the tool)")
    c.add_argument("--json", action="store_true", help="print the full JSON result")


# what the terminal and the slash command print around the texts of the check: (one, many) per count
_WORDS = {
    "en": {"valid": "OK, no errors found (%s)", "invalid": "Errors found: %s", "error": ("error", "errors"), "warning": ("warning", "warnings"), "info": ("note", "notes"),
           "created": "Created %s", "totals": "Net {net}, VAT {vat}, gross {gross} {currency}. Amount due {payable} {currency}."},
    "de": {"valid": "In Ordnung, keine Fehler gefunden (%s)", "invalid": "Fehler gefunden: %s", "error": ("Fehler", "Fehler"), "warning": ("Warnung", "Warnungen"), "info": ("Hinweis", "Hinweise"),
           "created": "Erstellt: %s", "totals": "Netto {net}, USt {vat}, brutto {gross} {currency}. Zahlbetrag {payable} {currency}."},
}


def _human(result: dict) -> str:
    words = _WORDS["de" if result.get("language") == "de" else "en"]
    if not result.get("ok"):
        lines = ["Error: %s" % result.get("error", "unknown")]
        if result.get("missing"):
            lines += ["Missing:"] + ["  - %s" % m for m in result["missing"]]
        if result.get("findings"):
            lines += ["  %s %s: %s" % (f["severity"], f["rule"], f["message"]) for f in result["findings"]]
        if result.get("next_step"):
            lines.append(result["next_step"])
        return "\n".join(lines)
    if "findings" in result:
        counts = ["%d %s" % (n, words[kind][n != 1]) for kind, n in (("error", result["counts"]["errors"]), ("warning", result["counts"]["warnings"]), ("info", result["counts"]["infos"]))]
        head = words["valid"] % ", ".join(counts[1:]) if result["valid"] else words["invalid"] % ", ".join(counts)
        return "\n".join([result.get("format", ""), head] + ["  %-7s %-10s %s" % (words[f["severity"]][0], f["rule"], f["message"]) for f in result["findings"]])
    if "html_path" in result:
        return "%s\nHTML: %s" % (result["summary"], result["html_path"])
    if "path" in result:
        return "%s\n%s" % (words["created"] % result["path"], words["totals"].format(**result["totals"]))
    return "%s\n%s" % (result.get("format", ""), result.get("summary", ""))


def register(ctx) -> None:
    def setting(key: str, default: Any = None) -> Any:
        try:
            return ctx.get_config(key, default)
        except Exception:
            return default

    handlers = make_handlers(setting)
    for schema in schemas.ALL_SCHEMAS:
        ctx.register_tool(name=schema["name"], toolset="e_invoice", schema=schema, handler=handlers[schema["name"]], emoji="🧾")

    def run_cli(args) -> None:
        cmd = getattr(args, "einvoice_cmd", None)
        if not cmd:
            print("Usage: hermes e-invoice read|check|view|create <file> [--json]")
            return
        try:
            mb = int(setting("max_file_mb", 20) or 20)
        except (TypeError, ValueError):
            mb = 20
        max_bytes = max(1, min(mb, 200)) * 1024 * 1024
        language = str(setting("language", "auto") or "auto")
        out_dir = str(setting("output_dir", "") or "")
        if cmd == "read":
            res = service.read_result(args.file, "", max_bytes, language)
        elif cmd == "check":
            res = service.check_result(args.file, "", max_bytes, language)
        elif cmd == "view":
            res = service.view_result(args.file, "", out_dir, max_bytes, language)
        else:
            try:
                spec = json.loads(Path(args.file).expanduser().read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                res = service.fail("bad_input", "The JSON file could not be read: %s" % type(exc).__name__)
            else:
                seller = setting("seller", {}) or {}
                res = service.create_result(spec, seller if isinstance(seller, dict) else {}, out_dir, language)
        print(json.dumps(res, ensure_ascii=False, indent=2) if getattr(args, "json", False) else _human(res))

    ctx.register_cli_command(name="e-invoice", help="Read, check, view and create EU e-invoices", setup_fn=_cli_setup, handler_fn=run_cli)

    def slash(raw_args: str = "", **kw) -> str:
        path = (raw_args or "").strip().strip("\"'")
        if not path:
            return "Usage: /e-invoice <path to an .xml or .pdf e-invoice>"
        try:
            mb = int(setting("max_file_mb", 20) or 20)
        except (TypeError, ValueError):
            mb = 20
        max_bytes = max(1, min(mb, 200)) * 1024 * 1024
        language = str(setting("language", "auto") or "auto")
        try:
            read = service.read_result(path, "", max_bytes, language)
            if not read.get("ok"):
                return _human(read)
            chk = service.check_result(path, "", max_bytes, language)
            return _human(read) + "\n\n" + _human(chk)
        except Exception as exc:  # noqa: BLE001
            return "e-invoice failed (%s)." % type(exc).__name__

    ctx.register_command("e-invoice", handler=slash, description="Read and check an e-invoice file")
    try:
        ctx.register_skill("handle-invoice", _SKILL, description=_SKILL_DESCRIPTION)
    except Exception:
        logger.warning("e-invoice skill was not registered", exc_info=True)
