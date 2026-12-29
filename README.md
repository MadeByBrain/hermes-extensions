# Hermes Extensions by MadeByBrain

[![Hermes compatibility](https://github.com/MadeByBrain/hermes-extensions/actions/workflows/compat.yml/badge.svg)](https://github.com/MadeByBrain/hermes-extensions/actions/workflows/compat.yml)

Free skills and plugins for [Hermes Agent](https://github.com/NousResearch/hermes-agent). MIT licensed.

<table>
  <tr>
    <td width="50%" valign="top"><a href="plugins/e-invoice/README.md"><img src="plugins/e-invoice/docs/banner.png" alt="e-invoice: read, check and create XRechnung and ZUGFeRD invoices"></a><br><a href="plugins/e-invoice/README.md"><b>e-invoice</b></a>: read, check and create XRechnung and ZUGFeRD invoices</td>
    <td width="50%" valign="top"><a href="plugins/writing-guard/README.md"><img src="plugins/writing-guard/docs/banner.png" alt="writing-guard: style check for every Hermes answer"></a><br><a href="plugins/writing-guard/README.md"><b>writing-guard</b></a>: style check for every Hermes answer</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="plugins/privacy-xray/README.md"><img src="plugins/privacy-xray/docs/banner.png" alt="privacy-xray: where does your data actually go?"></a><br><a href="plugins/privacy-xray/README.md"><b>privacy-xray</b></a>: where does your data actually go?</td>
    <td width="50%" valign="top"><a href="plugins/year-wrapped/README.md"><img src="plugins/year-wrapped/docs/banner.png" alt="year-wrapped: your year with your agent as story cards"></a><br><a href="plugins/year-wrapped/README.md"><b>year-wrapped</b></a>: your year with your agent as story cards</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="plugins/manners-meter/README.md"><img src="plugins/manners-meter/docs/banner.png" alt="manners-meter: how polite are you to your agent?"></a><br><a href="plugins/manners-meter/README.md"><b>manners-meter</b></a>: how polite are you to your agent?</td>
    <td width="50%" valign="top"><a href="docs/skills/zoho-one.md"><img src="docs/skills/zoho-one-banner.png" alt="zoho-one: Zoho CRM, Mail and WorkDrive"></a><br><a href="docs/skills/zoho-one.md"><b>zoho-one</b></a>: Zoho CRM, Mail and WorkDrive</td>
  </tr>
</table>

The `skills/` folder is a Hermes skill tap. Add it once and every skill in it becomes searchable and installable:

```bash
hermes skills tap add MadeByBrain/hermes-extensions
hermes skills install MadeByBrain/hermes-extensions/skills/zoho-one
```

Or install a single skill without adding the tap:

```bash
hermes skills install MadeByBrain/hermes-extensions/skills/zoho-one
```

Skills from a tap run through the Hermes security scan on install and are marked as community skills.

## Skills

| Skill | What it does | Version |
|---|---|---|
| [agent-diary](docs/skills/agent-diary.md) | Your agent keeps a diary: every evening a short, deadpan entry about its day with you, from your local session history, plus a share card with the best line. Names stay out of the diary and off the card. Stdlib only. | 1.0.3 |
| [hermes-healthcheck](skills/hermes-healthcheck/SKILL.md) | A watchdog for your Hermes server that runs outside Hermes (OS cron or systemd timer): gateway, cron scheduler, failed cron jobs, disk space, Docker containers that did not come back after a reboot, optional URL. One alarm when something breaks, one when it recovers, in plain words (English or German), through any channel you choose (Telegram, mail, ntfy, a file). One bash script. | 1.0.0 |
| [n8n-ops](skills/n8n-ops/SKILL.md) | Upgrade a self-hosted n8n in Docker with a backup and a way back (workflow and credential export, volume tarball with sha256, rollback), check workflows for nodes that n8n 2.0 and 3.0 disable or remove (Execute Command, Function, Cron and more) with replacement patterns, list workflows and group failed runs through the n8n API. Standard library only, dry run by default. | 1.0.0 |
| [zoho-one](docs/skills/zoho-one.md) | Zoho CRM, Mail and WorkDrive over REST in every Zoho region: upsert records, reply in the mail thread, upload files with a SHA-256 check. Stdlib only, no third-party gateway. | 1.0.2 |

## Plugins

Install a plugin from its subfolder:

```bash
hermes plugins install MadeByBrain/hermes-extensions/plugins/writing-guard --enable
```

| Plugin | What it does | Version |
|---|---|---|
| [e-invoice](plugins/e-invoice/README.md) | Read, check, view and create EU e-invoices: XRechnung (UBL and CII) and ZUGFeRD / Factur-X PDFs in plain words, checked against the EN 16931 and XRechnung rules, shown as a printable page. Calculates all sums and asks for missing data. Rule based, no network, no model calls. Not the official validator. | 1.0.0 |
| [writing-guard](plugins/writing-guard/README.md) | Style check for every Hermes answer in German and English: finds em and en dashes (optionally replaces them), reports stock AI phrases and mixed or switched du/Sie. Rule based, no model calls. | 1.0.1 |
| [privacy-xray](plugins/privacy-xray/README.md) | Where does your data actually go? Records every outgoing model request (main loop and side tasks such as titles and compression) as metadata, traces a fictitious canary person, audits the config with exact fix commands and draws an HTML leak map. Local only, never stores message content. | 1.0.0 |
| [year-wrapped](plugins/year-wrapped/README.md) | Your year with your agent as shareable story cards: persona from 16 types, top tools and skills, night shift, manners, main model, projects and word of the year. HTML plus PNG, read only, no model calls. | 1.1.0 |
| [manners-meter](plugins/manners-meter/README.md) | How polite are you to your agent? Counts please and thank you in your own history, estimates what it cost in tokens, keeps a swear jar and writes a share card. Read only, no model calls. | 1.0.0 |

Published plugins with their own repos:

- [hermes-chat-length](https://github.com/MadeByBrain/hermes-chat-length): suggests a fresh chat with a start prompt before the context window fills up. In the official plugin catalog.
- [hermes-de-law](https://github.com/MadeByBrain/hermes-de-law): German federal law, EU law and federal court decisions from the official sources. In the official plugin catalog.

## Versions

Every entry is versioned on its own. Tags follow `<name>-vX.Y.Z` (for example `zoho-one-v1.0.0`). Each skill has its own README and changelog in `docs/skills/`, each plugin in its folder under `plugins/`.

## Beyond these extensions

The skills and plugins here are free and stay free. Setups that connect Hermes to a company's own data, mailboxes and tools are not public extensions, because they depend on that company. [MadeByBrain](https://madebybrain.com), the maintainer of this repo, plans and builds such Hermes setups for businesses.

## Contributing

Issues and pull requests are welcome. Please do not include real customer data, tokens or account ids in examples.

## Maintenance

Checked every week against the latest Hermes Agent release (offline tests and `hermes plugins validate`), and on every change. Found a problem? Open an issue.

## License

MIT, see [LICENSE](LICENSE).
