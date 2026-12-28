# Changelog

Each entry has its own changelog and tags (`<name>-vX.Y.Z`). Release notes are taken from the sections below.

Repository: weekly compatibility check against the latest Hermes Agent release (GitHub Actions, `.github/workflows/compat.yml`), no change to any entry.

## e-invoice-v1.0.0

First release of the plugin `e-invoice` for EU e-invoices. An XRechnung is plain XML, and a ZUGFeRD or Factur-X invoice is a PDF with XML inside. Your agent now reads both and explains them in plain words, checks them against the EN 16931 and the German XRechnung rules (rule id, affected field, fix hint), shows them as a printable HTML page, and creates XRechnung 3.0 or EN 16931 invoices and credit notes (UBL or CII) from your data. It calculates all sums, checks its own result before it writes a file, and asks for missing tax numbers or IBANs instead of inventing them.

Measured against the official KoSIT validator: 86 of 86 invoices of the official test suite accepted by both, 1,000 of 1,000 random invoices made with the plugin accepted by KoSIT, no invoice rejected by the plugin alone. What it does not catch stands in the README. Not the official validator, not tax advice, no sending over Peppol, no ZUGFeRD PDF output. No network, no model calls, standard library only. Details: [plugins/e-invoice/CHANGELOG.md](plugins/e-invoice/CHANGELOG.md).

## n8n-ops-v1.0.0

First release of the skill `n8n-ops` for a self-hosted n8n that runs in Docker. `n8n_upgrade.py` upgrades a named container with a backup first (workflow and encrypted credential export, a tarball of the data volume with sha256, the container settings), recreates it on the new image with the same volume, ports and environment, waits for the health check and reads the start log for problems, and can roll back by restoring the tarball. It is a dry run until you pass `--apply` and refuses Docker Compose containers for upgrade and rollback. `n8n_ops.py readiness` scans workflows (API or exported JSON) for nodes and expressions that the n8n 2.0 and 3.0 breaking change pages remove or change, with the replacement, and marks Execute Command and Local File Trigger as disabled by default since 2.0 (not removed in 3.0). `n8n_ops.py workflows` lists workflows and `n8n_ops.py errors` groups failed executions by workflow with the last error and node. Tested against throwaway n8n containers (1.100.1 to 3.5.4 and back).

## hermes-healthcheck-v1.0.0

First release of the skill `hermes-healthcheck`: a watchdog for your Hermes server that runs outside Hermes, from the OS cron or a systemd timer. One bash script checks the gateway process, the cron ticker heartbeat (gateway up but scheduler stuck), failed cron jobs (`hermes cron doctor`), free disk space, Docker containers with a restart policy that are not running (with a note when the server just rebooted) and an optional URL. It sends one alarm when a check goes down, one when it recovers and a reminder after a configurable time, in plain words in English or German, through a command you choose (`HEALTHCHECK_ALERT_CMD`: Telegram, mail, ntfy, a file). It only reads and never restarts anything. Tested on Hermes v1.0.0.

## year-wrapped-v1.1.0

`year-wrapped`: sessions from `hermes chat --oneshot` (scripts and pipelines) no longer count as your chats, which on scripted installs changed the word of the year, the persona and the main model; footer fits inside every card again. Details: [plugins/year-wrapped/CHANGELOG.md](plugins/year-wrapped/CHANGELOG.md).

## agent-diary-v1.0.3

`agent-diary`: card numbers always match the entry text (the numbers the agent read are kept and used at save time). Details: [docs/skills/agent-diary-changelog.md](docs/skills/agent-diary-changelog.md).

## agent-diary-v1.0.2

`agent-diary`: helper cleaned up for the Hermes Agent lint and code health rules, tested on Python 3.9 too, no change in behaviour. Details: [docs/skills/agent-diary-changelog.md](docs/skills/agent-diary-changelog.md).

## agent-diary-v1.0.1

`agent-diary`: no names anywhere in the diary (companies, clients, people, products, brands, websites, projects), checked in the entry as well as in the share line; whole-day counts are no longer tied to a time window. Details: [docs/skills/agent-diary-changelog.md](docs/skills/agent-diary-changelog.md).

## agent-diary-v1.0.0

First release of the skill `agent-diary`: your agent keeps a diary. Every evening it writes a short, deadpan entry about its day with you, built only on facts from your local session history (read only), and ends it with one shareable line rendered as a card image (1080 x 1350). Names, clients and projects stay off the card: the helper checks every share line. Stdlib only, no network calls. Details: [docs/skills/agent-diary-changelog.md](docs/skills/agent-diary-changelog.md).

## privacy-xray-v1.0.0

First release of the plugin `privacy-xray`: where does your data actually go? Records every outgoing model request, main loop and side tasks such as titles and compression, as metadata only; traces a fictitious canary person through requests and local stores; audits the config with exact fix commands; searches local stores for a person; draws an HTML leak map, also live as a dashboard tab. Local only, no network calls, never stores message content, never deletes anything. Tested on Hermes v0.22.7 and v0.23.0. Details: [plugins/privacy-xray/CHANGELOG.md](plugins/privacy-xray/CHANGELOG.md).

## year-wrapped-v1.0.0

First release of the plugin `year-wrapped`: your year with your agent as shareable story cards. `hermes year-wrapped` reads state.db locally and read only and writes 13 cards (1080 x 1920) as HTML plus PNG when a headless Chrome is installed: persona (16 types from four axes), top tools, most used skill, manners and swear jar, night shift, longest chat, tokens, night crew, main model, projects and word of the year. Session titles hidden by default, no model calls, no network. Details: [plugins/year-wrapped/CHANGELOG.md](plugins/year-wrapped/CHANGELOG.md).

## manners-meter-v1.0.0

First release of the plugin `manners-meter`: how polite are you to your agent? Counts please, thank you, bitte, danke and friends in the messages you typed, estimates the tokens your politeness cost, keeps a swear jar and writes a share card (HTML, 1080 x 1920). `/manners` and `hermes manners`. Read only, no model calls, no network. Details: [plugins/manners-meter/CHANGELOG.md](plugins/manners-meter/CHANGELOG.md).

## writing-guard-v1.0.1

`writing-guard`: performance fix after the Nous catalog review. Long runs of newlines, spaces or dashes no longer take quadratic time (a 200k character input went from about 119 s to about 0.3 s); results are unchanged. New timing tests. Details: [plugins/writing-guard/CHANGELOG.md](plugins/writing-guard/CHANGELOG.md).

## writing-guard-v1.0.0

First release of the plugin `writing-guard`: style check for every Hermes answer in German and English (dashes, AI phrases, du/Sie). Reports by default, optional dash fixing, no model calls, no network. Details: [plugins/writing-guard/CHANGELOG.md](plugins/writing-guard/CHANGELOG.md).

## zoho-one-v1.0.2

`zoho-one`: README and changelog moved to `docs/skills/`; the installed skill now holds only SKILL.md, the helper and the references. Details: [docs/skills/zoho-one-changelog.md](docs/skills/zoho-one-changelog.md).

## zoho-one-v1.0.1

`zoho-one`: the helper path in SKILL.md now uses `${HERMES_SKILL_DIR}`. Details: [docs/skills/zoho-one-changelog.md](docs/skills/zoho-one-changelog.md).

## zoho-one-v1.0.0

First release of the skill `zoho-one`: Zoho CRM, Mail and WorkDrive over REST in every Zoho region. Details: [docs/skills/zoho-one-changelog.md](docs/skills/zoho-one-changelog.md).
