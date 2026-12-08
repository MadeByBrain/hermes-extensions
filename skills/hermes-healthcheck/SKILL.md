---
name: hermes-healthcheck
description: Use when watching a Hermes server from outside, with alerts.
version: 1.0.0
author: MadeByBrain
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [Monitoring, Healthcheck, Watchdog, Cron, Gateway, Alerts, DevOps]
    related_skills: []
    homepage: https://github.com/MadeByBrain/hermes-extensions
---

# Hermes Healthcheck

A watchdog that lives inside Hermes dies together with Hermes. This skill gives you one bash script that runs from the **operating system** (plain cron or a systemd timer), outside Hermes, and tells the user in plain words when something is wrong.

It checks:

| Check | Question it answers |
|---|---|
| `gateway` | Is the gateway process of this Hermes home alive? |
| `scheduler` | Is the cron ticker still writing its heartbeat? (catches "gateway up, scheduler stuck") |
| `cron_jobs` | Does `hermes cron doctor` report a problem (failed run, result not delivered, overdue, script missing)? |
| `disk` | Is enough disk space free on the chosen mount points? |
| `docker` | Is every Docker container that has a restart policy running? After a reboot this shows what did not come back. |
| `url` | Optional: does an HTTP address (API server, dashboard) answer? |

Each check can be switched off. An alarm is sent **once** when a check goes down, **once** when it recovers, and as a **reminder** after a configurable number of hours. The alarm channel is a variable: any command that reads the message on stdin (Telegram, mail, ntfy, a file, whatever the user has). Every alarm says what was measured, what was checked, what it means for the user and what to look at first, in English or German.

Not covered: if the whole machine is dead, nothing on it can send an alarm. For that the user needs a check from another machine (an external uptime service or a second server). Say this once when you finish the setup.

## When to Use

- The user wants monitoring or an alarm for their Hermes server: "tell me when it breaks", "was the gateway down last night".
- After an incident where nobody noticed that Hermes was down, or that cron jobs silently stopped.
- Before a server goes to a customer or runs unattended.
- The user got an alarm from this script and asks what it means (see "Procedure: investigate an alarm").

## Quick Reference

```bash
S=${HERMES_SKILL_DIR}/scripts/hermes-healthcheck.sh
bash $S --help          # usage
bash $S --test-alert    # send a test message through the alert channel
bash $S                 # run all checks now, exit 0 = fine, 1 = something is down
bash $S -q              # same, no console output (for cron)
```

Settings and alarm lifecycle: `references/settings.md`. Alert channel recipes (Telegram, mail, ntfy, file): `references/alert-channels.md`.

## Procedure: set it up

Do the steps in order. Ask before you create anything outside the user's home.

1. **Ask** (one message): which language for alarms (`en` or `de`), where alarms should arrive (Telegram, mail, ntfy, other), whether a web address should be watched too, and which disks or mount points matter. Never ask the user to paste a token or password into the chat: put a placeholder in the config file and let the user fill it in with an editor.
2. **Look at the machine** (read only):
   ```bash
   echo "${HERMES_HOME:-$HOME/.hermes}"; ls ~/.hermes/gateway.pid ~/.hermes/cron/ticker_heartbeat
   command -v hermes docker curl python3 flock
   df -h
   ```
   If the files are missing, check whether the gateway runs at all (`hermes gateway status`) and which Linux user owns it. The check must run as the **same Linux user** as Hermes (or one that can read its home). Note the full path of `hermes` (`command -v hermes`).
3. **Install the script** where cron can reach it:
   ```bash
   install -m 755 ${HERMES_SKILL_DIR}/scripts/hermes-healthcheck.sh ~/.local/bin/hermes-healthcheck.sh
   ```
   A system wide copy in `/usr/local/bin` works too (needs root).
4. **Write the config** `~/.config/hermes-healthcheck.env` with mode 600 (it will hold secrets):
   ```
   HEALTHCHECK_LANG=en
   HEALTHCHECK_HERMES_BIN=/full/path/to/hermes
   HEALTHCHECK_DISK_PATHS=/
   HEALTHCHECK_DISK_MIN_FREE_PERCENT=10
   HEALTHCHECK_REMIND_HOURS=24
   HEALTHCHECK_ALERT_CMD=<command from references/alert-channels.md>
   ```
   Add `HEALTHCHECK_URL=http://127.0.0.1:PORT/` only if the user wants a web address watched. Add switches (`HEALTHCHECK_CHECK_DOCKER=0` and so on) for anything that does not apply. The file is read as `KEY=VALUE` lines, not executed.
5. **Test the channel first**: `hermes-healthcheck.sh --test-alert`. Ask the user to confirm that the message arrived. Do not continue until it did.
6. **Test a normal run**: `hermes-healthcheck.sh; echo exit=$?`. Expect `[ OK ]` lines and `exit=0`. A `[DOWN]` line here is a real finding: explain it before you schedule anything.
7. **Schedule it** from the OS, every 5 minutes. Choose one.

   Cron (as the Hermes user):
   ```bash
   (crontab -l 2>/dev/null | grep -v hermes-healthcheck; echo '*/5 * * * * $HOME/.local/bin/hermes-healthcheck.sh -q') | crontab -
   crontab -l | grep healthcheck
   ```
   Cron starts with a tiny `PATH`. That is why the config names the full path of `hermes` (`HEALTHCHECK_HERMES_BIN`).

   systemd timer (system units, replace `USER` and the path):
   ```ini
   # /etc/systemd/system/hermes-healthcheck.service
   [Unit]
   Description=Hermes healthcheck
   [Service]
   Type=oneshot
   User=USER
   ExecStart=/home/USER/.local/bin/hermes-healthcheck.sh -q

   # /etc/systemd/system/hermes-healthcheck.timer
   [Unit]
   Description=Run the Hermes healthcheck every 5 minutes
   [Timer]
   OnBootSec=3min
   OnUnitActiveSec=5min
   [Install]
   WantedBy=timers.target
   ```
   Then `systemctl daemon-reload && systemctl enable --now hermes-healthcheck.timer`. The service shows as failed while a check is down (exit code 1), which is intended. A user timer (`systemctl --user`) only runs without a login session if `loginctl enable-linger USER` is set.
8. **Simulate an outage and confirm both messages** (never stop the real gateway for this, see Pitfalls):
   ```bash
   # a) low disk space: ask for 99 percent free
   HEALTHCHECK_DISK_MIN_FREE_PERCENT=99 hermes-healthcheck.sh; echo exit=$?
   # b) gateway down, in an empty fake home with its own state (nothing real is touched)
   T=$(mktemp -d); HERMES_HOME=$T HEALTHCHECK_STATE_DIR=$T/state hermes-healthcheck.sh; echo exit=$?; rm -rf "$T"
   ```
   Each of these sends a PROBLEM message on the first run and nothing on a second run. For (a), run the script again without the override: the disk is fine again and a RECOVERED message follows. For (b) the fake state is deleted, so there is no recovery message. Ask the user to confirm what arrived.
9. **Hand over**: tell the user what is watched, where alarms go, how often it runs, and the limit named above (a dead machine cannot report itself).

## Procedure: investigate an alarm

The alarm already names the check, the measured value and the first thing to look at. Work read only until you know the cause, then propose a fix and ask before you change anything.

1. Run `hermes-healthcheck.sh` by hand and read the `[DOWN]` lines. State and history are in `~/.local/state/hermes-healthcheck/` (`state.tsv`, `healthcheck.log`).
2. Several checks down together after a reboot usually mean one root cause (Docker or the gateway service did not start). Look at the "rebooted N minutes ago" note and `uptime`.
3. Per check:

| Check | First look | Typical causes |
|---|---|---|
| `gateway` | `hermes gateway status`, `hermes logs gateway -n 50`, the service log if it runs as a service | crashed after an update, bad config, out of memory, service not enabled for boot |
| `scheduler` | `hermes cron status`, `ls -l ~/.hermes/cron/`, `hermes logs gateway -n 100` | ticker thread stuck or failing every tick, gateway still running code from before an update |
| `cron_jobs` | `hermes cron doctor`, `hermes cron list`, `hermes logs --component cron` | last run failed, result not delivered (chat or token problem), script file missing, job overdue because the gateway was down |
| `disk` | `df -h`, `du -xh --max-depth=1 / \| sort -h \| tail`, `docker system df` | logs, old Docker images, backups, a runaway cache folder |
| `docker` | `docker ps -a`, `docker logs --tail 50 NAME`, `systemctl status docker` | Docker not enabled at boot, container crash loop, a container stopped by hand (add it to `HEALTHCHECK_DOCKER_IGNORE`) |
| `url` | `curl -i URL`, then check that the service runs and listens on that port | service down, wrong port, a login redirect (add `401` or `403` to `HEALTHCHECK_URL_OK_CODES`) |

4. Report in this order: verdict (real outage or false alarm), what you measured with the exact lines, the cause, a numbered fix list with a question. Say plainly what is still unknown.
5. After the fix, run the script once more and confirm that the RECOVERED message arrived.

## Pitfalls

- **Never run this check as a Hermes cron job.** If the gateway or the scheduler is the problem, the check dies with it. Use OS cron or a systemd timer, and an alert channel that does not go through the Hermes gateway.
- **Do not stop or restart the real gateway to test, and do not restart it from an agent session running inside that gateway.** The Hermes terminal guard refuses lifecycle commands from inside the supervised gateway, and the session would kill itself. Simulate with the fake home (step 8) and hand real restarts to the user in a normal shell. The script itself never restarts anything.
- **Wrong Linux user.** If the check runs as another user than Hermes, `gateway.pid` is unreadable or missing and the gateway check reports a false outage. Same for Docker: the user needs access to `docker ps`.
- **Named profiles.** A profile home served by the one host gateway has no `gateway.pid` of its own (but does have a `cron/ticker_heartbeat`). Watch the default home for the gateway. For a profile, set `HERMES_HOME` to the profile and `HEALTHCHECK_GATEWAY_PID_FILE` to the default home's `gateway.pid`.
- **`hermes cron doctor` findings stay until the job runs well again.** A failed job keeps alarming (as a reminder every `HEALTHCHECK_REMIND_HOURS`) until its next good run or until the user fixes or pauses the job. That is the intent; do not silence it by switching the check off.
- **Containers stopped on purpose** with a restart policy such as `unless-stopped` count as down. List them in `HEALTHCHECK_DOCKER_IGNORE` (names, space separated) or remove the policy.
- **Short blips** (a deliberate restart of the gateway) can trigger a PROBLEM and a RECOVERED message within minutes. Set `HEALTHCHECK_CONFIRM_RUNS=2` to require two runs in a row.
- **Alarm channel down.** If the alert command fails, the script keeps the alarm open and retries on every run, and writes the failure to stderr and to `healthcheck.log`. Run `--test-alert` after any change to passwords, tokens or firewall rules. Some hosting providers block outgoing SMTP; use an HTTPS based channel there.
- **The config file is not a shell script.** No `export` needed, no command substitution, values are read literally. Variables inside `HEALTHCHECK_ALERT_CMD` are expanded when the command runs. Keep the file at mode 600.
- **Boot grace.** For the first `HEALTHCHECK_BOOT_GRACE_MINUTES` after boot (default 3) nothing is checked, so a slow start does not raise a false alarm. After that, whatever did not come back is reported with the reboot note.
- **Secrets.** Never print the config file back to the user or into a chat. Say which variables are set, not their values.

## Verification

- `--test-alert` printed `test alert sent` and the user confirmed the message.
- A normal run shows only `[ OK ]` or `[SKIP]` and exits 0.
- `crontab -l` (or `systemctl list-timers`) shows the schedule.
- The simulated outage produced exactly one PROBLEM message, no second message on the next run, and a RECOVERED message once the cause was gone.
