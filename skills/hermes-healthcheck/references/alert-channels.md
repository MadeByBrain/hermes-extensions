# Alert channels

The script has no built in channel. `HEALTHCHECK_ALERT_CMD` is any shell command. It receives the message on **stdin**, one message per run (all new problems, reminders and recoveries of that run together). Two variables are set for the command:

- `HEALTHCHECK_SUBJECT`: one line, for example `[hermes-healthcheck] myserver: ALARM, 1 new problem`
- `HEALTHCHECK_HOST`: the host name

If the command exits non-zero (or runs longer than `HEALTHCHECK_ALERT_TIMEOUT`, default 60 s), the script treats the alarm as **not sent** and tries again on the next run. The subject is also the first line of the body, so channels without a subject can ignore the variable.

The config file is parsed as `KEY=VALUE` lines and never executed. Values are not expanded when read. They are expanded when the command runs, from the environment, so secrets can live in their own variables in the same file (keep the file at mode 600):

```
TELEGRAM_BOT=<bot token from BotFather>
TELEGRAM_CHAT=<your chat id>
HEALTHCHECK_ALERT_CMD=curl -fsS --max-time 20 "https://api.telegram.org/bot${TELEGRAM_BOT}/sendMessage" -d "chat_id=${TELEGRAM_CHAT}" --data-urlencode "text@-"
```

Always test a channel with `hermes-healthcheck.sh --test-alert` before you rely on it. An untested alert channel is not a channel.

## Telegram (Bot API with curl)

1. Create a bot with @BotFather and copy the token.
2. Send the bot one message, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and read `chat.id`.
3. Put token and chat id in the config file (above).

Tested here against a local stand-in server only: the request is a form POST with `chat_id` and the URL encoded text, German umlauts arrive intact. Not tested against the real Telegram servers. Telegram cuts messages at 4096 characters, a normal alarm is far below that.

## Mail via Python (smtplib, no extra package)

Needs only `python3`. Works with a plain SMTP server on a local network (as in the demo) and with STARTTLS providers.

```
HEALTHCHECK_ALERT_CMD=python3 -c 'import sys,os,smtplib; from email.message import EmailMessage; e=lambda k,d=None: os.environ.get(k,d); m=EmailMessage(); m["Subject"]=e("HEALTHCHECK_SUBJECT"); m["From"]=e("MAIL_FROM"); m["To"]=e("MAIL_TO"); m.set_content(sys.stdin.read()); s=smtplib.SMTP(e("MAIL_HOST"),int(e("MAIL_PORT","587")),timeout=20); s.starttls() if e("MAIL_TLS","1")=="1" else None; s.login(e("MAIL_USER"),e("MAIL_PASS")); s.send_message(m); s.quit()'
MAIL_HOST=smtp.example.com
MAIL_PORT=587
MAIL_TLS=1
MAIL_USER=alerts@example.com
MAIL_PASS=<app password>
MAIL_FROM=alerts@example.com
MAIL_TO=you@example.com
```

Tested with a mail server without TLS: the script sent an alarm and a recovery, both were read back over IMAP with umlauts intact. The STARTTLS branch (`MAIL_TLS=1`) was not run here. If your provider blocks outgoing SMTP ports (some hosting providers do), use a channel over HTTPS (Telegram, ntfy or your mail provider's web API).

## Mail via msmtp or sendmail

If `msmtp` (or a local MTA with `sendmail`) is already set up for the user that runs the check:

```
HEALTHCHECK_ALERT_CMD=bash -c '{ printf "To: you@example.com\nSubject: %s\nMIME-Version: 1.0\nContent-Type: text/plain; charset=UTF-8\n\n" "$HEALTHCHECK_SUBJECT"; cat; } | msmtp -t'
```

For a local MTA replace `msmtp -t` with `sendmail -t`. Not tested here (neither is installed on the test machine). The MIME lines matter: without them German umlauts arrive broken.

## ntfy

```
NTFY_URL=https://ntfy.sh/<a long random topic name>
HEALTHCHECK_ALERT_CMD=curl -fsS --max-time 20 -H "Title: ${HEALTHCHECK_SUBJECT}" -H "Priority: high" --data-binary @- "${NTFY_URL}"
```

A topic name on the public ntfy.sh server is readable by everyone who knows it, so pick a long random one or use your own ntfy server.

Tested here against a local stand-in server only: the `Title` and `Priority` headers and the body arrive. Not tested against ntfy.sh itself.

## A file (or any log)

```
HEALTHCHECK_ALERT_CMD=cat >> "$HOME/hermes-alerts.txt"
```

Tested: the alarm text lands in the file.

Useful as a first channel while you build the real one.

## Several channels at once

Wrap them in one command. The exit code of the wrapper decides about a resend, so end it with the channel you care about most (a non-zero exit means "retry the whole message next run"):

```
HEALTHCHECK_ALERT_CMD=bash -c 'm=$(cat); printf "%s\n" "$m" >> "$HOME/hermes-alerts.txt"; printf "%s\n" "$m" | curl -fsS --max-time 20 -H "Title: ${HEALTHCHECK_SUBJECT}" --data-binary @- "${NTFY_URL}"'
```

Here a failing file write does not block, while a failing ntfy call is retried.

## What you do not want

- Do not use a Hermes cron job or the Hermes messaging gateway as the channel for the critical alarm. If the gateway is the thing that is down, the alarm dies with it. Telegram, mail and ntfy over their own HTTP or SMTP connection do not depend on Hermes.
- Do not put the token into the command text itself. Use a variable in the 600 config file.
