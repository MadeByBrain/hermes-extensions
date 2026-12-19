---
name: n8n-ops
description: Use when upgrading or auditing a self-hosted n8n in Docker.
version: 1.0.0
author: MadeByBrain
license: MIT
platforms: [linux, macos]
required_environment_variables:
  - name: N8N_API_KEY
    prompt: n8n API key (only for the workflow and failed-run commands)
    help: "In n8n: Settings > n8n API > Create an API key. The upgrade script does not need it. Set N8N_URL as well if n8n is not on http://127.0.0.1:5678."
metadata:
  hermes:
    tags: [n8n, Docker, Upgrade, Backup, Migration, Workflows, DevOps]
    related_skills: [hermes-healthcheck]
    homepage: https://github.com/MadeByBrain/hermes-extensions
---

# n8n Ops

Three jobs for a self-hosted n8n that runs as a Docker container:

1. **Upgrade with a backup and a way back.** `n8n_upgrade.py` exports workflows and credentials, stops the container, tars the data volume with a sha256, recreates the container on the new image with the same volume, ports and env, and can restore the old state.
2. **Readiness check before an upgrade.** `n8n_ops.py readiness` reads every workflow through the n8n API (or from exported JSON files) and lists nodes that the n8n 2.0 and 3.0 breaking-change pages remove, disable or change, with the replacement.
3. **Workflows and failed runs.** `n8n_ops.py workflows` lists workflows, `n8n_ops.py errors` groups executions with status `error` by workflow and shows the last error message and node.

All scripts are Python standard library only, print JSON (or `--text`), never print the API key, and the upgrade script is a dry run until you pass `--apply`.

## When to Use

- The user wants to update n8n ("is it safe to go to the next version", "make a backup first", "how do I go back").
- The user asks what will break when they move to n8n 2.x or 3.x, or whether the Execute Command node still works.
- The user asks which workflows exist, which ones fail, or why a workflow stopped working after an update.

Not for: n8n in Docker Compose with Postgres as a one-click upgrade (see Pitfalls), n8n Cloud, or building new workflows.

## Quick Reference

```bash
OPS=${HERMES_SKILL_DIR}/scripts/n8n_ops.py
UPG=${HERMES_SKILL_DIR}/scripts/n8n_upgrade.py
python3 $OPS ping                       # URL reachable, key accepted
python3 $OPS workflows [--active]       # id, name, active, node count
python3 $OPS readiness [--text]         # exit 1 = findings
python3 $OPS readiness --from-files DIR # scan exported workflow JSON, no API needed
python3 $OPS errors --hours 24 [--text] # exit 1 = failed runs
python3 $UPG plan <container> --to <image:tag>
python3 $UPG upgrade <container> --to <image:tag> --dir <backup-root> [--env KEY=VAL] [--apply]
python3 $UPG rollback <container> --backup <backup-folder> [--apply]
```

`N8N_URL` and `N8N_API_KEY` come from the environment. If the key is missing, ask the user to export it in their own terminal. Never ask them to paste it into the chat.

Evidence behind every rule (page, node type, replacement): `references/v3-breaking-changes.md`. Replacement recipes: `references/replacement-patterns.md`. Upgrade and rollback details: `references/upgrade-and-rollback.md`.

## Procedure: upgrade

1. **Find the container and the plan** (read only): `docker ps --format '{{.Names}} {{.Image}}'`, then `python3 $UPG plan <container> --to <image:tag>`. Check `compose` and `postgres` in the answer. Compose: use `backup` here, change the tag in the compose file yourself. Postgres: dump the database first.
2. **Pick the next step, not the last one.** The n8n 3.0 page says the migration report exists on 2.x instances and is gone from 3.5.0. From 1.x go to the newest 2.x first, run the report, then 3.x. Read `references/upgrade-and-rollback.md` for the order.
3. **Run the readiness check** against the running instance: `python3 $OPS readiness --text`. Explain every finding. `removed` means the workflow fails after the upgrade, `off_by_default` means the node still exists but is switched off unless `NODES_EXCLUDE` is changed. Fix or accept each one before you continue.
4. **Dry run, then apply** after the user says yes: `python3 $UPG upgrade <container> --to <image:tag> --dir <backup-root>` shows the backup folder and the steps. Add `--apply` to run it. Add `--env NODES_EXCLUDE=[]` only if the user decided to keep Execute Command knowingly.
5. **Verify**: the answer has `healthy`, `version_in_log` and `log_problems` (for example "Unrecognized node type"). Run `python3 $OPS errors --hours 1 --text` and `python3 $OPS workflows --active`, then trigger one important workflow.
6. **Way back**: the answer prints the exact rollback command. Database migrations only go forward, so rollback restores the volume from the tarball (sha256 checked) and starts the old container on the old image. Anything that ran after the backup is gone. Say that before running it.

## Procedure: readiness

1. `python3 $OPS readiness --text` (or `--from-files <export-folder>` for a backup).
2. Group the answer for the user: first `removed`, then `off_by_default`, then `behavior`. For each node say the workflow, the node, what happens and the replacement.
3. Read `not_covered` to the user: instance settings, community nodes and data-dependent behavior are not scanned. On a 2.x instance, open Settings > Migration Report for the complete scan.
4. To replace a node, read `references/replacement-patterns.md`. Change a copy first, never an active workflow without a fresh backup.

## Procedure: failed runs

1. `python3 $OPS errors --hours 24 --text`. Each group is one workflow with the count, the last time and the last error message and node.
2. Separate causes: an error in the same node every time (config or an upstream service), errors only after an upgrade (check `readiness`), errors only in `mode: trigger` or `webhook` (input data).
3. Report: workflow, count, node, message, your guess at the cause, one next step. For the full trace tell the user to open the execution in n8n.

## Pitfalls

- **Execute Command is not removed in 3.0.** The 2.0 page says Execute Command and Local File Trigger are disabled by default (`NODES_EXCLUDE`), and the 3.0 page does not list them as removed. A workflow with that node stops running after the jump from 1.x to 3.x unless `NODES_EXCLUDE=[]` is set. Say "switched off by default", not "removed".
- **The container needs a persistent data mount** at `/home/node/.n8n`. Without it the upgrade script stops, because the data would be lost with the old container.
- **Docker Compose and Postgres are not automated.** The script refuses `upgrade` and `rollback` for compose-managed containers and warns for Postgres. Back up the database with `pg_dump` and use the compose file for the new tag.
- **Credentials stay encrypted in the export.** The export is useless without the instance encryption key. The key is in the container env or in the `config` file in the volume. The backup folder holds both and is created with mode 700. Keep it that way and do not paste its contents anywhere.
- **Healthy is not the same as working.** `/healthz` answers before workflows are loaded. Read `log_problems` and run a real workflow.
- **Never touch an n8n you were not asked about.** Name the container explicitly, do not loop over `docker ps`.
- **Disk space.** The backup is a tarball of the volume plus an image pull. Check `df -h` first.
- **Check the numbers you report.** Quote counts and messages from the script output, not from memory.

## Verification Checklist

- [ ] `plan` shows the right container, image and data source.
- [ ] Backup folder has `volume.tar.gz`, `volume.tar.gz.sha256`, `export/workflows/`, `manifest.json`.
- [ ] After the upgrade: `healthy` is a URL, `version_in_log` is the target version, `log_problems` is empty or explained.
- [ ] `errors --hours 1` shows no new failed runs, one important workflow was triggered.
- [ ] The user knows the rollback command and that it drops data written after the backup.
