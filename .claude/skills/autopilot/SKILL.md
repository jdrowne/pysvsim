---
name: autopilot
description: Start, restart or stop a reminder that tells the session to continue autonomously every 30 minutes. Use when the user says "start autopilot", "restart autopilot" or "stop autopilot". Takes `start`, `restart` or `stop`; `start` and `restart` also take `--skip-label <label>`, repeatable.
argument-hint: start|restart [--skip-label <label>]... | stop
---

# Autopilot

The autopilot is one recurring reminder and nothing else. It lists no issues,
picks no work and does not end itself.

Load `CronCreate`, `CronDelete` and `CronList` with `ToolSearch` first. The
autopilot's reminder is any job in `CronList` whose prompt begins `Continue
autonomously`; leave every other job alone.

With no sub-command, an unknown one, `--skip-label` without a label, or
`--skip-label` on `stop`, show the usage from `argument-hint` and change nothing.

## `start`

1. Call `CronList`. If the reminder already exists, say so, suggest `restart`,
   and stop here.
2. Call `CronCreate` with `recurring: true`, cron `13,43 * * * *` and exactly
   this prompt:

   ```text
   Continue autonomously
   ```

   With `--skip-label`, the prompt is this instead, with the last sentence
   repeated for each label given:

   ```text
   Continue autonomously. Leave every issue labelled '<label>' to a person.
   ```

3. Report the job's ID, its next run and any skipped labels, and that the
   reminder fires only while the session is idle, ends with the session, and
   expires after 30 days.

## `restart`

Do `stop`, then `start` with the flags given to `restart`. Labels from the
earlier start are not carried over.

## `stop`

`CronDelete` the reminder, call `CronList` again to confirm it is gone, and
report it. If there was none, say the autopilot was not running.
