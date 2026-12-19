# Breaking changes the readiness check knows

Sources, read on 2026-12-18:

- n8n 2.0: https://docs.n8n.io/changelog/v20-breaking-changes
- n8n 3.0: https://docs.n8n.io/changelog/v30-breaking-changes
- Migration report (n8n 2.x only): https://docs.n8n.io/changelog/v30-migration-tool

The rule table in `scripts/n8n_ops.py` was also compared with the node catalogs (`dist/types/nodes.json`) inside the official images `n8nio/n8n:1.100.1` and `n8nio/n8n:3.5.4`: every node type the rules call removed is present in 1.100.1 and absent in 3.5.4, and no node type missing in 3.5.4 lacks a rule. `executeCommand` and `localFileTrigger` are present in 3.5.4.

## Execute Command and Local File Trigger

- **2.0 page:** "n8n will disable the `ExecuteCommand` and `LocalFileTrigger` nodes by default because they pose security risks." Migration path: remove them from the disabled list via `NODES_EXCLUDE`, for example `NODES_EXCLUDE="[]"`.
- **3.0 page:** the node is not in the list of removed nodes.
- **Observed** on a throwaway instance: going from 1.100.1 to 3.5.4 with the same data volume, a workflow with an Execute Command node logs `Workflow cannot run on this instance ... Unrecognized node type: n8n-nodes-base.executeCommand` and its webhook answers with an error. With `NODES_EXCLUDE=[]` on the new container the same workflow runs. So the check reports it as `off_by_default`, not as `removed`.

## Removed in 3.0 (check severity `removed`)

Function, Function Item, Item Lists, LangChain Code, Cron, Interval, HTML Extract, iCalendar, Convert to/from binary data, Read Binary File, Read Binary Files, Write Binary File, Read PDF, Workflow Trigger, Orbit, legacy OpenAI, OpenAI Assistant, OpenAI Model, legacy HTTP Request Tool, SerpApi (Google Search), Manual Chat Trigger, Chat Messages Retriever, Motorhead, Zep memory, Binary Input Loader, JSON Input Loader, GitHub Document Loader, the Insert and Load vector store nodes for In Memory, Pinecone, Supabase and Zep, AI Transform.

Version based: AI Agent node version 1, Edit Image versions 1 and 1.1, Execute Sub-workflow with source Local File or URL. Expressions: `$getPairedItem` (all nodes), `$evaluateExpression()` in the Code node.

Replacements are in `replacement-patterns.md`. The 3.0 page states what happens: a workflow with a removed node fails when it runs, and a published one does not activate when n8n 3.0 starts.

## Removed in 2.0 (check severity `removed`)

Start node, and the nodes of retired services: Spontit, crowd.dev (and its trigger), Kitemaker, Automizy.

## Behavior change (check severity `behavior`)

Gmail Trigger below version 1.4 runs with 1.4 behavior in 3.0 (drafts skipped, poll limit, sent and scheduled mail does not trigger).

## Instance settings (not scanned, tell the user to check)

From the 3.0 page, for a Docker setup:

- Binary data folder `~/.n8n/binaryData` is renamed to `~/.n8n/storage` on first start. If both exist, n8n 3.0 stops with an error. A volume mounted at the old path needs a new mount or `N8N_STORAGE_PATH`.
- `N8N_DEFAULT_BINARY_DATA_MODE=default` is no longer valid (switches to `filesystem`).
- `N8N_UNVERIFIED_PACKAGES_ENABLED` defaults to `false`: unverified community nodes stop loading.
- `N8N_RUNNERS_TASK_TIMEOUT` default drops from 300 to 60 seconds.
- A Content Security Policy is enforced by default. Proxy-injected scripts and conflicting proxy CSP headers break the editor.
- The Slack API credential needs the signing secret, otherwise published workflows with a Slack Trigger do not activate.
- Removed variables: `N8N_PRE_EXECUTE_ERROR_CREATES_EXECUTION`, `OFFLOAD_MANUAL_EXECUTIONS_TO_WORKERS`, `N8N_DB_PING_TIMEOUT` (use `DB_PING_TIMEOUT_MS`), `N8N_WORKFLOW_TAGS_DISABLED`.
- Compression node limits are lower (256 MiB and 1,000 entries).
- Self-hosted n8n must run in Docker. npm and `npx n8n` installs are no longer supported.
- MySQL and MariaDB as storage backend were dropped in 2.0.

## Migration report

On a 2.x instance, Settings > Migration Report lists the same kind of findings (and more, for example instance issues) and can migrate some nodes automatically. From n8n 3.5.0 the report is no longer shown. This is why the upgrade procedure goes through the newest 2.x before 3.x.

## Keeping the table current

When n8n publishes a new breaking change page, add rows to `RULES` in `scripts/n8n_ops.py` with the page as source, then repeat the catalog comparison: extract `dist/types/nodes.json` from the old and the new image with `docker create` and `docker cp`, and diff the `name` fields per package.
