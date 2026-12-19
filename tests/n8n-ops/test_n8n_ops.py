"""Tests for the n8n-ops readiness rules (no n8n instance needed)."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "..", "skills", "n8n-ops", "scripts", "n8n_ops.py")
spec = importlib.util.spec_from_file_location("n8n_ops", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def wf(*nodes, name="t"):
    return {"id": "1", "name": name, "active": True,
            "nodes": [dict({"name": "N%d" % i, "typeVersion": 1, "parameters": {}}, **n) for i, n in enumerate(nodes)]}


class ReadinessRules(unittest.TestCase):
    def sev(self, node):
        return [(f["severity"]) for f in mod.analyse_workflow(wf(node))]

    def test_execute_command_is_off_by_default_not_removed(self):
        self.assertEqual(self.sev({"type": "n8n-nodes-base.executeCommand"}), ["off_by_default"])

    def test_function_node_removed(self):
        self.assertEqual(self.sev({"type": "n8n-nodes-base.function"}), ["removed"])

    def test_current_nodes_clean(self):
        for t in ("n8n-nodes-base.code", "n8n-nodes-base.httpRequest", "n8n-nodes-base.scheduleTrigger", "n8n-nodes-base.webhook"):
            self.assertEqual(self.sev({"type": t, "typeVersion": 2}), [], t)

    def test_agent_v1_removed_latest_clean(self):
        self.assertEqual(self.sev({"type": "@n8n/n8n-nodes-langchain.agent", "typeVersion": 1}), ["removed"])
        self.assertEqual(self.sev({"type": "@n8n/n8n-nodes-langchain.agent", "typeVersion": 2}), [])

    def test_langchain_removed_node(self):
        self.assertEqual(self.sev({"type": "@n8n/n8n-nodes-langchain.memoryZep"}), ["removed"])

    def test_execute_workflow_local_file(self):
        self.assertEqual(self.sev({"type": "n8n-nodes-base.executeWorkflow", "parameters": {"source": "localFile"}}), ["removed"])
        self.assertEqual(self.sev({"type": "n8n-nodes-base.executeWorkflow", "parameters": {"source": "database"}}), [])

    def test_paired_item_helper(self):
        w = wf({"type": "n8n-nodes-base.set", "parameters": {"value": "={{ $getPairedItem(0) }}"}})
        self.assertEqual([f["severity"] for f in mod.analyse_workflow(w)], ["removed"])

    def test_from_files_exit_code(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "a.json"), "w") as fh:
                json.dump([wf({"type": "n8n-nodes-base.cron"})], fh)
            self.assertEqual(len(mod.load_files(d)), 1)


if __name__ == "__main__":
    unittest.main()
