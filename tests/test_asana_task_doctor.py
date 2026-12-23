"""Tests for asana_task_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import asana_task_doctor as doctor

AS_OF = datetime(2026, 12, 23, tzinfo=timezone.utc)
EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")

HEADER = ["Task ID", "Created At", "Completed At", "Last Modified",
          "Name", "Section/Column", "Assignee", "Assignee Email",
          "Start Date", "Due Date", "Tags", "Notes", "Projects",
          "Parent Task", "Blocked By", "Blocking"]
HEADER_LINE = ",".join(HEADER)


def make_row(**overrides):
    """One clean open task row, with field overrides."""
    row = {
        "task_id": "1001", "created": "2026-12-10",
        "completed_at": "", "modified": "2026-12-20",
        "name": "Fix login redirect", "section": "In Progress",
        "assignee": "Sara Kim", "email": "sara@example.com",
        "start": "2026-12-10", "due": "2027-01-10",
        "tags": "bug", "notes": "Users land on the home page.",
        "projects": "Website Relaunch", "parent": "",
        "blocked_by": "", "blocking": "",
    }
    row.update(overrides)
    cells = [row["task_id"], row["created"], row["completed_at"],
             row["modified"], row["name"], row["section"],
             row["assignee"], row["email"], row["start"],
             row["due"], row["tags"], row["notes"],
             row["projects"], row["parent"], row["blocked_by"],
             row["blocking"]]
    out = []
    for value in cells:
        value = str(value)
        if "," in value or '"' in value:
            value = '"%s"' % value.replace('"', '""')
        out.append(value)
    return ",".join(out)


def audit_text(text, **opt_overrides):
    opts = doctor.default_opts()
    opts.update(opt_overrides)
    tasks, findings = doctor.parse_csv_text(text, AS_OF)
    findings.extend(doctor.audit(tasks, AS_OF, opts))
    return tasks, findings


def audit_rows(rows, **opt_overrides):
    return audit_text(HEADER_LINE + "\n" + "\n".join(rows) + "\n",
                      **opt_overrides)


def codes(findings):
    return [item.code for item in findings]


class TestParsingHelpers(unittest.TestCase):
    def test_parse_timestamp_iso_z(self):
        parsed = doctor.parse_timestamp("2026-12-12T09:30:00Z")
        self.assertEqual(parsed.hour, 9)
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_parse_timestamp_iso_offset(self):
        parsed = doctor.parse_timestamp("2026-12-12T09:30:00+02:00")
        self.assertEqual(parsed.utcoffset().total_seconds(), 7200)

    def test_parse_timestamp_space_form(self):
        parsed = doctor.parse_timestamp("2026-12-12 09:30")
        self.assertEqual((parsed.day, parsed.minute), (12, 30))

    def test_parse_timestamp_date_only(self):
        parsed = doctor.parse_timestamp("2026-12-12")
        self.assertEqual(parsed.hour, 0)

    def test_parse_timestamp_us_long_form(self):
        parsed = doctor.parse_timestamp("Dec 23, 2026")
        self.assertEqual((parsed.month, parsed.day), (12, 23))

    def test_parse_timestamp_us_long_form_full_month(self):
        parsed = doctor.parse_timestamp("December 23, 2026")
        self.assertEqual((parsed.month, parsed.day), (12, 23))

    def test_parse_timestamp_day_month_year(self):
        parsed = doctor.parse_timestamp("23 Dec 2026")
        self.assertEqual((parsed.month, parsed.day), (12, 23))

    def test_parse_timestamp_slash_day_first(self):
        parsed = doctor.parse_timestamp("23/12/2026")
        self.assertEqual((parsed.month, parsed.day), (12, 23))

    def test_parse_timestamp_slash_month_first(self):
        parsed = doctor.parse_timestamp("12/23/2026")
        self.assertEqual((parsed.month, parsed.day), (12, 23))

    def test_parse_timestamp_invalid(self):
        self.assertIsNone(doctor.parse_timestamp("not-a-date"))
        self.assertIsNone(doctor.parse_timestamp(""))
        self.assertIsNone(doctor.parse_timestamp(None))

    def test_normalize_header(self):
        self.assertEqual(doctor.normalize_header("Task ID"),
                         "task id")
        self.assertEqual(doctor.normalize_header("TASK-ID"),
                         "task id")
        self.assertEqual(doctor.normalize_header("task_id"),
                         "task id")
        self.assertEqual(
            doctor.normalize_header("Section/Column"),
            "section column")

    def test_normalize_name(self):
        self.assertEqual(
            doctor.normalize_name("Fix Login Redirect!"),
            doctor.normalize_name("fix-login-redirect"))

    def test_placeholder_name(self):
        self.assertTrue(doctor.is_placeholder_name(""))
        self.assertTrue(doctor.is_placeholder_name("TBD"))
        self.assertTrue(doctor.is_placeholder_name("Untitled"))
        self.assertFalse(doctor.is_placeholder_name("Fix login"))

    def test_classify_section_done(self):
        self.assertEqual(doctor.classify_section("Done"), "done")
        self.assertEqual(doctor.classify_section("Completed"),
                         "done")
        self.assertEqual(doctor.classify_section("Shipped"),
                         "done")

    def test_classify_section_open(self):
        self.assertEqual(doctor.classify_section("To Do"), "open")
        self.assertEqual(
            doctor.classify_section("In Progress"), "open")
        self.assertEqual(
            doctor.classify_section("Recently assigned"), "open")

    def test_classify_section_not_done_is_open(self):
        self.assertEqual(doctor.classify_section("Not done"),
                         "open")
        self.assertEqual(doctor.classify_section("Incomplete"),
                         "open")

    def test_classify_section_unknown_and_missing(self):
        self.assertEqual(doctor.classify_section("Frobnicate"),
                         "unknown")
        self.assertEqual(doctor.classify_section(""), "missing")
        self.assertEqual(doctor.classify_section(None), "missing")

    def test_person_is_missing(self):
        self.assertTrue(doctor.person_is_missing(""))
        self.assertTrue(doctor.person_is_missing("Unassigned"))
        self.assertTrue(doctor.person_is_missing(None))
        self.assertFalse(doctor.person_is_missing("Sara Kim"))

    def test_email_is_valid(self):
        self.assertTrue(doctor.email_is_valid("sara@example.com"))
        self.assertFalse(doctor.email_is_valid("sara-at-example"))
        self.assertFalse(doctor.email_is_valid(""))
        self.assertFalse(doctor.email_is_valid(None))

    def test_parse_bool_word(self):
        self.assertTrue(doctor.parse_bool_word("true"))
        self.assertTrue(doctor.parse_bool_word("Yes"))
        self.assertFalse(doctor.parse_bool_word("false"))
        self.assertFalse(doctor.parse_bool_word("0"))
        self.assertIsNone(doctor.parse_bool_word("2026-12-20"))
        self.assertIsNone(doctor.parse_bool_word(""))

    def test_split_list_cell(self):
        self.assertEqual(doctor.split_list_cell("a, b ,c"),
                         ["a", "b", "c"])
        self.assertEqual(doctor.split_list_cell("a; b"), ["a", "b"])
        self.assertEqual(doctor.split_list_cell(""), [])
        self.assertEqual(doctor.split_list_cell(None), [])

    def test_risk_level(self):
        self.assertEqual(doctor.risk_level(20), "HIGH")
        self.assertEqual(doctor.risk_level(19), "MEDIUM")
        self.assertEqual(doctor.risk_level(6), "MEDIUM")
        self.assertEqual(doctor.risk_level(5), "LOW")
        self.assertEqual(doctor.risk_level(0), "LOW")


class TestHeaderAliases(unittest.TestCase):
    def test_clean_row_has_no_findings(self):
        tasks, findings = audit_rows([make_row()])
        self.assertEqual(len(tasks), 1)
        self.assertEqual(findings, [])

    def test_alias_headers(self):
        text = ("ID,Title,Column,Assigned To,Email,Created,"
                "Completed,Updated,Deadline,Description,Project\n"
                "1001,Fix login,In Progress,Sara Kim,"
                "sara@example.com,2026-12-10,,2026-12-20,"
                "2027-01-10,Notes here,Website\n")
        tasks, findings = audit_text(text)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["name"], "Fix login")
        self.assertEqual(findings, [])

    def test_underscore_headers(self):
        text = ("task_id,name,assignee,due_date,notes\n"
                "1001,Fix login,Sara Kim,2027-01-10,Notes\n")
        tasks, findings = audit_text(text)
        self.assertEqual(findings, [])
        self.assertEqual(tasks[0]["task_id"], "1001")

    def test_name_only_file_is_accepted(self):
        text = "Name,Assignee,Due Date,Notes\nFix login,Sara Kim,2027-01-10,Notes\n"
        tasks, findings = audit_text(text)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(findings, [])

    def test_task_id_only_file_is_accepted(self):
        text = "Task ID,Assignee\n1001,Sara Kim\n"
        tasks, findings = audit_text(text)
        self.assertEqual(len(tasks), 1)

    def test_missing_required_columns_is_fatal(self):
        with self.assertRaises(ValueError) as caught:
            audit_text("Foo,Bar\n1,2\n")
        self.assertIn("aliases tried", str(caught.exception))
        self.assertIn("task id", str(caught.exception))

    def test_empty_file_is_fatal(self):
        with self.assertRaises(ValueError):
            audit_text("")

    def test_bom_header(self):
        tasks, findings = audit_text(
            "\ufeff" + HEADER_LINE + "\n" + make_row() + "\n")
        self.assertEqual(findings, [])

    def test_extra_custom_field_columns_ignored(self):
        text = (HEADER_LINE + ",Priority,Status\n"
                + make_row() + ",High,On track\n")
        tasks, findings = audit_text(text)
        self.assertEqual(findings, [])

    def test_blank_lines_skipped(self):
        text = HEADER_LINE + "\n\n" + make_row() + "\n\n"
        tasks, findings = audit_text(text)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(findings, [])

    def test_malformed_row_reported_and_skipped(self):
        tasks, findings = audit_rows([make_row(), "1002,only"])
        self.assertEqual(len(tasks), 1)
        self.assertEqual(codes(findings), ["malformed-row"])
        self.assertEqual(findings[0].severity, "error")

    def test_absent_optional_columns_switch_checks_off(self):
        # No assignee, due, notes, or tags columns: no
        # unassigned, missing due, or low context findings.
        text = "Task ID,Name,Created At,Last Modified\n1001,Fix login,2026-12-10,2026-12-20\n"
        tasks, findings = audit_text(text)
        self.assertEqual(findings, [])


class TestParseFindings(unittest.TestCase):
    def test_empty_task_id(self):
        tasks, findings = audit_rows([make_row(task_id="")])
        self.assertIn("empty-task-id", codes(findings))
        self.assertEqual(tasks[0]["task_id"], "row 2")

    def test_duplicate_task_id(self):
        tasks, findings = audit_rows([
            make_row(), make_row(name="Another task")])
        self.assertEqual(codes(findings), ["duplicate-task-id"])

    def test_duplicate_task_id_flagged_once_per_repeat(self):
        tasks, findings = audit_rows([
            make_row(), make_row(name="Second"),
            make_row(name="Third")])
        self.assertEqual(codes(findings).count("duplicate-task-id"),
                         2)

    def test_empty_name(self):
        tasks, findings = audit_rows([make_row(name="")])
        self.assertIn("empty-name", codes(findings))

    def test_placeholder_name(self):
        tasks, findings = audit_rows([make_row(name="TBD")])
        self.assertIn("empty-name", codes(findings))

    def test_invalid_date(self):
        tasks, findings = audit_rows([make_row(due="soon")])
        self.assertIn("invalid-date", codes(findings))

    def test_invalid_completed_date_reads_as_completed(self):
        tasks, findings = audit_rows([
            make_row(completed_at="last week", section="Done",
                     due="2026-12-01")])
        self.assertIn("invalid-date", codes(findings))
        self.assertTrue(tasks[0]["is_completed"])
        self.assertNotIn("overdue-open", codes(findings))

    def test_future_created_date(self):
        tasks, findings = audit_rows([
            make_row(created="2027-01-01", modified="2027-01-02")])
        self.assertEqual(codes(findings).count("future-date"), 2)

    def test_future_due_and_start_are_plans(self):
        tasks, findings = audit_rows([
            make_row(start="2027-02-01", due="2027-03-01")])
        self.assertEqual(findings, [])

    def test_future_completed_date(self):
        tasks, findings = audit_rows([
            make_row(completed_at="2027-01-01", section="Done",
                     due="2027-02-01")])
        self.assertIn("future-date", codes(findings))

    def test_invalid_assignee_email(self):
        tasks, findings = audit_rows([make_row(email="sara-at-x")])
        self.assertEqual(codes(findings),
                         ["invalid-assignee-email"])
        self.assertEqual(findings[0].severity, "warning")


class TestCompletedFlag(unittest.TestCase):
    def test_completed_boolean_column(self):
        text = ("Task ID,Name,Completed,Assignee,Due Date,Notes\n"
                "1001,Fix login,true,Sara Kim,2026-12-01,Notes\n")
        tasks, findings = audit_text(text)
        self.assertTrue(tasks[0]["is_completed"])
        self.assertEqual(findings, [])

    def test_completed_false_is_open(self):
        text = ("Task ID,Name,Completed,Assignee,Due Date,Notes\n"
                "1001,Fix login,false,Sara Kim,2027-01-10,Notes\n")
        tasks, findings = audit_text(text)
        self.assertFalse(tasks[0]["is_completed"])
        self.assertEqual(findings, [])

    def test_is_completed_flag_column(self):
        text = (HEADER_LINE + ",Is Completed\n"
                + make_row(due="2026-12-01") + ",true\n")
        tasks, findings = audit_text(text)
        self.assertTrue(tasks[0]["is_completed"])
        self.assertNotIn("overdue-open", codes(findings))

    def test_completed_flag_mismatch(self):
        text = (HEADER_LINE + ",Is Completed\n"
                + make_row(completed_at="2026-12-20",
                           section="Done") + ",false\n")
        tasks, findings = audit_text(text)
        self.assertIn("completed-flag-mismatch", codes(findings))

    def test_completed_no_date(self):
        text = (HEADER_LINE + ",Is Completed\n"
                + make_row() + ",true\n")
        tasks, findings = audit_text(text)
        self.assertIn("completed-no-date", codes(findings))

    def test_completed_flag_true_with_date_is_clean(self):
        text = (HEADER_LINE + ",Is Completed\n"
                + make_row(completed_at="2026-12-20",
                           section="Done") + ",true\n")
        tasks, findings = audit_text(text)
        self.assertEqual(findings, [])


class TestDateChecks(unittest.TestCase):
    def test_overdue_open(self):
        tasks, findings = audit_rows([make_row(due="2026-12-10")])
        self.assertEqual(codes(findings), ["overdue-open"])
        self.assertIn("13 days overdue", findings[0].message)

    def test_due_on_audit_date_is_not_overdue(self):
        tasks, findings = audit_rows([make_row(due="2026-12-23")])
        self.assertEqual(findings, [])

    def test_overdue_one_day_wording(self):
        tasks, findings = audit_rows([make_row(due="2026-12-22")])
        self.assertIn("1 day overdue", findings[0].message)

    def test_completed_task_is_not_overdue(self):
        tasks, findings = audit_rows([
            make_row(completed_at="2026-12-20", section="Done",
                     due="2026-12-21")])
        self.assertEqual(findings, [])

    def test_completed_late(self):
        tasks, findings = audit_rows([
            make_row(completed_at="2026-12-20", section="Done",
                     due="2026-12-15")])
        self.assertEqual(codes(findings), ["completed-late"])
        self.assertIn("5 days after", findings[0].message)

    def test_completed_on_due_date_is_on_time(self):
        tasks, findings = audit_rows([
            make_row(completed_at="2026-12-15 17:30",
                     section="Done", due="2026-12-15")])
        self.assertEqual(findings, [])

    def test_completed_before_created(self):
        tasks, findings = audit_rows([
            make_row(created="2026-12-15",
                     completed_at="2026-12-10", section="Done",
                     start="")])
        self.assertIn("completed-before-created", codes(findings))

    def test_modified_before_created(self):
        tasks, findings = audit_rows([
            make_row(created="2026-12-15", modified="2026-12-10")])
        self.assertEqual(codes(findings),
                         ["modified-before-created"])

    def test_start_after_due(self):
        tasks, findings = audit_rows([
            make_row(start="2027-01-20", due="2027-01-10")])
        self.assertEqual(codes(findings), ["start-after-due"])

    def test_start_on_due_date_is_clean(self):
        tasks, findings = audit_rows([
            make_row(start="2027-01-10", due="2027-01-10")])
        self.assertEqual(findings, [])

    def test_completed_before_start(self):
        tasks, findings = audit_rows([
            make_row(start="2026-12-15",
                     completed_at="2026-12-12", section="Done")])
        self.assertIn("completed-before-start", codes(findings))

    def test_due_before_created(self):
        tasks, findings = audit_rows([
            make_row(created="2026-12-20", due="2026-12-18",
                     start="")])
        self.assertIn("due-before-created", codes(findings))
        self.assertIn("overdue-open", codes(findings))

    def test_missing_created_date(self):
        tasks, findings = audit_rows([make_row(created="")])
        self.assertEqual(codes(findings), ["missing-created-date"])


class TestOpenHygiene(unittest.TestCase):
    def test_unassigned_open(self):
        tasks, findings = audit_rows([
            make_row(assignee="", email="")])
        self.assertEqual(codes(findings), ["unassigned-open"])

    def test_unassigned_word_counts_as_nobody(self):
        tasks, findings = audit_rows([
            make_row(assignee="Unassigned", email="")])
        self.assertIn("unassigned-open", codes(findings))

    def test_completed_unassigned_is_history(self):
        tasks, findings = audit_rows([
            make_row(assignee="", email="",
                     completed_at="2026-12-20", section="Done")])
        self.assertEqual(findings, [])

    def test_missing_due_date(self):
        tasks, findings = audit_rows([make_row(due="")])
        self.assertEqual(codes(findings), ["missing-due-date"])

    def test_completed_missing_due_is_history(self):
        tasks, findings = audit_rows([
            make_row(due="", completed_at="2026-12-20",
                     section="Done")])
        self.assertEqual(findings, [])

    def test_stale_open_exactly_at_limit(self):
        tasks, findings = audit_rows([
            make_row(modified="2026-11-23")])
        self.assertIn("stale-open", codes(findings))

    def test_stale_open_one_day_inside_limit(self):
        tasks, findings = audit_rows([
            make_row(modified="2026-11-24")])
        self.assertNotIn("stale-open", codes(findings))

    def test_stale_days_option(self):
        tasks, findings = audit_rows(
            [make_row(modified="2026-12-10")], stale_days=7)
        self.assertIn("stale-open", codes(findings))

    def test_stale_falls_back_to_created(self):
        tasks, findings = audit_rows([
            make_row(created="2026-11-01", modified="")])
        self.assertIn("stale-open", codes(findings))

    def test_completed_task_is_not_stale(self):
        tasks, findings = audit_rows([
            make_row(created="2026-10-01", modified="2026-10-05",
                     completed_at="2026-10-06", section="Done",
                     due="2026-10-10", start="")])
        self.assertEqual(findings, [])

    def test_very_old_open(self):
        tasks, findings = audit_rows([
            make_row(created="2026-09-01", start="")])
        self.assertIn("very-old-open", codes(findings))
        self.assertNotIn("stale-open", codes(findings))

    def test_very_old_boundary(self):
        # 2026-09-24 is exactly 90 days before 2026-12-23.
        tasks, findings = audit_rows([
            make_row(created="2026-09-24", start="")])
        self.assertIn("very-old-open", codes(findings))
        tasks, findings = audit_rows([
            make_row(created="2026-09-25", start="")])
        self.assertNotIn("very-old-open", codes(findings))

    def test_low_context(self):
        tasks, findings = audit_rows([
            make_row(notes="", tags="")])
        self.assertEqual(codes(findings), ["low-context"])

    def test_notes_alone_is_enough_context(self):
        tasks, findings = audit_rows([make_row(tags="")])
        self.assertEqual(findings, [])

    def test_tags_alone_is_enough_context(self):
        tasks, findings = audit_rows([make_row(notes="")])
        self.assertEqual(findings, [])

    def test_completed_low_context_is_history(self):
        tasks, findings = audit_rows([
            make_row(notes="", tags="",
                     completed_at="2026-12-20", section="Done")])
        self.assertEqual(findings, [])


class TestAssigneeEmail(unittest.TestCase):
    def test_assignee_no_email(self):
        tasks, findings = audit_rows([make_row(email="")])
        self.assertEqual(codes(findings), ["assignee-no-email"])

    def test_email_no_assignee(self):
        tasks, findings = audit_rows([
            make_row(assignee="", email="ghost@example.com")])
        self.assertIn("email-no-assignee", codes(findings))
        self.assertIn("unassigned-open", codes(findings))

    def test_both_present_is_clean(self):
        tasks, findings = audit_rows([make_row()])
        self.assertEqual(findings, [])

    def test_both_blank_only_unassigned(self):
        tasks, findings = audit_rows([
            make_row(assignee="", email="")])
        self.assertEqual(codes(findings), ["unassigned-open"])


class TestSectionChecks(unittest.TestCase):
    def test_done_section_open(self):
        tasks, findings = audit_rows([make_row(section="Done")])
        self.assertEqual(codes(findings), ["done-section-open"])

    def test_completed_in_open_section(self):
        tasks, findings = audit_rows([
            make_row(completed_at="2026-12-20",
                     section="In Progress")])
        self.assertEqual(codes(findings),
                         ["completed-in-open-section"])

    def test_unknown_section_is_skipped(self):
        tasks, findings = audit_rows([
            make_row(section="Frobnicate")])
        self.assertEqual(findings, [])

    def test_blank_section_is_skipped(self):
        tasks, findings = audit_rows([make_row(section="")])
        self.assertEqual(findings, [])


class TestParentAndDependencies(unittest.TestCase):
    def test_orphaned_subtask(self):
        tasks, findings = audit_rows([
            make_row(parent="Ghost parent")])
        self.assertEqual(codes(findings), ["orphaned-subtask"])

    def test_subtask_with_open_parent_is_clean(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", name="Parent task"),
            make_row(task_id="1002", name="Child task",
                     parent="Parent task")])
        self.assertEqual(findings, [])

    def test_parent_matched_by_task_id(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", name="Parent task"),
            make_row(task_id="1002", name="Child task",
                     parent="1001")])
        self.assertEqual(findings, [])

    def test_parent_completed_subtask_open(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", name="Parent task",
                     completed_at="2026-12-20", section="Done"),
            make_row(task_id="1002", name="Child task",
                     parent="Parent task")])
        self.assertEqual(codes(findings),
                         ["parent-completed-subtask-open"])

    def test_completed_subtask_of_completed_parent_is_clean(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", name="Parent task",
                     completed_at="2026-12-20", section="Done"),
            make_row(task_id="1002", name="Child task",
                     parent="Parent task",
                     completed_at="2026-12-19", section="Done")])
        self.assertEqual(findings, [])

    def test_self_parent(self):
        tasks, findings = audit_rows([
            make_row(name="Loop task", parent="Loop task")])
        self.assertEqual(codes(findings), ["self-parent"])

    def test_blocked_by_missing(self):
        tasks, findings = audit_rows([
            make_row(blocked_by="Imaginary task")])
        self.assertEqual(codes(findings), ["blocked-by-missing"])

    def test_blocked_by_completed(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", name="Blocker task",
                     completed_at="2026-12-20", section="Done"),
            make_row(task_id="1002", name="Waiting task",
                     blocked_by="Blocker task")])
        self.assertEqual(codes(findings), ["blocked-by-completed"])

    def test_blocked_by_open_task_is_clean(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", name="Blocker task"),
            make_row(task_id="1002", name="Waiting task",
                     blocked_by="Blocker task")])
        self.assertEqual(findings, [])

    def test_blocked_by_multiple_references(self):
        tasks, findings = audit_rows([
            make_row(blocked_by="Ghost one, Ghost two")])
        self.assertEqual(codes(findings).count("blocked-by-missing"),
                         2)

    def test_self_blocked(self):
        tasks, findings = audit_rows([
            make_row(name="Loop task", blocked_by="Loop task")])
        self.assertEqual(codes(findings), ["self-blocked"])

    def test_blocking_missing(self):
        tasks, findings = audit_rows([
            make_row(blocking="Phantom task")])
        self.assertEqual(codes(findings), ["blocking-missing"])

    def test_blocking_existing_task_is_clean(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", name="First task",
                     blocking="Second task"),
            make_row(task_id="1002", name="Second task")])
        self.assertEqual(findings, [])


class TestDuplicateNames(unittest.TestCase):
    def test_duplicate_name_same_project_and_section(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001"),
            make_row(task_id="1002")])
        self.assertEqual(codes(findings), ["duplicate-name-open"])
        self.assertEqual(findings[0].task, "1002")

    def test_duplicate_name_different_section_is_clean(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", section="To Do"),
            make_row(task_id="1002", section="In Progress")])
        self.assertEqual(findings, [])

    def test_duplicate_name_different_project_is_clean(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", projects="Website Relaunch"),
            make_row(task_id="1002", projects="Mobile App")])
        self.assertEqual(findings, [])

    def test_duplicate_name_case_and_punctuation_folded(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", name="Fix login redirect"),
            make_row(task_id="1002", name="FIX LOGIN REDIRECT!")])
        self.assertIn("duplicate-name-open", codes(findings))

    def test_completed_duplicate_is_history(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001", completed_at="2026-12-20",
                     section="Done"),
            make_row(task_id="1002")])
        self.assertEqual(findings, [])

    def test_third_duplicate_flagged_against_first(self):
        tasks, findings = audit_rows([
            make_row(task_id="1001"), make_row(task_id="1002"),
            make_row(task_id="1003")])
        self.assertEqual(codes(findings).count("duplicate-name-open"),
                         2)


class TestOverdueConcentration(unittest.TestCase):
    def overdue_row(self, task_id, assignee, email):
        return make_row(task_id=task_id, name="Task %s" % task_id,
                        assignee=assignee, email=email,
                        due="2026-12-10")

    def test_concentration_fires(self):
        rows = [self.overdue_row("1001", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1002", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1003", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1004", "Sara Kim",
                                 "sara@example.com")]
        tasks, findings = audit_rows(rows)
        self.assertIn("overdue-concentration", codes(findings))

    def test_concentration_needs_four_overdue(self):
        rows = [self.overdue_row("1001", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1002", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1003", "Ana Ruiz",
                                 "ana@example.com")]
        tasks, findings = audit_rows(rows)
        self.assertNotIn("overdue-concentration", codes(findings))

    def test_concentration_needs_more_than_half(self):
        rows = [self.overdue_row("1001", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1002", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1003", "Sara Kim",
                                 "sara@example.com"),
                self.overdue_row("1004", "Tom Reed",
                                 "tom@example.com")]
        tasks, findings = audit_rows(rows)
        self.assertNotIn("overdue-concentration", codes(findings))

    def test_concentration_counts_unassigned_in_total(self):
        rows = [self.overdue_row("1001", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1002", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1003", "Ana Ruiz",
                                 "ana@example.com"),
                self.overdue_row("1004", "", ""),
                self.overdue_row("1005", "", ""),
                self.overdue_row("1006", "", "")]
        tasks, findings = audit_rows(rows)
        self.assertNotIn("overdue-concentration", codes(findings))


class TestSummary(unittest.TestCase):
    def summarize_rows(self, rows, **opt_overrides):
        opts = doctor.default_opts()
        opts.update(opt_overrides)
        tasks, findings = audit_rows(rows, **opt_overrides)
        return doctor.summarize(tasks, findings, AS_OF, opts)

    def test_health_score_clean(self):
        summary = self.summarize_rows([make_row()])
        self.assertEqual(summary["health_score"], 100)

    def test_health_score_formula(self):
        # 2 tasks, 1 error: 100 - 100 // 2 = 50.
        summary = self.summarize_rows([
            make_row(task_id="1001", due="2026-12-10"),
            make_row(task_id="1002", name="Other task")])
        self.assertEqual(summary["errors"], 1)
        self.assertEqual(summary["health_score"], 50)

    def test_health_score_floored_at_zero(self):
        summary = self.summarize_rows([
            make_row(due="2026-12-10", assignee="", email="",
                     notes="", tags="")])
        self.assertEqual(summary["health_score"], 0)

    def test_open_completed_counts(self):
        summary = self.summarize_rows([
            make_row(task_id="1001"),
            make_row(task_id="1002", name="Done task",
                     completed_at="2026-12-20", section="Done")])
        self.assertEqual(summary["open_tasks"], 1)
        self.assertEqual(summary["completed_tasks"], 1)

    def test_by_section_and_project(self):
        summary = self.summarize_rows([
            make_row(task_id="1001", projects="Website, Mobile"),
            make_row(task_id="1002", name="Other task",
                     section="To Do", projects="")])
        self.assertEqual(summary["by_section"]["In Progress"], 1)
        self.assertEqual(summary["by_project"]["Website"], 1)
        self.assertEqual(summary["by_project"]["Mobile"], 1)
        self.assertEqual(summary["by_project"]["(no project)"], 1)

    def test_by_assignee_overdue_counts(self):
        summary = self.summarize_rows([
            make_row(task_id="1001", due="2026-12-10"),
            make_row(task_id="1002", name="Other task")])
        entry = summary["by_assignee"][0]
        self.assertEqual(entry["assignee"], "Sara Kim")
        self.assertEqual(entry["open"], 2)
        self.assertEqual(entry["overdue"], 1)

    def test_busiest_assignee_skips_unassigned(self):
        summary = self.summarize_rows([
            make_row(task_id="1001", assignee="", email=""),
            make_row(task_id="1002", name="Second",
                     assignee="", email=""),
            make_row(task_id="1003", name="Third")])
        self.assertEqual(
            summary["busiest_assignee"]["assignee"], "Sara Kim")

    def test_overdue_aging_buckets(self):
        rows = [make_row(task_id="1001", name="A",
                         due="2026-12-20"),
                make_row(task_id="1002", name="B",
                         due="2026-12-01"),
                make_row(task_id="1003", name="C",
                         due="2026-10-01", created="2026-09-15",
                         start=""),
                make_row(task_id="1004", name="D",
                         due="2026-06-01", created="2026-05-15",
                         start="")]
        summary = self.summarize_rows(rows)
        self.assertEqual(summary["overdue_aging"]["1-7 days"], 1)
        self.assertEqual(summary["overdue_aging"]["8-30 days"], 1)
        self.assertEqual(summary["overdue_aging"]["31-90 days"], 1)
        self.assertEqual(
            summary["overdue_aging"]["over 90 days"], 1)

    def test_median_cycle_time(self):
        rows = [make_row(task_id="1001", name="A",
                         created="2026-12-01", start="",
                         completed_at="2026-12-11",
                         section="Done", due="2026-12-15"),
                make_row(task_id="1002", name="B",
                         created="2026-12-01", start="",
                         completed_at="2026-12-21",
                         section="Done", due="2026-12-22")]
        summary = self.summarize_rows(rows)
        self.assertEqual(summary["median_cycle_days"], 15)

    def test_median_cycle_none_without_completed(self):
        summary = self.summarize_rows([make_row()])
        self.assertIsNone(summary["median_cycle_days"])

    def test_per_task_riskiest_first(self):
        summary = self.summarize_rows([
            make_row(task_id="1001", name="Clean task"),
            make_row(task_id="1002", name="Bad task",
                     due="2026-12-10", assignee="", email="")])
        self.assertEqual(summary["per_task"][0]["task"], "1002")
        self.assertEqual(summary["per_task"][0]["score"], 13)
        self.assertEqual(summary["per_task"][0]["risk"], "MEDIUM")

    def test_findings_by_code(self):
        summary = self.summarize_rows([
            make_row(task_id="1001", due="2026-12-10"),
            make_row(task_id="1002", name="Other",
                     due="2026-12-11")])
        self.assertEqual(
            summary["findings_by_code"]["overdue-open"], 2)


class TestRendering(unittest.TestCase):
    def render(self, rows, **opt_overrides):
        opts = doctor.default_opts()
        opts.update(opt_overrides)
        tasks, findings = audit_rows(rows, **opt_overrides)
        summary = doctor.summarize(tasks, findings, AS_OF, opts)
        return summary, findings, opts

    def test_render_text_clean(self):
        summary, findings, opts = self.render([make_row()])
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertIn("asana-task-doctor 1.0.0", text)
        self.assertIn("Health score: 100/100", text)
        self.assertIn("No findings. This export is clean.", text)

    def test_render_text_findings_grouped(self):
        summary, findings, opts = self.render([
            make_row(due="2026-12-10")])
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertIn("[ERROR] overdue-open x1", text)
        self.assertIn("Findings by code:", text)
        self.assertIn("Overdue aging:", text)

    def test_render_text_max_examples(self):
        rows = [make_row(task_id=str(1000 + i),
                         name="Task %d" % i, due="2026-12-10")
                for i in range(7)]
        summary, findings, opts = self.render(rows)
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertIn("... and 2 more (use --verbose)", text)

    def test_render_text_verbose_shows_all(self):
        rows = [make_row(task_id=str(1000 + i),
                         name="Task %d" % i, due="2026-12-10")
                for i in range(7)]
        summary, findings, opts = self.render(rows, verbose=True)
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertNotIn("more (use --verbose)", text)

    def test_render_json(self):
        summary, findings, opts = self.render([
            make_row(due="2026-12-10")])
        report = json.loads(
            doctor.render_json(summary, findings, AS_OF))
        self.assertEqual(report["tool"], "asana-task-doctor")
        self.assertEqual(report["summary"]["errors"], 1)
        self.assertEqual(report["findings"][0]["code"],
                         "overdue-open")
        self.assertEqual(report["findings"][0]["task"], "1001")

    def test_render_csv(self):
        summary, findings, opts = self.render([
            make_row(due="2026-12-10")])
        text = doctor.render_csv(findings)
        lines = text.strip().split("\n")
        self.assertEqual(lines[0], "task,code,severity,message")
        self.assertIn("overdue-open", lines[1])


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = doctor.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def write_temp(self, text):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_cli_clean_exit_zero(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli([path, "--as-of", "2026-12-23"])
        self.assertEqual(code, 0)
        self.assertIn("Health score: 100/100", out)

    def test_cli_error_exit_one(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(due="2026-12-10") + "\n")
        code, out, err = self.run_cli([path, "--as-of", "2026-12-23"])
        self.assertEqual(code, 1)

    def test_cli_warning_exit_zero_by_default(self):
        path = self.write_temp(
            HEADER_LINE + "\n"
            + make_row(assignee="", email="") + "\n")
        code, out, err = self.run_cli([path, "--as-of", "2026-12-23"])
        self.assertEqual(code, 0)

    def test_cli_strict_fails_on_warnings(self):
        path = self.write_temp(
            HEADER_LINE + "\n"
            + make_row(assignee="", email="") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-23", "--strict"])
        self.assertEqual(code, 1)

    def test_cli_fail_on_never(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(due="2026-12-10") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-23", "--fail-on", "never"])
        self.assertEqual(code, 0)

    def test_cli_fail_on_warning(self):
        path = self.write_temp(
            HEADER_LINE + "\n"
            + make_row(assignee="", email="") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-23",
             "--fail-on", "warning"])
        self.assertEqual(code, 1)

    def test_cli_check_flag(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(due="2026-12-10") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-23", "--check"])
        self.assertEqual(code, 1)

    def test_cli_json_flag(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-23", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["tool"],
                         "asana-task-doctor")

    def test_cli_format_csv(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(due="2026-12-10") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-23", "--format", "csv"])
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("task,code,severity"))

    def test_cli_missing_file_exit_two(self):
        code, out, err = self.run_cli(["/no/such/file.csv"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_cli_bad_as_of_exit_two(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli([path, "--as-of", "whenever"])
        self.assertEqual(code, 2)

    def test_cli_negative_stale_days_exit_two(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli([path, "--stale-days", "-1"])
        self.assertEqual(code, 2)

    def test_cli_negative_max_examples_exit_two(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli([path, "--max-examples", "-1"])
        self.assertEqual(code, 2)

    def test_cli_not_asana_export_exit_two(self):
        path = self.write_temp("Foo,Bar\n1,2\n")
        code, out, err = self.run_cli([path])
        self.assertEqual(code, 2)
        self.assertIn("does not look like an Asana", err)

    def test_cli_out_file(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        out_path = path + ".out"
        self.addCleanup(
            lambda: os.path.exists(out_path) and os.unlink(out_path))
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-23", "--out", out_path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        with open(out_path) as handle:
            self.assertIn("Health score: 100/100", handle.read())

    def test_cli_stale_days_flag(self):
        path = self.write_temp(
            HEADER_LINE + "\n"
            + make_row(modified="2026-12-10") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-23", "--stale-days", "7"])
        self.assertIn("stale-open", out)


class TestExamples(unittest.TestCase):
    def run_example(self, name, *extra):
        path = os.path.join(EXAMPLES, name)
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = doctor.main(
                [path, "--as-of", "2026-12-23"] + list(extra))
        return code, stdout.getvalue()

    def test_clean_example(self):
        code, out = self.run_example("clean.csv")
        self.assertEqual(code, 0)
        self.assertIn("Tasks: 10", out)
        self.assertIn("Health score: 100/100", out)
        self.assertIn("Errors: 0  Warnings: 0", out)

    def test_warnings_only_example(self):
        code, out = self.run_example("warnings-only.csv")
        self.assertEqual(code, 0)
        self.assertIn("Tasks: 12", out)
        self.assertIn("Health score: 75/100", out)
        self.assertIn("Errors: 0  Warnings: 15", out)

    def test_warnings_only_strict(self):
        code, out = self.run_example("warnings-only.csv", "--strict")
        self.assertEqual(code, 1)

    def test_sample_example(self):
        code, out = self.run_example("sample.csv")
        self.assertEqual(code, 1)
        self.assertIn("Tasks: 32", out)
        self.assertIn("Health score: 26/100", out)
        self.assertIn("Errors: 20  Warnings: 19", out)

    def test_sample_json_summary(self):
        code, out = self.run_example("sample.csv", "--json")
        report = json.loads(out)
        summary = report["summary"]
        self.assertEqual(summary["overdue_tasks"], 6)
        self.assertEqual(summary["unassigned_open"], 2)
        self.assertEqual(summary["median_cycle_days"], 10)
        self.assertEqual(
            summary["busiest_assignee"]["assignee"], "Ana Ruiz")


if __name__ == "__main__":
    unittest.main()
