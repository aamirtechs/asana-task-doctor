# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Flag open tasks with no section

Title: Warn on open tasks with a blank section

Description: When a Section/Column column is present,
an open task with a blank section sits outside every
board column, so board views hide it while list views
still count it, and the by-section table quietly files
it under "(no section)". The audit flags done sections
holding open tasks and completed tasks in open
sections, but not the blank case. Add a
`missing-section` warning for open tasks with a blank
section when the column exists, matching how missing
due dates and missing created dates are already
reported. Completed tasks with a blank section are
history and stay unflagged, and files without the
column report exactly as before.

Difficulty: Easy

Acceptance criteria: a fixture with a Section column
flags the open blank-section task as a warning and
leaves the completed blank-section task alone; files
without the column report exactly as before; the
three bundled examples report exactly as before;
tests cover the open, completed, and absent-column
cases.

## 2. Add a second-file diff mode

Title: Add a diff mode comparing two project exports

Description: Add a `--diff OLD.csv` flag that compares
two exports by task id and reports tasks added, tasks
removed, and tasks whose assignee, section, due date,
or completed state changed since the old export. A
weekly project clean then answers "what got done, what
went stale, and what did the cleanup actually close"
without a spreadsheet VLOOKUP session. The normal
audit of the new file still runs.

Difficulty: Medium

Acceptance criteria: diffing the sample against the
clean file lists the added and removed task ids; an
assignee or completed-state change on a shared id is
reported with old and new values; JSON gains a `diff`
block; running without `--diff` is byte-identical to
today; tests cover added, removed, changed and
unchanged.

## 3. Report hygiene by project and by section

Title: Break stale, overdue and unassigned counts down by project and section

Description: The summary counts tasks by section and
by project, and counts stale, overdue, and unassigned
tasks overall, but not where they live, so one
neglected project or one rotting section hides inside
the total. Report per project and per section: open
tasks, stale, overdue, and unassigned, in the text and
JSON reports. That is the table that decides which
project owner or section to fix first.

Difficulty: Easy

Acceptance criteria: a fixture with two projects
reports the exact per-project counts; files without
the columns report exactly as before; JSON gains
`by_project_hygiene` and `by_section_hygiene` blocks
only when the columns exist; tests cover the
two-project fixture and the absent columns.

## 4. Check the Priority custom field

Title: Flag unassigned high priority tasks from the Priority custom field

Description: Many workspaces carry a Priority custom
field, which exports as its own column, and the audit
currently ignores it like every other custom field.
When a Priority column is present, flag open tasks
with a high priority value and no assignee as an
error, the most urgent work with no owner, and warn
on open tasks with no priority value. Values are read
by their words (High, Highest, P0, P1 read as high),
and an unrecognised value warns once rather than
being guessed at, matching how sections are handled.

Difficulty: Easy

Acceptance criteria: a fixture with a Priority column
flags the unassigned high priority task as an error
and the blank priority task as a warning; files
without the column report exactly as before; the
three bundled examples report exactly as before;
tests cover the high, blank, and unrecognised values
and the absent column.
