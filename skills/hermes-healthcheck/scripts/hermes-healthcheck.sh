#!/usr/bin/env bash
# hermes-healthcheck 1.0.0 (MadeByBrain, MIT)
#
# An outside watchdog for Hermes Agent. Run it from the OS cron or a systemd
# timer, NOT from a Hermes cron job: a watchdog that lives inside Hermes dies
# together with Hermes.
#
# Checks (each can be switched off):
#   gateway    the gateway process of this Hermes home is alive
#   scheduler  the cron ticker heartbeat is fresh (catches "gateway up, scheduler stuck")
#   cron_jobs  `hermes cron doctor` reports no problem (only when `hermes` is found)
#   disk       free space on the configured mount points
#   docker     containers with a restart policy that are not running
#   url        optional HTTP URL(s), e.g. an API server or dashboard
#
# An alarm goes out once when a check goes DOWN, once when it RECOVERS, and as
# a reminder every HEALTHCHECK_REMIND_HOURS while it stays down.
# The channel is a variable: HEALTHCHECK_ALERT_CMD receives the message on stdin.
#
# Usage: hermes-healthcheck.sh [-q] [--config FILE] [--test-alert] [--help]
# Exit code: 0 all checks fine, 1 at least one check is down, 2 bad setup.
#
# Settings come from the environment, or from a KEY=VALUE file (default
# ~/.config/hermes-healthcheck.env). The file is parsed, never executed.
# The environment wins over the file. See references/ in the skill for all names.

set -u

if [ -z "${BASH_VERSINFO:-}" ] || [ "${BASH_VERSINFO[0]}" -lt 4 ]; then
    echo "hermes-healthcheck needs bash 4 or newer" >&2
    exit 2
fi

SCRIPT_PATH="$0"
QUIET_FLAG=0
TEST_ALERT=0
CONFIG_ARG=""

while [ $# -gt 0 ]; do
    case "$1" in
        -q|--quiet) QUIET_FLAG=1 ;;
        --test-alert) TEST_ALERT=1 ;;
        --config) shift; CONFIG_ARG="${1:-}" ;;
        -h|--help)
            sed -n '2,27p' "$SCRIPT_PATH" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *) echo "unknown option: $1 (try --help)" >&2; exit 2 ;;
    esac
    shift
done

# ---------------------------------------------------------------- settings --

CONFIG_FILE="${CONFIG_ARG:-${HEALTHCHECK_CONFIG:-$HOME/.config/hermes-healthcheck.env}}"

# KEY=VALUE lines only; surrounding quotes are removed; nothing is executed.
# A name that is already set in the environment is left alone.
load_config() {
    local line key val
    [ -f "$1" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line#"${line%%[![:space:]]*}"}"
        case "$line" in ''|'#'*) continue ;; esac
        line="${line#export }"
        case "$line" in *=*) ;; *) continue ;; esac
        key="${line%%=*}"
        val="${line#*=}"
        key="${key%"${key##*[![:space:]]}"}"
        case "$key" in ''|[0-9]*|*[!A-Za-z0-9_]*) continue ;; esac
        val="${val#"${val%%[![:space:]]*}"}"
        val="${val%"${val##*[![:space:]]}"}"
        case "$val" in
            \"*\") val="${val#\"}"; val="${val%\"}" ;;
            \'*\') val="${val#\'}"; val="${val%\'}" ;;
        esac
        if [ -z "${!key+x}" ]; then
            printf -v "$key" '%s' "$val"
            export "${key?}"
        fi
    done < "$1"
}

if [ -n "$CONFIG_ARG" ] && [ ! -f "$CONFIG_ARG" ]; then
    echo "config file not found: $CONFIG_ARG" >&2
    exit 2
fi
load_config "$CONFIG_FILE"

HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
export HERMES_HOME
HC_LANG="${HEALTHCHECK_LANG:-en}"
case "$HC_LANG" in de|en) ;; *) HC_LANG=en ;; esac
STATE_DIR="${HEALTHCHECK_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/hermes-healthcheck}"
ALERT_CMD="${HEALTHCHECK_ALERT_CMD:-}"
ALERT_TIMEOUT="${HEALTHCHECK_ALERT_TIMEOUT:-60}"
REMIND_HOURS="${HEALTHCHECK_REMIND_HOURS:-24}"
CONFIRM_RUNS="${HEALTHCHECK_CONFIRM_RUNS:-1}"
BOOT_GRACE_MIN="${HEALTHCHECK_BOOT_GRACE_MINUTES:-3}"
REBOOT_MIN="${HEALTHCHECK_REBOOT_MINUTES:-30}"
HB_MAX_AGE="${HEALTHCHECK_HEARTBEAT_MAX_AGE:-300}"
DISK_PATHS="${HEALTHCHECK_DISK_PATHS:-/}"
DISK_MIN_FREE="${HEALTHCHECK_DISK_MIN_FREE_PERCENT:-10}"
DOCKER_IGNORE="${HEALTHCHECK_DOCKER_IGNORE:-}"
URLS="${HEALTHCHECK_URL:-}"
URL_OK_CODES="${HEALTHCHECK_URL_OK_CODES:-200 204 301 302 401 403}"
DOCTOR_TIMEOUT="${HEALTHCHECK_DOCTOR_TIMEOUT:-90}"
HERMES_BIN="${HEALTHCHECK_HERMES_BIN:-}"
QUIET="${HEALTHCHECK_QUIET:-0}"
[ "$QUIET_FLAG" = 1 ] && QUIET=1

on() { case "${1:-}" in 0|no|off|false|NO|OFF|FALSE) return 1 ;; *) return 0 ;; esac; }

num_or() { case "$1" in ''|*[!0-9]*) echo "$2" ;; *) echo "$1" ;; esac; }
ALERT_TIMEOUT=$(num_or "$ALERT_TIMEOUT" 60)
REMIND_HOURS=$(num_or "$REMIND_HOURS" 24)
CONFIRM_RUNS=$(num_or "$CONFIRM_RUNS" 1)
[ "$CONFIRM_RUNS" -lt 1 ] && CONFIRM_RUNS=1
BOOT_GRACE_MIN=$(num_or "$BOOT_GRACE_MIN" 3)
REBOOT_MIN=$(num_or "$REBOOT_MIN" 30)
HB_MAX_AGE=$(num_or "$HB_MAX_AGE" 300)
DISK_MIN_FREE=$(num_or "$DISK_MIN_FREE" 10)
DOCTOR_TIMEOUT=$(num_or "$DOCTOR_TIMEOUT" 90)

# L "english" "german": picks the text for HEALTHCHECK_LANG
L() { if [ "$HC_LANG" = de ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

HOST="$(hostname 2>/dev/null || echo unknown-host)"
NOW=$(date +%s)

if ! mkdir -p "$STATE_DIR" 2>/dev/null; then
    echo "cannot create state dir: $STATE_DIR" >&2
    exit 2
fi
STATE_FILE="$STATE_DIR/state.tsv"
LOG_FILE="${HEALTHCHECK_LOG:-$STATE_DIR/healthcheck.log}"

# One run at a time (cron can overlap with a slow `hermes cron doctor`).
if command -v flock >/dev/null 2>&1; then
    exec 9>"$STATE_DIR/lock"
    flock -n 9 || exit 0
fi

out() { [ "$QUIET" = 1 ] || printf '%s\n' "$*"; }
log() {
    [ -n "$LOG_FILE" ] || return 0
    printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$LOG_FILE" 2>/dev/null || return 0
    if [ "$(wc -l < "$LOG_FILE" 2>/dev/null || echo 0)" -gt 600 ]; then
        tail -n 400 "$LOG_FILE" > "$LOG_FILE.tmp" 2>/dev/null && mv "$LOG_FILE.tmp" "$LOG_FILE"
    fi
}

# --------------------------------------------------------------- alert out --

# Sends stdin of $2 (message) through HEALTHCHECK_ALERT_CMD. $1 is the subject
# (exported as HEALTHCHECK_SUBJECT for mail channels).
send_alert() {
    local subject="$1" message="$2" rc
    if [ -z "$ALERT_CMD" ]; then
        echo "HEALTHCHECK_ALERT_CMD is not set, so nobody was told. Message follows:" >&2
        printf '%s\n' "$message" >&2
        return 1
    fi
    printf '%s\n' "$message" | HEALTHCHECK_SUBJECT="$subject" HEALTHCHECK_HOST="$HOST" \
        timeout "$ALERT_TIMEOUT" bash -c "$ALERT_CMD"
    rc=$?
    if [ "$rc" -ne 0 ]; then
        echo "alert command failed (exit $rc); will retry on the next run" >&2
        log "alert command failed (exit $rc)"
        return 1
    fi
    return 0
}

if [ "$TEST_ALERT" = 1 ]; then
    if [ "$HC_LANG" = de ]; then
        subj="[hermes-healthcheck] $HOST: Testalarm"
        body="$subj
Das ist ein Testalarm. Wenn du diese Nachricht liest, funktioniert dein Alarmkanal.
Er wurde ausgelöst von $SCRIPT_PATH auf $HOST."
    else
        subj="[hermes-healthcheck] $HOST: test alert"
        body="$subj
This is a test alert. If you can read this message, your alert channel works.
Sent by $SCRIPT_PATH on $HOST."
    fi
    if send_alert "$subj" "$body"; then echo "test alert sent"; exit 0; fi
    exit 1
fi

# ------------------------------------------------------------- state files --

declare -A S_STATUS=() S_SINCE=() S_LAST=() S_FAILS=() S_ALERTED=()
if [ -f "$STATE_FILE" ]; then
    while IFS=$'\t' read -r n st since last fails alerted; do
        [ -n "$n" ] || continue
        S_STATUS[$n]="$st"; S_SINCE[$n]="$since"; S_LAST[$n]="$last"
        S_FAILS[$n]="$fails"; S_ALERTED[$n]="$alerted"
    done < "$STATE_FILE"
fi

save_state() {
    local n tmp="$STATE_FILE.tmp.$$"
    : > "$tmp" || return 0
    for n in "${!S_STATUS[@]}"; do
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$n" "${S_STATUS[$n]}" "${S_SINCE[$n]:-0}" \
            "${S_LAST[$n]:-0}" "${S_FAILS[$n]:-0}" "${S_ALERTED[$n]:-0}" >> "$tmp"
    done
    mv "$tmp" "$STATE_FILE"
}

# ------------------------------------------------------------ system facts --

UPTIME_S=""
if [ -r /proc/uptime ]; then
    UPTIME_S=$(awk '{print int($1)}' /proc/uptime 2>/dev/null)
fi
RECENT_REBOOT=0
UPTIME_MIN=""
if [ -n "$UPTIME_S" ]; then
    UPTIME_MIN=$((UPTIME_S / 60))
    [ "$UPTIME_MIN" -lt "$REBOOT_MIN" ] && RECENT_REBOOT=1
    if [ "$UPTIME_MIN" -lt "$BOOT_GRACE_MIN" ]; then
        out "Server booted $UPTIME_MIN min ago, still inside the boot grace period ($BOOT_GRACE_MIN min). Nothing checked."
        exit 0
    fi
fi

find_hermes() {
    local c
    if [ -n "$HERMES_BIN" ]; then
        [ -x "$HERMES_BIN" ] && { echo "$HERMES_BIN"; return 0; }
        command -v "$HERMES_BIN" 2>/dev/null && return 0
        return 1
    fi
    command -v hermes 2>/dev/null && return 0
    for c in "$HOME/.local/bin/hermes" /usr/local/bin/hermes /usr/bin/hermes; do
        [ -x "$c" ] && { echo "$c"; return 0; }
    done
    return 1
}

# ----------------------------------------------------------------- results --

CHECK_ORDER=()
declare -A R_STATUS=() R_DETAIL=()
result() { # name status(ok|down|skip) detail
    CHECK_ORDER+=("$1")
    R_STATUS[$1]="$2"
    R_DETAIL[$1]="$3"
}

# ----------------------------------------------------------------- checks ---

check_gateway() {
    local pidfile="${HEALTHCHECK_GATEWAY_PID_FILE:-$HERMES_HOME/gateway.pid}" pid start live_start
    if [ ! -f "$pidfile" ]; then
        result gateway down "$(L "no pid file at $pidfile" "keine PID-Datei unter $pidfile")"
        return
    fi
    pid=$(grep -o '"pid": *[0-9]*' "$pidfile" 2>/dev/null | head -n 1 | grep -o '[0-9]*$')
    [ -n "$pid" ] || pid=$(head -n 1 "$pidfile" 2>/dev/null | tr -cd '0-9')
    if [ -z "$pid" ]; then
        result gateway down "$(L "pid file $pidfile has no process id" "die PID-Datei $pidfile enthält keine Prozess-ID")"
        return
    fi
    if [ -d /proc ]; then
        if [ ! -d "/proc/$pid" ]; then
            result gateway down "$(L "process $pid from the pid file does not exist" "der Prozess $pid aus der PID-Datei existiert nicht")"
            return
        fi
        start=$(grep -o '"start_time": *[0-9]*' "$pidfile" 2>/dev/null | head -n 1 | grep -o '[0-9]*$')
        live_start=$(awk '{print $22}' "/proc/$pid/stat" 2>/dev/null)
        if [ -n "$start" ] && [ -n "$live_start" ] && [ "$start" != "$live_start" ]; then
            result gateway down "$(L "process $pid is a different program now (the pid was reused)" "der Prozess $pid ist jetzt ein anderes Programm (die PID wurde neu vergeben)")"
            return
        fi
    elif ! kill -0 "$pid" 2>/dev/null; then
        result gateway down "$(L "process $pid from the pid file does not exist" "der Prozess $pid aus der PID-Datei existiert nicht")"
        return
    fi
    result gateway ok "$(L "running as process $pid" "läuft als Prozess $pid")"
}

check_scheduler() {
    local hb="$HERMES_HOME/cron/ticker_heartbeat" stamp age
    if [ ! -f "$hb" ]; then
        result scheduler down "$(L "no heartbeat file at $hb" "keine Heartbeat-Datei unter $hb")"
        return
    fi
    stamp=$(awk '{print int($1)}' "$hb" 2>/dev/null)
    case "$stamp" in ''|*[!0-9]*) result scheduler down "$(L "heartbeat file is unreadable" "die Heartbeat-Datei ist nicht lesbar")"; return ;; esac
    age=$((NOW - stamp))
    [ "$age" -lt 0 ] && age=0
    if [ "$age" -gt "$HB_MAX_AGE" ]; then
        result scheduler down "$(L "last heartbeat $age s ago (limit $HB_MAX_AGE s)" "letzter Herzschlag vor $age s (Grenze $HB_MAX_AGE s)")"
    else
        result scheduler ok "$(L "last heartbeat $age s ago" "letzter Herzschlag vor $age s")"
    fi
}

check_cron_jobs() {
    local bin text rc
    if ! bin=$(find_hermes); then
        result cron_jobs skip "$(L "the hermes command was not found (set HEALTHCHECK_HERMES_BIN)" "der Befehl hermes wurde nicht gefunden (HEALTHCHECK_HERMES_BIN setzen)")"
        return
    fi
    text=$(timeout "$DOCTOR_TIMEOUT" "$bin" cron doctor 2>&1)
    rc=$?
    text=$(printf '%s\n' "$text" | sed 's/\x1b\[[0-9;]*m//g')
    case "$rc" in
        0) result cron_jobs ok "$(L "hermes cron doctor found no issues" "hermes cron doctor findet keine Probleme")" ;;
        124) result cron_jobs down "$(L "hermes cron doctor did not finish within $DOCTOR_TIMEOUT s" "hermes cron doctor wurde innerhalb von $DOCTOR_TIMEOUT s nicht fertig")" ;;
        *)
            # Exit 1 with the doctor's own report is a job finding. Anything else means the
            # hermes command itself did not run (broken install, missing interpreter).
            if printf '%s\n' "$text" | grep -q 'Cron doctor found'; then
                result cron_jobs down "$(printf '%s\n' "$text" | grep -v '^[[:space:]]*$' | head -n 14)"
            else
                result cron_jobs down "$(L "the hermes command itself failed (exit $rc), so the jobs could not be checked:" "der Befehl hermes selbst ist gescheitert (Exit $rc), die Jobs konnten nicht geprüft werden:") $(printf '%s\n' "$text" | grep -v '^[[:space:]]*$' | head -n 6)"
            fi ;;
    esac
}

check_disk() {
    local p line avail_k used_pct free_pct bad="" ok="" mb
    for p in $DISK_PATHS; do
        line=$(df -P -k "$p" 2>/dev/null | awk 'NR==2')
        if [ -z "$line" ]; then
            bad="$bad${bad:+; }$(L "$p cannot be read (not mounted?)" "$p ist nicht lesbar (nicht eingehängt?)")"
            continue
        fi
        avail_k=$(echo "$line" | awk '{print $4}')
        used_pct=$(echo "$line" | awk '{gsub("%","",$5); print $5}')
        case "$used_pct" in ''|*[!0-9]*) bad="$bad${bad:+; }$(L "$p cannot be read" "$p ist nicht lesbar")"; continue ;; esac
        free_pct=$((100 - used_pct))
        mb=$((avail_k / 1024))
        if [ "$free_pct" -lt "$DISK_MIN_FREE" ]; then
            bad="$bad${bad:+; }$(L "$p has $free_pct% free ($mb MB), limit $DISK_MIN_FREE%" "$p hat nur noch $free_pct% frei ($mb MB), Grenze $DISK_MIN_FREE%")"
        else
            ok="$ok${ok:+; }$(L "$p $free_pct% free" "$p $free_pct% frei")"
        fi
    done
    if [ -n "$bad" ]; then result disk down "$bad"; else result disk ok "$ok"; fi
}

check_docker() {
    local ids info bad="" n pol st
    if ! command -v docker >/dev/null 2>&1; then
        result docker skip "$(L "docker is not installed" "Docker ist nicht installiert")"
        return
    fi
    if ! ids=$(timeout 30 docker ps -aq 2>&1); then
        result docker down "$(L "the docker daemon does not answer" "der Docker-Dienst antwortet nicht"): $(printf '%s' "$ids" | head -n 1)"
        return
    fi
    if [ -z "$ids" ]; then
        result docker ok "$(L "no containers" "keine Container")"
        return
    fi
    # shellcheck disable=SC2086
    info=$(timeout 30 docker inspect --format '{{.Name}}|{{.HostConfig.RestartPolicy.Name}}|{{.State.Status}}' $ids 2>/dev/null)
    while IFS='|' read -r n pol st; do
        [ -n "$n" ] || continue
        n="${n#/}"
        case " $DOCKER_IGNORE " in *" $n "*) continue ;; esac
        case "$pol" in ''|no) continue ;; esac
        [ "$st" = running ] && continue
        bad="$bad${bad:+; }$(L "$n (restart policy $pol, state $st)" "$n (Neustart-Regel $pol, Zustand $st)")"
    done <<< "$info"
    if [ -n "$bad" ]; then
        result docker down "$bad"
    else
        result docker ok "$(L "all containers with a restart policy are running" "alle Container mit Neustart-Regel laufen")"
    fi
}

check_url() {
    local u code shown bad="" ok=""
    if ! command -v curl >/dev/null 2>&1; then
        result url skip "$(L "curl is not installed" "curl ist nicht installiert")"
        return
    fi
    for u in $URLS; do
        code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$u" 2>/dev/null)
        shown="$code"
        { [ -z "$code" ] || [ "$code" = 000 ]; } && shown=$(L "no answer" "keine Antwort")
        case " $URL_OK_CODES " in
            *" $code "*) ok="$ok${ok:+; }$(L "$u answers $code" "$u antwortet mit $code")" ;;
            *) bad="$bad${bad:+; }$(L "$u: $shown (expected: $URL_OK_CODES)" "$u: $shown (erwartet: $URL_OK_CODES)")" ;;
        esac
    done
    if [ -n "$bad" ]; then result url down "$bad"; else result url ok "$ok"; fi
}

# ---------------------------------------------------------------- run them --

GATEWAY_DOWN=0
if on "${HEALTHCHECK_CHECK_GATEWAY:-1}"; then
    check_gateway
    [ "${R_STATUS[gateway]}" = down ] && GATEWAY_DOWN=1
fi
if on "${HEALTHCHECK_CHECK_SCHEDULER:-1}"; then
    if [ "$GATEWAY_DOWN" = 1 ]; then
        result scheduler skip "$(L "not checked, the gateway is down (it hosts the scheduler)" "nicht geprüft, das Gateway ist aus (es enthält den Scheduler)")"
    else
        check_scheduler
    fi
fi
if on "${HEALTHCHECK_CHECK_CRON_JOBS:-1}"; then
    if [ "$GATEWAY_DOWN" = 1 ]; then
        result cron_jobs skip "$(L "not checked, the gateway is down" "nicht geprüft, das Gateway ist aus")"
    else
        check_cron_jobs
    fi
fi
on "${HEALTHCHECK_CHECK_DISK:-1}" && check_disk
on "${HEALTHCHECK_CHECK_DOCKER:-1}" && check_docker
if [ -n "$URLS" ] && on "${HEALTHCHECK_CHECK_URL:-1}"; then check_url; fi

# ------------------------------------------------------------- alarm texts --

# Sets T_TITLE (what is wrong), T_CHECKED (what was checked), T_MEANS (what it
# means for you), T_LOOK (the first thing to look at).
explain() {
    local home="$HERMES_HOME"
    if [ "$HC_LANG" = de ]; then
        case "$1" in
        gateway)
            T_TITLE="Das Hermes-Gateway läuft nicht"
            T_CHECKED="Ob der Gateway-Prozess für $home lebt (Datei gateway.pid, abgeglichen mit dem laufenden Prozess)."
            T_MEANS="Dein Agent ist offline: Er antwortet in keinem Chat (Telegram, E-Mail und so weiter) und kein geplanter Job läuft, weil der Scheduler im Gateway steckt."
            T_LOOK="Führe 'hermes gateway status' aus und lies dann das Ende des Logs mit 'hermes logs gateway -n 50'. Gestartet wird es wieder mit 'hermes gateway start' (als Dienst) oder 'hermes gateway run' (im Vordergrund)." ;;
        scheduler)
            T_TITLE="Der Scheduler für geplante Jobs steht"
            T_CHECKED="Ob die Datei cron/ticker_heartbeat in $home frisch ist. Der Scheduler schreibt sie etwa jede Minute."
            T_MEANS="Das Gateway läuft vielleicht noch, aber geplante Jobs werden nicht mehr ausgelöst. Berichte, Erinnerungen und Backups bleiben still aus, ohne dass jemand eine Fehlermeldung sieht."
            T_LOOK="Führe 'hermes cron status' aus. Meldet es einen hängenden Ticker, hilft meist ein Neustart des Gateways (aus einer normalen Shell, nicht aus dem Agenten heraus). Danach in 'hermes logs gateway -n 100' nach der Ursache suchen." ;;
        cron_jobs)
            T_TITLE="Mindestens ein geplanter Job hat ein Problem"
            T_CHECKED="Was 'hermes cron doctor' meldet (letzter Lauf fehlgeschlagen, Ergebnis nicht zugestellt, Lauf überfällig, Skript fehlt)."
            T_MEANS="Ein Job, auf den du dich verlässt, läuft nicht oder liefert sein Ergebnis nicht ab. Der Rest des Systems arbeitet normal weiter."
            T_LOOK="Führe 'hermes cron doctor' selbst aus: Es nennt die Job-ID und den Grund. Mit 'hermes cron list' siehst du alle Jobs, mit 'hermes cron run <id>' startest du einen Job zur Probe." ;;
        disk)
            T_TITLE="Der Speicherplatz wird knapp"
            T_CHECKED="Wie viel Prozent auf den überwachten Laufwerken frei sind (Grenze: $DISK_MIN_FREE Prozent)."
            T_MEANS="Ist ein Laufwerk voll, schlagen Schreibzugriffe fehl: Sitzungen, Datenbanken und Logs gehen kaputt oder werden nicht mehr gespeichert, und Dienste stürzen ab."
            T_LOOK="Führe 'df -h' aus und finde den größten Ordner mit 'du -xh --max-depth=1 / | sort -h | tail'. Oft sind es alte Logs, Docker-Images ('docker system df') oder Backups." ;;
        docker)
            T_TITLE="Docker-Container laufen nicht, obwohl sie laufen sollten"
            T_CHECKED="Alle Container mit einer Neustart-Regel (restart policy) und ob sie gerade laufen."
            T_MEANS="Ein Dienst, der automatisch zurückkommen sollte, ist nicht da. Nach einem Neustart des Servers heißt das: Docker oder der Container ist nicht wieder hochgekommen."
            T_LOOK="Führe 'docker ps -a' aus und lies dann 'docker logs --tail 50 <name>'. Mit 'docker start <name>' startest du den Container, 'systemctl status docker' zeigt, ob der Docker-Dienst selbst läuft." ;;
        url)
            T_TITLE="Eine überwachte Web-Adresse antwortet nicht richtig"
            T_CHECKED="Ob die eingestellte Adresse mit einem erwarteten HTTP-Code antwortet."
            T_MEANS="Der Dienst dahinter (zum Beispiel ein API-Server oder ein Dashboard) ist nicht erreichbar oder meldet einen Fehler."
            T_LOOK="Rufe die Adresse selbst auf: 'curl -i <adresse>'. Prüfe danach, ob der Dienst läuft und auf diesem Port lauscht." ;;
        esac
    else
        case "$1" in
        gateway)
            T_TITLE="The Hermes gateway is not running"
            T_CHECKED="Whether the gateway process for $home is alive (file gateway.pid, matched against the running process)."
            T_MEANS="Your agent is offline: it answers in no chat (Telegram, e-mail and so on) and no scheduled job runs, because the scheduler lives inside the gateway."
            T_LOOK="Run 'hermes gateway status', then read the end of the log with 'hermes logs gateway -n 50'. Start it again with 'hermes gateway start' (as a service) or 'hermes gateway run' (in the foreground)." ;;
        scheduler)
            T_TITLE="The scheduler for timed jobs is stuck"
            T_CHECKED="Whether the file cron/ticker_heartbeat in $home is fresh. The scheduler writes it about once a minute."
            T_MEANS="The gateway may still be up, but timed jobs are no longer fired. Reports, reminders and backups silently stop, and nobody sees an error."
            T_LOOK="Run 'hermes cron status'. If it reports a stalled ticker, restarting the gateway usually fixes it (from a normal shell, not from inside the agent). Then look for the cause in 'hermes logs gateway -n 100'." ;;
        cron_jobs)
            T_TITLE="At least one scheduled job has a problem"
            T_CHECKED="What 'hermes cron doctor' reports (last run failed, result not delivered, run overdue, script missing)."
            T_MEANS="A job you rely on is not running or does not deliver its result. The rest of the system keeps working normally."
            T_LOOK="Run 'hermes cron doctor' yourself: it names the job id and the reason. 'hermes cron list' shows all jobs, 'hermes cron run <id>' runs one as a trial." ;;
        disk)
            T_TITLE="Disk space is running low"
            T_CHECKED="How much of each watched disk is free, in percent (limit: $DISK_MIN_FREE percent)."
            T_MEANS="When a disk is full, writes fail: sessions, databases and logs break or stop being saved, and services crash."
            T_LOOK="Run 'df -h', then find the biggest folder with 'du -xh --max-depth=1 / | sort -h | tail'. Usual suspects are old logs, Docker images ('docker system df') and backups." ;;
        docker)
            T_TITLE="Docker containers are not running although they should be"
            T_CHECKED="All containers that have a restart policy, and whether they are running right now."
            T_MEANS="A service that should come back by itself is missing. After a server reboot this means Docker or the container did not come back up."
            T_LOOK="Run 'docker ps -a', then 'docker logs --tail 50 <name>'. 'docker start <name>' starts a container, 'systemctl status docker' shows whether the Docker service itself is up." ;;
        url)
            T_TITLE="A watched web address does not answer properly"
            T_CHECKED="Whether the configured address answers with an expected HTTP code."
            T_MEANS="The service behind it (for example an API server or a dashboard) is unreachable or returns an error."
            T_LOOK="Call the address yourself: 'curl -i <address>'. Then check that the service is running and listens on that port." ;;
        esac
    fi
}

# Title for the RECOVERED message of each check.
fine_title() {
    case "$1" in
    gateway)   L "The Hermes gateway is running again" "Das Hermes-Gateway läuft wieder" ;;
    scheduler) L "The scheduler for timed jobs is working again" "Der Scheduler für geplante Jobs arbeitet wieder" ;;
    cron_jobs) L "Scheduled jobs report no problems again" "Die geplanten Jobs melden wieder keine Probleme" ;;
    disk)      L "Disk space is fine again" "Der Speicherplatz reicht wieder" ;;
    docker)    L "All Docker containers are running again" "Alle Docker-Container laufen wieder" ;;
    url)       L "The watched web address answers again" "Die überwachte Web-Adresse antwortet wieder" ;;
    *)         L "$1 is fine again" "$1 ist wieder in Ordnung" ;;
    esac
}

human_duration() { # seconds -> "40 s" / "5 min" / "3 h 10 min"
    local s="$1" h m
    [ "$s" -lt 0 ] && s=0
    if [ "$s" -lt 60 ]; then echo "$s s"; return; fi
    h=$((s / 3600)); m=$(((s % 3600) / 60))
    if [ "$h" -gt 0 ]; then echo "$h h $m min"; else echo "$m min"; fi
}

reboot_note() {
    [ "$RECENT_REBOOT" = 1 ] || return 0
    if [ "$HC_LANG" = de ]; then
        echo "Hinweis: Der Server wurde vor $UPTIME_MIN Minuten neu gestartet. Wahrscheinlich ist das hier nach dem Neustart nicht wieder hochgekommen."
    else
        echo "Note: the server was rebooted $UPTIME_MIN minutes ago. This probably did not come back up after the reboot."
    fi
}

# ------------------------------------------------------- decide what to say --

declare -A Q_KIND=()
ANY_DOWN=0
for n in "${CHECK_ORDER[@]}"; do
    st="${R_STATUS[$n]}"
    pst="${S_STATUS[$n]:-ok}"
    case "$st" in
    skip)
        out "[SKIP] $n: ${R_DETAIL[$n]}"
        ;;
    ok)
        out "[ OK ] $n: ${R_DETAIL[$n]}"
        if [ "$pst" = down ] && [ "${S_ALERTED[$n]:-0}" = 1 ]; then
            Q_KIND[$n]=recovered
        else
            S_STATUS[$n]=ok; S_SINCE[$n]=0; S_LAST[$n]=0; S_FAILS[$n]=0; S_ALERTED[$n]=0
        fi
        [ "$pst" != down ] || log "recovered: $n"
        ;;
    down)
        ANY_DOWN=1
        out "[DOWN] $n: ${R_DETAIL[$n]}"
        fails=$(( ${S_FAILS[$n]:-0} + 1 ))
        [ "$pst" = down ] || S_SINCE[$n]=$NOW
        S_FAILS[$n]=$fails
        if [ "$pst" != down ]; then
            [ "$fails" -ge "$CONFIRM_RUNS" ] || { S_STATUS[$n]=ok; continue; }
            S_STATUS[$n]=down; S_ALERTED[$n]=0
            Q_KIND[$n]=new
        elif [ "${S_ALERTED[$n]:-0}" != 1 ]; then
            Q_KIND[$n]=new
        elif [ "$REMIND_HOURS" -gt 0 ] && [ $((NOW - ${S_LAST[$n]:-0})) -ge $((REMIND_HOURS * 3600)) ]; then
            Q_KIND[$n]=remind
        fi
        ;;
    esac
done

# ------------------------------------------------------------ build message --

if [ "${#Q_KIND[@]}" -gt 0 ]; then
    new_n=0; rem_n=0; rec_n=0
    for n in "${!Q_KIND[@]}"; do
        case "${Q_KIND[$n]}" in new) new_n=$((new_n + 1)) ;; remind) rem_n=$((rem_n + 1)) ;; recovered) rec_n=$((rec_n + 1)) ;; esac
    done
    if [ "$HC_LANG" = de ]; then
        [ "$new_n" -eq 1 ] && w_new="neues Problem" || w_new="neue Probleme"
        [ "$rem_n" -eq 1 ] && w_rem="Problem besteht" || w_rem="Probleme bestehen"
        if [ "$new_n" -gt 0 ]; then subject="[hermes-healthcheck] $HOST: ALARM, $new_n $w_new"
        elif [ "$rem_n" -gt 0 ]; then subject="[hermes-healthcheck] $HOST: Erinnerung, $rem_n $w_rem weiter"
        else subject="[hermes-healthcheck] $HOST: wieder in Ordnung"; fi
    else
        [ "$new_n" -eq 1 ] && w_new="new problem" || w_new="new problems"
        [ "$rem_n" -eq 1 ] && w_rem="problem" || w_rem="problems"
        if [ "$new_n" -gt 0 ]; then subject="[hermes-healthcheck] $HOST: ALARM, $new_n $w_new"
        elif [ "$rem_n" -gt 0 ]; then subject="[hermes-healthcheck] $HOST: reminder, $rem_n $w_rem still open"
        else subject="[hermes-healthcheck] $HOST: all fine again"; fi
    fi
    body="$subject
$(date '+%Y-%m-%d %H:%M:%S %Z')
"
    for n in "${CHECK_ORDER[@]}"; do
        kind="${Q_KIND[$n]:-}"
        [ -n "$kind" ] || continue
        explain "$n"
        dur=$(human_duration $((NOW - ${S_SINCE[$n]:-NOW})))
        detail="${R_DETAIL[$n]}"
        detail="${detail//$'\n'/$'\n'                  }"
        case "$kind" in
        new)
            if [ "$HC_LANG" = de ]; then
                body+="
PROBLEM: $T_TITLE
  Gemessen:       $detail
  Geprüft wurde:  $T_CHECKED
  Das bedeutet:   $T_MEANS
  Zuerst ansehen: $T_LOOK
"
            else
                body+="
PROBLEM: $T_TITLE
  Measured:   $detail
  Checked:    $T_CHECKED
  Meaning:    $T_MEANS
  Look first: $T_LOOK
"
            fi
            note=$(reboot_note)
            [ -n "$note" ] && body+="  $note
"
            ;;
        remind)
            if [ "$HC_LANG" = de ]; then
                body+="
ERINNERUNG: $T_TITLE (seit $dur, immer noch offen)
  Gemessen:       $detail
  Zuerst ansehen: $T_LOOK
"
            else
                body+="
REMINDER: $T_TITLE (down for $dur, still open)
  Measured:   $detail
  Look first: $T_LOOK
"
            fi
            ;;
        recovered)
            if [ "$HC_LANG" = de ]; then
                body+="
WIEDER IN ORDNUNG: $(fine_title "$n")
  Das Problem bestand $dur lang und ist jetzt behoben.
  Jetzt gemessen: $detail
"
            else
                body+="
RECOVERED: $(fine_title "$n")
  The problem lasted $dur and is gone now.
  Measured now: $detail
"
            fi
            ;;
        esac
    done
    # one line with every other check, so the reader sees the whole picture
    others=""
    for n in "${CHECK_ORDER[@]}"; do
        [ -n "${Q_KIND[$n]:-}" ] && continue
        others+="$n=${R_STATUS[$n]} "
    done
    if [ -n "$others" ]; then
        if [ "$HC_LANG" = de ]; then body+="
Übrige Prüfungen: $others
"; else body+="
Other checks: $others
"; fi
    fi
    if [ "$HC_LANG" = de ]; then
        body+="
Gesendet von hermes-healthcheck auf $HOST. Du kannst die Prüfung jederzeit von Hand starten: $SCRIPT_PATH"
    else
        body+="
Sent by hermes-healthcheck on $HOST. You can run the check by hand at any time: $SCRIPT_PATH"
    fi

    if send_alert "$subject" "$body"; then
        sent=1
        out "$(L "alarm sent" "Alarm gesendet"): $subject"
        log "alarm sent: $subject"
    else
        sent=0
        out "$(L "ALARM COULD NOT BE SENT, will retry on the next run" "ALARM KONNTE NICHT GESENDET WERDEN, nächster Versuch beim nächsten Lauf")"
    fi
    for n in "${!Q_KIND[@]}"; do
        case "${Q_KIND[$n]}" in
        new)
            if [ "$sent" = 1 ]; then S_ALERTED[$n]=1; S_LAST[$n]=$NOW; fi ;;
        remind)
            [ "$sent" = 1 ] && S_LAST[$n]=$NOW ;;
        recovered)
            if [ "$sent" = 1 ]; then
                S_STATUS[$n]=ok; S_SINCE[$n]=0; S_LAST[$n]=0; S_FAILS[$n]=0; S_ALERTED[$n]=0
            fi ;;
        esac
    done
else
    if [ "$ANY_DOWN" = 1 ]; then
        if [ "$REMIND_HOURS" -gt 0 ]; then
            out "$(L "no new alarm: the problem is already reported (next reminder after $REMIND_HOURS h)" "kein neuer Alarm: das Problem ist schon gemeldet (nächste Erinnerung nach $REMIND_HOURS h)")"
        else
            out "$(L "no new alarm: the problem is already reported (reminders are off)" "kein neuer Alarm: das Problem ist schon gemeldet (Erinnerungen sind aus)")"
        fi
    fi
fi

save_state

if [ "$ANY_DOWN" = 1 ]; then exit 1; fi
exit 0
