# Settings

Every setting is an environment variable or a `KEY=VALUE` line in the config file (default `~/.config/hermes-healthcheck.env`, or `--config FILE`, or `HEALTHCHECK_CONFIG`). The environment wins over the file. The file is parsed, never executed: no `export`, no command substitution, no quotes needed (matching surrounding quotes are removed).

## Core

| Variable | Default | Meaning |
|---|---|---|
| `HEALTHCHECK_ALERT_CMD` | empty | Command that receives the message on stdin. Empty means: nobody is told (the message goes to stderr). See `alert-channels.md`. |
| `HEALTHCHECK_LANG` | `en` | `en` or `de`. Alarm texts and console lines. Output of `hermes cron doctor` stays English. |
| `HEALTHCHECK_STATE_DIR` | `~/.local/state/hermes-healthcheck` | Holds `state.tsv`, `healthcheck.log` and a lock file. |
| `HEALTHCHECK_REMIND_HOURS` | `24` | Reminder while a check stays down. `0` turns reminders off. |
| `HEALTHCHECK_CONFIRM_RUNS` | `1` | A check must be down this many runs in a row before the first alarm. Use 2 or 3 if a short blip (a service restart) would be a false alarm. |
| `HEALTHCHECK_BOOT_GRACE_MINUTES` | `3` | Right after boot nothing is checked, so services get time to start. |
| `HEALTHCHECK_REBOOT_MINUTES` | `30` | Below this uptime, alarms carry a note that the server was just rebooted. |
| `HEALTHCHECK_QUIET` / `-q` | `0` | No console output (use this under cron). |
| `HEALTHCHECK_LOG` | `<state dir>/healthcheck.log` | One line per alarm or recovery, trimmed to about 400 lines. |
| `HEALTHCHECK_ALERT_TIMEOUT` | `60` | Seconds the alert command may run. |
| `HERMES_HOME` | `~/.hermes` | The Hermes home to watch. Use the Hermes variable you already know. |

## Checks

Each check has a switch (`0` or `off` turns it off, anything else leaves it on).

| Check | Switch | Settings | What counts as down |
|---|---|---|---|
| `gateway` | `HEALTHCHECK_CHECK_GATEWAY` | `HEALTHCHECK_GATEWAY_PID_FILE` (default `$HERMES_HOME/gateway.pid`) | No pid file, the process does not exist, or its start time does not match the pid file (pid reuse). |
| `scheduler` | `HEALTHCHECK_CHECK_SCHEDULER` | `HEALTHCHECK_HEARTBEAT_MAX_AGE` (default 300 s) | `$HERMES_HOME/cron/ticker_heartbeat` is missing or older than the limit. Skipped while the gateway check is down. |
| `cron_jobs` | `HEALTHCHECK_CHECK_CRON_JOBS` | `HEALTHCHECK_HERMES_BIN`, `HEALTHCHECK_DOCTOR_TIMEOUT` (default 90 s) | `hermes cron doctor` exits non-zero. Skipped (not down) when the `hermes` command is not found, and while the gateway check is down. |
| `disk` | `HEALTHCHECK_CHECK_DISK` | `HEALTHCHECK_DISK_PATHS` (default `/`, space separated), `HEALTHCHECK_DISK_MIN_FREE_PERCENT` (default 10) | Free space below the limit, or a path that cannot be read (not mounted). |
| `docker` | `HEALTHCHECK_CHECK_DOCKER` | `HEALTHCHECK_DOCKER_IGNORE` (container names, space separated) | A container with a restart policy other than `no` is not `running`, or the Docker daemon does not answer. Skipped when `docker` is not installed. |
| `url` | `HEALTHCHECK_CHECK_URL` | `HEALTHCHECK_URL` (one or more, space separated; empty means off), `HEALTHCHECK_URL_OK_CODES` (default `200 204 301 302 401 403`) | HTTP code not in the list, or no answer within 10 s. Needs `curl`. |

A skipped check never raises an alarm and never counts as down.

## Alarm lifecycle

State per check lives in `state.tsv` (tab separated: name, status, down since, last alarm, consecutive failures, alerted). Rules:

- First run that finds a check down (after `HEALTHCHECK_CONFIRM_RUNS` runs): one **PROBLEM** message.
- Still down: nothing, until `HEALTHCHECK_REMIND_HOURS` have passed since the last message, then one **REMINDER**.
- Fine again after a PROBLEM was sent: one **RECOVERED** message. A problem that was never reported also recovers silently.
- Alert command fails: the alarm counts as not sent and is retried on the next run.
- Delete `state.tsv` to start from a clean slate.

Exit code: `0` all fine (skipped checks do not count), `1` at least one check is down (also while it was already reported), `2` bad setup (unknown option, config file missing, state dir not writable).

## Files the script touches

Reads: `gateway.pid`, `cron/ticker_heartbeat`, `/proc`, `df`, and runs `hermes cron doctor`, `docker ps` and `docker inspect` (read only) and `curl` for the optional URL. Writes only inside `HEALTHCHECK_STATE_DIR`. It never starts, stops or restarts anything.
