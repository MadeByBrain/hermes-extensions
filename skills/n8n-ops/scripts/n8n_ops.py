#!/usr/bin/env python3
"""n8n-ops API helper: list workflows, find nodes that break on upgrade, summarise failed runs.

Standard library only. Every command prints JSON. The API key is read from the
environment and is never printed.

Environment:
  N8N_URL       base URL of the n8n instance, default http://127.0.0.1:5678
  N8N_API_KEY   API key (n8n: Settings > n8n API). Not needed with --from-files.

Commands:
  ping                         check the URL and the key
  workflows [--active]         list workflows (id, name, active, node count)
  readiness [--from-files P]   find nodes and settings that change or go away on upgrade
  errors [--hours N]           failed executions (status=error), grouped by workflow
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True

# Evidence: every rule names its source. Nothing here is guessed.
#   v20 = https://docs.n8n.io/changelog/v20-breaking-changes
#   v30 = https://docs.n8n.io/changelog/v30-breaking-changes
V30 = "v30"
V20 = "v20"
NB = "n8n-nodes-base."
LC = "@n8n/n8n-nodes-langchain."

# severity: removed = fails after the upgrade, off_by_default = installed but disabled
# unless NODES_EXCLUDE is changed, behavior = runs but behaves differently
RULES = {
    # Disabled by default since 2.0, NOT listed as removed in the 3.0 page.
    NB + "executeCommand": ("off_by_default", V20, "Execute Command node is disabled by default since n8n 2.0 (NODES_EXCLUDE). The 3.0 page does not list it as removed.", "Call a small HTTP service that runs the command (HTTP Request node), or set NODES_EXCLUDE=\"[]\" knowingly. See references/replacement-patterns.md."),
    NB + "localFileTrigger": ("off_by_default", V20, "Local File Trigger node is disabled by default since n8n 2.0 (NODES_EXCLUDE).", "Poll with a Schedule Trigger plus Read/Write Files from Disk, or send a webhook from the writer."),
    # Removed in 2.0
    NB + "start": ("removed", V20, "Start node was removed in n8n 2.0.", "Manual Trigger, or Execute Workflow Trigger for sub-workflows."),
    NB + "spontit": ("removed", V20, "Spontit node removed in 2.0 (service retired).", "Remove or replace with an HTTP Request node."),
    NB + "crowdDev": ("removed", V20, "crowd.dev node removed in 2.0 (service retired).", "Remove or replace with an HTTP Request node."),
    NB + "kitemaker": ("removed", V20, "Kitemaker node removed in 2.0 (service retired).", "Remove or replace with an HTTP Request node."),
    NB + "crowdDevTrigger": ("removed", V20, "crowd.dev Trigger node removed in 2.0 (service retired).", "Remove or replace with a Webhook node."),
    NB + "automizy": ("removed", V20, "Automizy node removed in 2.0 (service retired).", "Remove or replace with an HTTP Request node."),
    # Removed in 3.0
    NB + "function": ("removed", V30, "Function node (legacy) removed in 3.0.", "Code node, Run Once for All Items."),
    NB + "functionItem": ("removed", V30, "Function Item node (legacy) removed in 3.0.", "Code node, Run Once for Each Item."),
    NB + "itemLists": ("removed", V30, "Item Lists node removed in 3.0.", "Split Out, Aggregate, Sort, Limit, Remove Duplicates or Summarize, whichever matches the operation."),
    LC + "code": ("removed", V30, "LangChain Code node removed in 3.0.", "No direct replacement."),
    NB + "cron": ("removed", V30, "Cron node removed in 3.0.", "Schedule Trigger."),
    NB + "interval": ("removed", V30, "Interval node removed in 3.0.", "Schedule Trigger."),
    NB + "htmlExtract": ("removed", V30, "HTML Extract node removed in 3.0.", "HTML node, operation Extract HTML Content."),
    NB + "iCal": ("removed", V30, "iCalendar node removed in 3.0.", "Convert to File node, operation Convert to ICS."),
    NB + "moveBinaryData": ("removed", V30, "Convert to/from binary data node removed in 3.0.", "Convert to File or Extract from File."),
    NB + "readBinaryFile": ("removed", V30, "Read Binary File node removed in 3.0.", "Read/Write Files from Disk."),
    NB + "readBinaryFiles": ("removed", V30, "Read Binary Files node removed in 3.0.", "Read/Write Files from Disk."),
    NB + "writeBinaryFile": ("removed", V30, "Write Binary File node removed in 3.0.", "Read/Write Files from Disk."),
    NB + "readPDF": ("removed", V30, "Read PDF node removed in 3.0.", "Extract from File, operation Extract From PDF."),
    NB + "workflowTrigger": ("removed", V30, "Workflow Trigger node removed in 3.0.", "n8n Trigger node."),
    NB + "orbit": ("removed", V30, "Orbit node removed in 3.0 (service shut down).", "No replacement."),
    NB + "openAi": ("removed", V30, "Legacy OpenAI node removed in 3.0.", "The current OpenAI node."),
    NB + "aiTransform": ("removed", V30, "AI Transform node can no longer be added or run in 3.0.", "Code node (the report can migrate generated code)."),
    LC + "toolSerpApi": ("removed", V30, "SerpApi (Google Search) node removed in 3.0.", "HTTP Request node, as a tool, against the SerpApi REST API."),
    LC + "openAiAssistant": ("removed", V30, "OpenAI Assistant node removed in 3.0.", "OpenAI node, resource Assistant."),
    LC + "lmOpenAi": ("removed", V30, "OpenAI Model node removed in 3.0.", "OpenAI Chat Model node."),
    LC + "toolHttpRequest": ("removed", V30, "Legacy HTTP Request Tool node removed in 3.0.", "HTTP Request node connected to the Tool input of the AI Agent."),
    LC + "manualChatTrigger": ("removed", V30, "Manual Chat Trigger node removed in 3.0.", "Chat Trigger node."),
    LC + "memoryChatRetriever": ("removed", V30, "Chat Messages Retriever node removed in 3.0.", "Chat Memory Manager node."),
    LC + "memoryMotorhead": ("removed", V30, "Motorhead memory node removed in 3.0.", "Another supported memory node."),
    LC + "memoryZep": ("removed", V30, "Zep memory node removed in 3.0.", "Another supported memory node."),
    LC + "documentBinaryInputLoader": ("removed", V30, "Binary Input Loader removed in 3.0.", "Default Data Loader."),
    LC + "documentJsonInputLoader": ("removed", V30, "JSON Input Loader removed in 3.0.", "Default Data Loader."),
    LC + "documentGithubLoader": ("removed", V30, "GitHub Document Loader removed in 3.0.", "GitHub node, then Default Data Loader."),
    LC + "vectorStoreInMemoryInsert": ("removed", V30, "In Memory Vector Store Insert removed in 3.0.", "Simple Vector Store, operation Insert Documents."),
    LC + "vectorStoreInMemoryLoad": ("removed", V30, "In Memory Vector Store Load removed in 3.0.", "Simple Vector Store, operation Get Many or Retrieve Documents."),
    LC + "vectorStorePineconeInsert": ("removed", V30, "Pinecone: Insert removed in 3.0.", "Pinecone Vector Store, operation Insert Documents."),
    LC + "vectorStorePineconeLoad": ("removed", V30, "Pinecone: Load removed in 3.0.", "Pinecone Vector Store, operation Get Many or Retrieve Documents."),
    LC + "vectorStoreSupabaseInsert": ("removed", V30, "Supabase: Insert removed in 3.0.", "Supabase Vector Store, operation Insert Documents."),
    LC + "vectorStoreSupabaseLoad": ("removed", V30, "Supabase: Load removed in 3.0.", "Supabase Vector Store, operation Get Many or Retrieve Documents."),
    LC + "vectorStoreZep": ("removed", V30, "Zep Vector Store removed in 3.0.", "Another supported vector store."),
    LC + "vectorStoreZepInsert": ("removed", V30, "Zep Vector Store: Insert removed in 3.0.", "Another supported vector store."),
    LC + "vectorStoreZepLoad": ("removed", V30, "Zep Vector Store: Load removed in 3.0.", "Another supported vector store."),
}

SEV_ORDER = {"removed": 0, "off_by_default": 1, "behavior": 2}


def version_rules(node):
    """Rules that depend on typeVersion or parameters."""
    t = node.get("type", "")
    v = node.get("typeVersion", 1)
    p = node.get("parameters") or {}
    out = []
    try:
        vf = float(v)
    except (TypeError, ValueError):
        vf = 1.0
    if t == LC + "agent" and vf == 1:
        out.append(("removed", V30, "AI Agent node version 1 (older agent modes) removed in 3.0.", "Update the node to the latest version (Tools Agent)."))
    if t == NB + "editImage" and vf in (1, 1.1):
        out.append(("removed", V30, "Edit Image node versions 1 and 1.1 removed in 3.0.", "Update the node to version 2 and test the output."))
    if t == NB + "executeWorkflow" and p.get("source") in ("localFile", "url"):
        out.append(("removed", V30, "Execute Sub-workflow with source Local File or URL removed in 3.0.", "Import the sub-workflow and use source Database."))
    if t == NB + "gmailTrigger" and vf < 1.4:
        out.append(("behavior", V30, "Gmail Trigger below 1.4 runs with 1.4 behavior in 3.0 (drafts skipped, limits).", "Review the trigger, turn on Include Drafts if needed."))
    return out


def scan_text_rules(wf):
    """Expression helpers that are removed in 3.0 (string search over the workflow)."""
    blob = json.dumps(wf.get("nodes", []), ensure_ascii=False)
    out = []
    if "$getPairedItem" in blob:
        out.append(("removed", V30, "Expression helper $getPairedItem removed in 3.0.", "Use $('<node>').item, .itemMatching(i) or .pairedItem(i)."))
    for n in wf.get("nodes", []):
        if n.get("type") == NB + "code" and "$evaluateExpression" in json.dumps(n.get("parameters", {})):
            out.append(("removed", V30, "$evaluateExpression() removed from the Code node in 3.0.", "Evaluate the expression in a Set node before the Code node."))
            break
    return out


def analyse_workflow(wf):
    findings = []
    for n in wf.get("nodes", []):
        hits = []
        rule = RULES.get(n.get("type", ""))
        if rule:
            hits.append(rule)
        hits.extend(version_rules(n))
        for sev, src, msg, fix in hits:
            findings.append({
                "workflow_id": wf.get("id"),
                "workflow_name": wf.get("name"),
                "active": wf.get("active"),
                "node": n.get("name"),
                "type": n.get("type"),
                "typeVersion": n.get("typeVersion"),
                "severity": sev,
                "source": src,
                "message": msg,
                "replacement": fix,
                "disabled_node": bool(n.get("disabled")),
            })
    for sev, src, msg, fix in scan_text_rules(wf):
        findings.append({
            "workflow_id": wf.get("id"), "workflow_name": wf.get("name"), "active": wf.get("active"),
            "node": None, "type": None, "typeVersion": None,
            "severity": sev, "source": src, "message": msg, "replacement": fix, "disabled_node": False,
        })
    return findings


class Api:
    def __init__(self):
        self.base = os.environ.get("N8N_URL", "http://127.0.0.1:5678").rstrip("/")
        self.key = os.environ.get("N8N_API_KEY", "")

    def get(self, path, params=None):
        url = self.base + "/api/v1" + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        req = urllib.request.Request(url, headers={"X-N8N-API-KEY": self.key, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise SystemExit(emit_err("http_%d" % e.code, "GET %s failed (HTTP %d). 401 = wrong or missing N8N_API_KEY, 404 = wrong N8N_URL or public API disabled." % (path, e.code)))
        except urllib.error.URLError as e:
            raise SystemExit(emit_err("unreachable", "Cannot reach %s: %s" % (self.base, e.reason)))

    def paged(self, path, params=None, cap=5000):
        items, cursor = [], None
        while len(items) < cap:
            q = dict(params or {})
            q["limit"] = 100
            if cursor:
                q["cursor"] = cursor
            page = self.get(path, q)
            items.extend(page.get("data", []))
            cursor = page.get("nextCursor")
            if not cursor:
                break
        return items


def emit_err(code, msg):
    print(json.dumps({"ok": False, "error": code, "message": msg}))
    return 2


def need_key(api):
    if not api.key:
        raise SystemExit(emit_err("no_key", "Set N8N_API_KEY (n8n: Settings > n8n API > Create an API key). Do not paste it into the chat."))


def load_files(path):
    files = sorted(glob.glob(os.path.join(path, "**", "*.json"), recursive=True)) if os.path.isdir(path) else [path]
    wfs = []
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        for d in (data if isinstance(data, list) else [data]):
            if isinstance(d, dict) and "nodes" in d:
                wfs.append(d)
    return wfs


def cmd_ping(a):
    api = Api()
    need_key(api)
    page = api.get("/workflows", {"limit": 1})
    print(json.dumps({"ok": True, "url": api.base, "reachable": True, "key_accepted": True, "has_workflows": bool(page.get("data"))}))
    return 0


def cmd_workflows(a):
    api = Api()
    need_key(api)
    wfs = api.paged("/workflows", {"active": "true"} if a.active else None)
    rows = [{"id": w.get("id"), "name": w.get("name"), "active": w.get("active"), "nodes": len(w.get("nodes", [])), "updatedAt": w.get("updatedAt")} for w in wfs]
    print(json.dumps({"ok": True, "count": len(rows), "workflows": rows}, indent=2))
    return 0


def render_readiness(res):
    lines = ["scanned %d workflows, %d affected  (removed %d, off by default %d, behavior %d)" % (
        res["workflows_scanned"], res["workflows_affected"], res["counts"]["removed"], res["counts"]["off_by_default"], res["counts"]["behavior"])]
    for f in res["findings"]:
        lines.append("[%s] %s / %s  (%s v%s)" % (f["severity"], f["workflow_name"], f["node"], f["type"], f["typeVersion"]))
        lines.append("    %s" % f["message"])
        lines.append("    fix: %s" % f["replacement"])
    return "\n".join(lines)


def render_errors(res):
    lines = ["%d failed runs in the last %dh, %d workflows" % (res["failed_runs_total"], res["window_hours"], res["workflows_with_errors"])]
    for g in res["groups"]:
        e = g["latest_error"]
        lines.append("%dx  %s  (last %s)" % (g["failed_runs"], g["workflow_name"], g["latest_started"]))
        lines.append("    node: %s  error: %s" % (e["node"], e["message"]))
    return "\n".join(lines)


def cmd_readiness(a):
    if a.from_files:
        wfs = load_files(a.from_files)
        origin = "files"
    else:
        api = Api()
        need_key(api)
        wfs = api.paged("/workflows")
        origin = "api"
    findings = []
    for w in wfs:
        findings.extend(analyse_workflow(w))
    findings.sort(key=lambda f: (SEV_ORDER[f["severity"]], str(f["workflow_name"])))
    counts = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV_ORDER}
    affected = sorted({f["workflow_id"] for f in findings})
    res = {
        "ok": True, "origin": origin, "workflows_scanned": len(wfs), "workflows_affected": len(affected),
        "counts": counts, "findings": findings,
        "not_covered": [
            "Instance settings and environment variables (see references/v3-breaking-changes.md, section Instance settings).",
            "Community nodes (not part of the n8n breaking change lists).",
            "Behavior changes that depend on data (for example Always Output Data on If or Switch).",
            "Use Settings > Migration Report on a 2.x instance for the full automatic scan before the 3.0 upgrade.",
        ],
    }
    print(render_readiness(res) if a.text else json.dumps(res, indent=2))
    return 1 if counts["removed"] or counts["off_by_default"] else 0


def short(s, n=300):
    s = re.sub(r"\s+", " ", str(s or ""))
    return s if len(s) <= n else s[: n - 3] + "..."


def cmd_errors(a):
    api = Api()
    need_key(api)
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=a.hours)
    runs = api.paged("/executions", {"status": "error", "includeData": "false"}, cap=a.limit)
    names = {w["id"]: w.get("name") for w in api.paged("/workflows")}
    groups = {}
    for r in runs:
        started = r.get("startedAt") or ""
        try:
            ts = dt.datetime.fromisoformat(started.replace("Z", "+00:00"))
        except ValueError:
            ts = None
        if ts and ts < since:
            continue
        g = groups.setdefault(r.get("workflowId"), {"workflow_id": r.get("workflowId"), "workflow_name": names.get(r.get("workflowId")), "failed_runs": 0, "latest_execution_id": None, "latest_started": None, "modes": {}})
        g["failed_runs"] += 1
        g["modes"][r.get("mode")] = g["modes"].get(r.get("mode"), 0) + 1
        if g["latest_started"] is None or started > g["latest_started"]:
            g["latest_started"], g["latest_execution_id"] = started, r.get("id")
    for g in groups.values():
        d = api.get("/executions/%s" % g["latest_execution_id"], {"includeData": "true"})
        rd = ((d.get("data") or {}).get("resultData")) or {}
        err = rd.get("error") or {}
        node = err.get("node")
        g["latest_error"] = {
            "message": short(err.get("message")),
            "node": (node.get("name") if isinstance(node, dict) else node) or rd.get("lastNodeExecuted"),
            "node_type": node.get("type") if isinstance(node, dict) else None,
            "description": short(err.get("description")),
        }
    rows = sorted(groups.values(), key=lambda g: -g["failed_runs"])
    res = {"ok": True, "window_hours": a.hours, "failed_runs_total": sum(g["failed_runs"] for g in rows), "workflows_with_errors": len(rows), "groups": rows, "note": "Error text is shortened. Open the execution in n8n for the full trace."}
    print(render_errors(res) if a.text else json.dumps(res, indent=2))
    return 1 if rows else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ping").set_defaults(fn=cmd_ping)
    w = sub.add_parser("workflows")
    w.add_argument("--active", action="store_true")
    w.set_defaults(fn=cmd_workflows)
    r = sub.add_parser("readiness")
    r.add_argument("--from-files", metavar="PATH", help="scan exported workflow JSON (file or folder) instead of the API")
    r.add_argument("--text", action="store_true", help="short human-readable output instead of JSON")
    r.set_defaults(fn=cmd_readiness)
    e = sub.add_parser("errors")
    e.add_argument("--hours", type=int, default=24)
    e.add_argument("--limit", type=int, default=500, help="max failed executions to read")
    e.add_argument("--text", action="store_true", help="short human-readable output instead of JSON")
    e.set_defaults(fn=cmd_errors)
    a = p.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()
