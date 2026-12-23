# Changelog

## 1.0.0 - 2026-12-23

Initial release.

* Offline audit of one Asana project CSV export, one
  task per row, subtasks as their own rows. Only the
  Task ID or Name column is required; a file with
  neither is rejected with exit 2 and the aliases
  tried are listed. Header matching is
  case-insensitive and folds underscores, hyphens,
  slashes, and parentheses to spaces, so
  Section/Column and task_id match. Aliases cover
  search view and re-saved export variants, and a
  Completed column holding true or false is read as a
  flag. Absent optional columns switch their checks
  off. Custom field columns are ignored.
* A blank Completed At means open. Tags, Projects,
  Blocked By, and Blocking are comma joined in one
  cell. Parent Task holds the parent name; parent and
  dependency references match task names in the file,
  or task ids in re-saved variants.
* Sections are classified by the words they carry
  (Done, Completed, Closed, Shipped read as done; To
  Do, In Progress, Backlog, Recently assigned read as
  open; Not done reads as open), because section
  names are custom. An unrecognised section is skipped
  by the section checks, never guessed at.
* Errors: overdue open tasks with days overdue,
  duplicate and empty task ids, empty or placeholder
  names, invalid dates, future created, completed, or
  last modified dates (future start and due dates are
  plans, never flagged), completed before created,
  modified before created, start after due, completed
  before start, completed flag contradicting the
  Completed At date, orphaned subtasks, parents
  completed over open subtasks, self-parent and
  self-blocked tasks, malformed rows.
* Warnings: stale open tasks (not modified for at
  least `--stale-days`, default 30, exactly 30
  counts), very old open tasks (created at least 90
  days ago), unassigned open tasks, open tasks with
  no due date, duplicate open names in the same
  project and section, completed late with lateness
  in days, blocked by completed or missing tasks,
  blocking missing tasks, assignee with no email and
  email with no assignee, invalid assignee emails,
  low context open tasks with no notes and no tags,
  done sections holding open tasks and completed
  tasks in open sections, one assignee holding more
  than half of the overdue work, completed with no
  Completed At date, missing created dates, due dates
  before created dates.
* Dates accept ISO 8601 with or without a timezone
  and the forms workspace date formats produce, such
  as Dec 23, 2026 and 23/12/2026.
* Report: tasks, open and completed counts, health
  score (100 minus (100 times errors plus 20 times
  warnings) divided by tasks, floored at 0), audit
  date and stale limit, overdue, unassigned, stale,
  and completed late counts, median cycle time,
  busiest assignee, by-section and by-project
  breakdowns, overdue aging buckets, open tasks per
  assignee with overdue counts, per-task health table
  ranked riskiest first, findings by code, findings
  grouped by code.
* Flags: `--format text|json|csv`, `--json`,
  `--check`, `--strict`, `--fail-on error|warning|never`,
  `--stale-days`, `--as-of`, `--verbose`,
  `--max-examples`, `--out`. Exit codes 0 clean at the
  fail level, 1 findings at or above it, 2 file or
  usage error.
* Examples: `examples/clean.csv` (10 tasks, health
  100, exit 0), `examples/warnings-only.csv` (12
  tasks, 0 errors, 15 warnings, health 75, exit 0 by
  default and 1 with `--strict`), `examples/sample.csv`
  (33 data rows, one malformed, 32 tasks, 20 errors,
  19 warnings, health 26, exit 1), all run with
  `--as-of 2026-12-23`.
* Judgment calls: blank Completed At means open and
  an unreadable non-empty value reads as completed
  with an invalid-date error; sections classified by
  their words, never guessed; missing-field warnings
  judge open tasks only; duplicate names warn and
  only among open tasks in the same project and
  section; missing dependency references warn because
  a partial export can cause them, orphaned subtasks
  error; completed late judged by calendar day.
* Browser demo at
  https://aamirtechs.github.io/asana-task-doctor/
  with the sample preloaded, running fully in the browser
  with a report matching the CLI.
* Zero dependencies, Python 3.9 or newer. 150 tests.
