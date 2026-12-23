# asana-task-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/asana-task-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/asana-task-doctor/issues)

A zero-dependency Python CLI that audits an Asana
project CSV export offline. Asana will happily keep an
open task three months past its due date, a parent task
completed over live subtasks, the same task name filed
twice in one section, a task blocked by work that
finished weeks ago, and one person quietly holding most
of the overdue list, and nobody notices until the weekly
report, the migration, or the re-import stops adding up.
CSV import never updates existing tasks, so a re-import
duplicates them. Asana's own reports chart the data as
recorded. This tool audits the export itself for the
contradictions: duplicate task ids and names, overdue,
unassigned, stale, and very old open work, orphaned
subtasks, stale dependencies, assignee and email
disagreeing, and sections that read as done while the
task is still open.

It runs on your own machine, in CI, or inside a cleanup
script, with no account, no API token and no network. No
project data leaves the machine, which matters when the
file is the whole project.

## Try it in your browser

No install needed:
[aamirtechs.github.io/asana-task-doctor](https://aamirtechs.github.io/asana-task-doctor/)
runs the same audit 100% in your browser, with the
bundled sample loaded. Nothing is uploaded.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install asana-task-doctor
```

Or run it straight from the source checkout:

```bash
python3 asana_task_doctor.py examples/sample.csv --as-of 2026-12-23
```

## Input

One task per row, subtasks as their own rows, as Asana
exports a project or a search view. The only required
column is `Task ID` or `Name`; a file with neither is
rejected with exit 2 and the aliases tried are listed.
Optional columns the checks use when present:
`Created At`, `Completed At`, `Last Modified`,
`Section/Column`, `Assignee`, `Assignee Email`,
`Start Date`, `Due Date`, `Tags`, `Notes`, `Projects`,
`Parent Task`, `Blocked By`, and `Blocking`. Extra
columns, including one column per custom field, are
ignored, so a full export works as-is. An optional
column that is absent entirely switches its checks off
instead of flagging every row.

Header matching is case-insensitive, and underscores,
hyphens, slashes, and parentheses fold to spaces, so
`Task ID`, `task_id`, `TASK-ID`, and `Section/Column`
all match. Aliases cover the export variants: `ID` or
`GID` for the task id, `Title` for the name, `Section`
or `Column`, `Assigned To`, `Created`, `Updated`,
`Deadline`, `Description` for notes, `Project`,
`Parent`, and `Dependencies` for blocked by. A
`Completed` column holding true or false instead of a
date is read as a flag, and an `Is Completed` column is
checked against the Completed At date.

A blank `Completed At` means the task is open. `Tags`,
`Projects`, `Blocked By`, and `Blocking` are comma
joined in one cell. `Parent Task` holds the parent task
name, and parent and dependency references are matched
against task names in the file, or task ids in re-saved
variants that carry ids instead.

Sections are classified by the words they carry, because
section names are custom: Done, Completed, Finished,
Closed, and Shipped read as done; To Do, In Progress,
Backlog, Recently assigned, Do today, and similar read
as open. A section matching neither is skipped by the
section checks, never guessed at.

Dates accept ISO 8601 with or without a timezone and
the forms workspace date formats produce, such as
`Dec 23, 2026`, `23 Dec 2026`, and `23/12/2026`.

Staleness and overdue are judged as of now by default.
`--as-of YYYY-MM-DD` pins the audit date, which is how
the bundled examples are run below so their numbers
never drift.

## Usage

```bash
# Audit a project export (exit 1 if any error is found)
python3 asana_task_doctor.py project-export.csv

# CI gate: fail on warnings too
python3 asana_task_doctor.py export.csv --strict

# A 14 day stale window instead of the default 30
python3 asana_task_doctor.py export.csv --stale-days 14

# Machine-readable findings for a fixing spreadsheet
python3 asana_task_doctor.py export.csv --format csv --out findings.csv
python3 asana_task_doctor.py export.csv --json

# Read from stdin
cat export.csv | python3 asana_task_doctor.py -
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `csv_file` | required | Asana project CSV path, or `-` for stdin |
| `--format text\|json\|csv` | `text` | Report format; csv is one finding per row |
| `--json` | off | Shortcut for `--format json` |
| `--check` | off | CI gate: exit 1 when any error is found |
| `--strict` | off | Exit 1 on warnings as well as errors |
| `--fail-on error\|warning\|never` | `error` | Fail level; `--strict` and `--check` override it |
| `--stale-days DAYS` | `30` | Days with no modification before an open task is stale; exactly this many counts |
| `--as-of YYYY-MM-DD` | now | Judge overdue, staleness, and future dates as of this date |
| `--verbose` | off | Show every finding, not just examples |
| `--max-examples N` | `5` | Example findings per check code in text mode |
| `--out FILE` | stdout | Write the report to a file |

Exit codes: 0 clean at the fail level, 1 findings at or
above the fail level, 2 file or usage error (missing
file, or no Task ID or Name column, so the file is not
an Asana project export).

## Example

Real output from the bundled messy sample
(`examples/sample.csv`, 33 data rows, one of them
malformed, so 32 tasks), first 45 lines:

```text
asana-task-doctor 1.0.0
Tasks: 32  Open: 28  Completed: 4
Audit date: 2026-12-23 00:00  Stale limit: 30 days
Health score: 26/100
Errors: 20  Warnings: 19
Overdue: 6  Unassigned open: 2  Stale open: 1  Completed late: 1
Median cycle time: 10 days
Busiest assignee: Ana Ruiz with 9 open tasks

By section:
  To Do: 23
  In Progress: 5
  Done: 4
By project:
  Website Relaunch: 28
  Mobile App: 4
Overdue aging:
  1-7 days: 1
  8-30 days: 3
  31-90 days: 2
  over 90 days: 0

Open tasks per assignee:
assignee              open overdue errors warnings
Ana Ruiz                 9       4      6        5
Sara Kim                 8       2      7        2
Maya Chen                5       0      2        4
Tom Reed                 4       0      2        2
(unassigned)             2       0      0        3

Per-task health table (riskiest first):
task         name                         status    section          assignee         errors warnings score risk
1027         Import customer list         Open      To Do            Sara Kim              2        0    20 HIGH
1003         Migrate product data         Open      To Do            Ana Ruiz              1        1    13 MEDIUM
1004         Redesign footer              Open      To Do            Ana Ruiz              1        1    13 MEDIUM
1032         File expense report          Open      To Do            Sara Kim              1        1    13 MEDIUM
1001         Build homepage               Open      In Progress      Ana Ruiz              1        0    10 MEDIUM
1001         Copy of homepage task        Open      To Do            Ana Ruiz              1        0    10 MEDIUM
1002         Fix checkout bug             Open      In Progress      Ana Ruiz              1        0    10 MEDIUM
1005         Write help articles          Open      In Progress      Sara Kim              1        0    10 MEDIUM
1015         Close vendor account         Completed Done             Maya Chen             1        0    10 MEDIUM
1016         Draft hiring plan            Open      To Do            Maya Chen             1        0    10 MEDIUM
1017         Launch beta program          Open      To Do            Tom Reed              1        0    10 MEDIUM
1018         Run load test                Completed Done             Tom Reed              1        0    10 MEDIUM
1019         Polish onboarding screen     Open      To Do            Sara Kim              1        0    10 MEDIUM
```

Every finding then prints grouped by code, with the
task id and what is wrong. The sample exits 1. Its 20
errors and 19 warnings cover nearly every check in the
tool: six overdue open tasks with one assignee holding
four of them, a duplicate and an empty task id, an empty
name, invalid and future dates, a completed date before
the created date, a last modified date before the
created date, a start date after the due date, a task
completed before its start date, an orphaned subtask, a
parent completed over an open subtask, a task parenting
and a task blocking itself, and a malformed row, plus
warnings for stale and very old open work, a duplicate
open name, unassigned tasks, a missing due date, low
context, assignee and email disagreeing both ways, an
invalid assignee email, a late completion, stale and
missing dependencies, section wording disagreeing with
the completed state both ways, a missing created date,
and a due date before the created date.

The other bundled examples:

* `examples/clean.csv`: 10 tasks, 0 errors, 0 warnings,
  health 100/100, exit 0. It covers a subtask with an
  open parent, a blocked by reference to an open task,
  and completed tasks in a Done section completed on
  time.
* `examples/warnings-only.csv`: 12 tasks, 0 errors,
  15 warnings (a stale and very old task, unassigned
  tasks, a missing due date and created date, a
  duplicate open name, low context, assignee and email
  disagreeing both ways, a late completion, section
  wording disagreeing both ways, and blocked by a
  completed and a missing task), health 75/100, exit 0
  by default and exit 1 with `--strict`.

## What it checks

Errors:

* `overdue-open`: due date passed and the task is still
  open, with the days overdue. Due exactly on the audit
  date is not overdue.
* `duplicate-task-id`: the same task id exported twice,
  the classic merged export or re-import duplication.
* `empty-task-id`: a row with no task id, reported by
  its row number.
* `empty-name`: an empty name or a bare placeholder
  such as TBD, so the task cannot be searched or
  triaged by name.
* `invalid-date`, `future-date`: a created, completed,
  last modified, start, or due date that does not parse,
  or a created, completed, or last modified date after
  the audit date. A future start or due date is a plan,
  never flagged.
* `completed-before-created`, `modified-before-created`:
  dates that read backwards.
* `start-after-due`: scheduled to start after it is due.
* `completed-before-start`: completed before its start
  date.
* `completed-flag-mismatch`: marked not completed but
  carrying a Completed At date, so open reports and
  done reports both claim it.
* `orphaned-subtask`: the parent task name matches no
  task in this export, so the subtask rolls up into
  nothing.
* `parent-completed-subtask-open`: the parent is
  completed but this subtask is still open, so the
  parent was closed over live work.
* `self-parent`, `self-blocked`: a task naming itself
  as its parent, or listing itself in Blocked By, so it
  can never start.
* `malformed-row`: more or fewer cells than the header,
  the sign of an unquoted comma shifting the columns.
  The row is skipped and reported.

Warnings:

* `stale-open`: open and not modified for at least
  `--stale-days` (default 30, exactly 30 counts). Falls
  back to the created date when there is no last
  modified date.
* `very-old-open`: open and created at least 90 days
  before the audit date, even if it was touched
  recently.
* `unassigned-open`: open with no assignee, so nobody
  owns the next step.
* `missing-due-date`: open with no due date, so nothing
  forces a decision on it.
* `duplicate-name-open`: the same normalized name on
  another open task in the same project and section, so
  the project carries the same work twice. The first
  open task is the original; later ones are flagged
  against it. Completed duplicates are history, often
  recurring work, and never flagged.
* `completed-late`: completed after the due date, with
  the lateness in days. Completed on the due date is on
  time, judged by calendar day.
* `blocked-by-completed`: waiting on a task that is
  already completed, so the dependency is stale.
* `blocked-by-missing`, `blocking-missing`: a
  dependency naming no task in this export, so it
  cannot be checked. A partial export can cause this,
  so it warns rather than errors.
* `assignee-no-email`, `email-no-assignee`: assignee
  and assignee email disagreeing, which breaks matching
  a person on re-import. Only judged when both columns
  are present.
* `invalid-assignee-email`: an assignee email that does
  not look like an email address.
* `low-context`: open with no notes and no tags, so
  whoever picks it up starts from the name alone.
* `done-section-open`: sitting in a section that reads
  as done while Completed At is blank.
* `completed-in-open-section`: completed but sitting in
  a section that reads as open, so the board still
  shows it as live work.
* `overdue-concentration`: one assignee holding more
  than half of at least four overdue tasks, at least
  three of them, so one person is the bottleneck for
  late work.
* `completed-no-date`: marked completed with no
  Completed At date, so cycle time cannot be measured.
* `missing-created-date`, `due-before-created`: a task
  whose age cannot be judged, or a due date before the
  task was created.

The summary also prints open and completed counts,
overdue, unassigned, stale, and completed late counts,
median cycle time for completed tasks, the busiest
assignee, by-section and by-project breakdowns, overdue
aging buckets (1-7, 8-30, 31-90, and over 90 days), an
open-tasks-per-assignee table with overdue counts, a
per-task health table ranked riskiest first (risk score
10 per error and 3 per warning; HIGH at 20 or more,
MEDIUM at 6 or more), and findings by code.

## Health score

```text
health = max(0, 100 - (100 * errors + 20 * warnings) // tasks)
```

One error per task scores 0. A clean file scores 100.
The score is a triage number for comparing exports over
time, not a grade.

## Judgment calls

* A blank Completed At means open, exactly as Asana
  exports it. An unreadable non-empty Completed At
  value also reads as completed and draws an
  invalid-date error, because the intent is clear and
  flagging it overdue as well would invent a finding.
* Sections are classified by their words, not matched
  against one board layout. A section the tool cannot
  read is skipped by the section checks, because
  guessing whether "Frobnicate" means done would invent
  findings. "Not done" reads as open.
* Missing-field warnings judge open tasks only. A
  completed task with no assignee, due date, notes, or
  tags is history; flagging it would bury the open work
  that still needs decisions.
* Duplicate names are a warning, not an error, and only
  among open tasks in the same project and section.
  Recurring work can share a name on purpose, so the
  merge decision is a human one.
* Dependency references to tasks outside the export
  warn rather than error, because a partial export can
  make a real dependency look missing. An orphaned
  subtask errors, because the parent should travel with
  the subtask in a project export.
* Completed late is judged by calendar day. A task due
  on the 15th and completed that evening is on time,
  not late.
* Thresholds are inclusive: exactly 30 days silent is
  stale, exactly 90 days old is very old. The stale
  limit is configurable with `--stale-days`.
* Optional columns that are absent entirely switch their
  checks off: no Assignee column means no unassigned
  findings, and likewise for due date, notes, tags,
  parent, and the rest.
* The audit date defaults to now, and `--as-of` pins it,
  so a scheduled export can be re-audited later with the
  same answer.

## Development

```bash
python3 -m unittest discover -s tests
```

150 tests, zero dependencies. Examples live in
`examples/` and are covered by the test suite, so the
numbers in this README cannot drift silently.

## License

MIT. Copyright (c) 2026 Amir Hussain.
