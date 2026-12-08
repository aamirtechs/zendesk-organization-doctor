"""Tests for zendesk-organization-doctor."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import zendesk_organization_doctor as doctor

AS_OF = datetime(2026, 12, 6, tzinfo=timezone.utc)

HEADER = ("org_id,org_name,domain,external_id,user_count,"
          "ticket_count,group,notes,tags,created_at,"
          "updated_at,last_ticket_date")

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples")


def row(**overrides):
    """Build one CSV row with defaults, overridden as given."""
    values = {
        "org_id": "O-1",
        "org_name": "Test org",
        "domain": "test-org.com",
        "external_id": "EXT-1",
        "user_count": "2",
        "ticket_count": "5",
        "group": "SMB",
        "notes": "A test org",
        "tags": "test",
        "created_at": "2026-01-10",
        "updated_at": "2026-12-01",
        "last_ticket_date": "2026-12-05",
    }
    values.update(overrides)
    fields = HEADER.split(",")
    return ",".join(values[field] for field in fields)


def make_csv(rows):
    """Build CSV text from a list of row strings."""
    return HEADER + "\n" + "\n".join(rows) + "\n"


def run_csv(text, **kwargs):
    """Parse and audit CSV text, returning (orgs, findings)."""
    orgs, findings = doctor.parse_csv_text(text, AS_OF)
    findings = findings + doctor.audit(orgs, AS_OF, **kwargs)
    return orgs, findings


def user(user_id, email, org_id, line=2):
    """Build one parsed user dict for audit()."""
    return {"id": user_id, "email": email, "org_id": org_id,
            "domain": doctor.email_domain(email), "line": line}


def checks(findings, check):
    """Return the findings with one check name."""
    return [item for item in findings if item.check == check]


def has_check(findings, check):
    """Return True when a finding with the check name exists."""
    return any(item.check == check for item in findings)


class TestParseHelpers(unittest.TestCase):
    def test_parse_timestamp_iso(self):
        parsed = doctor.parse_timestamp("2026-12-05")
        self.assertEqual(parsed, datetime(2026, 12, 5,
                                          tzinfo=timezone.utc))

    def test_parse_timestamp_zulu(self):
        parsed = doctor.parse_timestamp("2026-12-05T09:30:00Z")
        self.assertEqual(parsed, datetime(2026, 12, 5, 9, 30,
                                          tzinfo=timezone.utc))

    def test_parse_timestamp_datetime(self):
        parsed = doctor.parse_timestamp("2026-12-05 09:30:00")
        self.assertEqual(parsed, datetime(2026, 12, 5, 9, 30,
                                          tzinfo=timezone.utc))

    def test_parse_timestamp_day_month(self):
        parsed = doctor.parse_timestamp("05/12/2026")
        self.assertEqual(parsed, datetime(2026, 12, 5,
                                          tzinfo=timezone.utc))

    def test_parse_timestamp_invalid(self):
        self.assertIsNone(doctor.parse_timestamp("not a date"))

    def test_parse_timestamp_empty(self):
        self.assertIsNone(doctor.parse_timestamp(""))
        self.assertIsNone(doctor.parse_timestamp(None))

    def test_parse_count_valid(self):
        self.assertEqual(doctor.parse_count("1,234"), (1234, True))

    def test_parse_count_empty(self):
        self.assertEqual(doctor.parse_count(""), (None, True))

    def test_parse_count_negative(self):
        self.assertEqual(doctor.parse_count("-5"), (None, False))

    def test_parse_count_text(self):
        self.assertEqual(doctor.parse_count("abc"), (None, False))

    def test_parse_semicolon_list(self):
        self.assertEqual(
            doctor.parse_semicolon_list("vip; enterprise"),
            ["vip", "enterprise"])
        self.assertEqual(doctor.parse_semicolon_list(""), [])
        self.assertEqual(doctor.parse_semicolon_list(None), [])
        self.assertEqual(
            doctor.parse_semicolon_list("vip;;enterprise"),
            ["vip", "enterprise"])

    def test_normalize_org_name(self):
        self.assertEqual(doctor.normalize_org_name("Acme Corp"),
                         "acmecorp")
        self.assertEqual(doctor.normalize_org_name("acme-corp"),
                         "acmecorp")
        self.assertEqual(doctor.normalize_org_name("ACME_CORP"),
                         "acmecorp")
        self.assertEqual(doctor.normalize_org_name("Acme.Corp"),
                         "acmecorp")
        self.assertEqual(doctor.normalize_org_name("Billing"),
                         "billing")
        self.assertEqual(doctor.normalize_org_name(""),
                         "")

    def test_normalize_domain(self):
        self.assertEqual(doctor.normalize_domain("Acme.COM"),
                         "acme.com")
        self.assertEqual(doctor.normalize_domain("www.acme.com"),
                         "acme.com")
        self.assertEqual(doctor.normalize_domain("acme.com."),
                         "acme.com")
        self.assertEqual(doctor.normalize_domain(""), "")
        self.assertEqual(doctor.normalize_domain(None), "")

    def test_parse_domains(self):
        self.assertEqual(
            doctor.parse_domains("acme.com; acme.net"),
            ["acme.com", "acme.net"])
        self.assertEqual(doctor.parse_domains(""), [])
        self.assertEqual(doctor.parse_domains(None), [])
        self.assertEqual(
            doctor.parse_domains("WWW.Acme.COM"),
            ["acme.com"])

    def test_email_domain(self):
        self.assertEqual(
            doctor.email_domain("maya@Acme.COM"), "acme.com")
        self.assertEqual(
            doctor.email_domain("maya@www.acme.com"),
            "acme.com")
        self.assertIsNone(doctor.email_domain("bad-email"))
        self.assertIsNone(doctor.email_domain("maya@"))
        self.assertIsNone(doctor.email_domain("@acme.com"))
        self.assertIsNone(doctor.email_domain(""))
        self.assertIsNone(doctor.email_domain(None))


class TestHeaderAndBadData(unittest.TestCase):
    def test_header_aliases(self):
        text = ("id,name,domains,externalid,users,tickets,"
                "org_group,note,tag,created,updated,"
                "last_ticket\n"
                "O-1,Test org,test-org.com,EXT-1,2,5,SMB,"
                "A test org,test,2026-01-10,2026-12-01,"
                "2026-12-05\n")
        orgs, findings = run_csv(text)
        self.assertEqual(len(orgs), 1)
        self.assertEqual(orgs[0]["id"], "O-1")
        self.assertEqual(orgs[0]["name"], "Test org")
        self.assertEqual(orgs[0]["domains"], ["test-org.com"])
        self.assertEqual(orgs[0]["external_id"], "EXT-1")
        self.assertEqual(orgs[0]["user_count"], 2)
        self.assertEqual(orgs[0]["ticket_count"], 5)
        self.assertEqual(orgs[0]["group"], "SMB")
        self.assertEqual(orgs[0]["notes"], "A test org")
        self.assertEqual(orgs[0]["tags"], ["test"])
        self.assertEqual(findings, [])

    def test_bom_header(self):
        text = "\ufeff" + make_csv([row()])
        orgs, findings = run_csv(text)
        self.assertEqual(len(orgs), 1)
        self.assertEqual(findings, [])

    def test_missing_id_column(self):
        text = "org_name,domain\nTest org,test-org.com\n"
        with self.assertRaises(ValueError):
            doctor.parse_csv_text(text, AS_OF)

    def test_empty_file(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("", AS_OF)

    def test_extra_columns_ignored(self):
        text = HEADER + ",extra_column\n" + row() + ",ignored\n"
        orgs, findings = run_csv(text)
        self.assertEqual(len(orgs), 1)
        self.assertEqual(findings, [])

    def test_duplicate_org_id(self):
        text = make_csv([row(),
                         row(org_id="O-1",
                             org_name="Second org")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            len(checks(findings, "duplicate-organization-id")),
            1)
        self.assertEqual(len(_orgs), 2)

    def test_malformed_row(self):
        text = HEADER + "\n" + row() + "\nO-2,Short row\n"
        orgs, findings = run_csv(text)
        self.assertEqual(len(orgs), 1)
        bad = checks(findings, "malformed-row")
        self.assertEqual(len(bad), 1)
        self.assertIn("2 fields", bad[0].message)

    def test_empty_name(self):
        text = make_csv([row(org_name="")])
        orgs, findings = run_csv(text)
        self.assertEqual(orgs, [])
        self.assertEqual(len(checks(findings, "empty-name")), 1)

    def test_invalid_timestamp(self):
        text = make_csv([row(last_ticket_date="not a date")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "invalid-timestamp")
        self.assertEqual(len(bad), 1)
        self.assertIn("last_ticket_date", bad[0].message)

    def test_invalid_created_timestamp(self):
        text = make_csv([row(created_at="yesterday")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "invalid-timestamp")
        self.assertEqual(len(bad), 1)
        self.assertIn("created_at", bad[0].message)

    def test_future_timestamp(self):
        text = make_csv([row(last_ticket_date="2027-01-15")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "future-timestamp")
        self.assertEqual(len(bad), 1)
        self.assertIn("2027-01-15", bad[0].message)

    def test_future_updated_timestamp(self):
        text = make_csv([row(updated_at="2027-02-01")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            len(checks(findings, "future-timestamp")), 1)

    def test_invalid_count_users(self):
        text = make_csv([row(user_count="abc")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "invalid-count")
        self.assertEqual(len(bad), 1)
        self.assertIn("user_count", bad[0].message)

    def test_invalid_count_tickets(self):
        text = make_csv([row(ticket_count="-3")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "invalid-count")
        self.assertEqual(len(bad), 1)
        self.assertIn("ticket_count", bad[0].message)

    def test_blank_line_skipped(self):
        text = HEADER + "\n" + row() + "\n\n"
        orgs, findings = run_csv(text)
        self.assertEqual(len(orgs), 1)
        self.assertEqual(findings, [])


class TestZeroCounts(unittest.TestCase):
    def test_zero_users(self):
        text = make_csv([row(user_count="0", ticket_count="0",
                             last_ticket_date="2026-12-05")])
        _orgs, findings = run_csv(text)
        self.assertEqual(len(checks(findings, "zero-users")), 1)
        self.assertEqual(len(checks(findings, "zero-tickets")), 1)

    def test_one_user_passes(self):
        text = make_csv([row(user_count="1")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "zero-users"), [])

    def test_zero_tickets(self):
        text = make_csv([row(ticket_count="0",
                             last_ticket_date="2026-12-05")])
        _orgs, findings = run_csv(text)
        self.assertEqual(len(checks(findings, "zero-tickets")), 1)
        self.assertEqual(checks(findings, "zero-users"), [])

    def test_one_ticket_passes(self):
        text = make_csv([row(ticket_count="1")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "zero-tickets"), [])

    def test_zero_tickets_with_old_last_ticket_is_not_idle(self):
        text = make_csv([row(ticket_count="0",
                             last_ticket_date="2026-01-01")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "idle-organization"),
                         [])


class TestIdleAndStale(unittest.TestCase):
    def test_idle_boundary_exactly_180_passes(self):
        text = make_csv([row(last_ticket_date="2026-06-09")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "idle-organization"),
                         [])

    def test_idle_boundary_181_warns(self):
        text = make_csv([row(last_ticket_date="2026-06-08")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            len(checks(findings, "idle-organization")), 1)

    def test_idle_days_option(self):
        text = make_csv([row(last_ticket_date="2026-11-20")])
        _orgs, findings = run_csv(text, idle_days=30)
        self.assertEqual(checks(findings, "idle-organization"),
                         [])
        _orgs, findings = run_csv(text, idle_days=10)
        self.assertEqual(
            len(checks(findings, "idle-organization")), 1)

    def test_never_ticketed_blank_date(self):
        text = make_csv([row(last_ticket_date="")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            len(checks(findings, "never-ticketed")), 1)
        self.assertEqual(checks(findings, "idle-organization"),
                         [])

    def test_never_ticketed_invalid_date_is_not_never(self):
        text = make_csv([row(last_ticket_date="not a date")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "never-ticketed"), [])

    def test_never_ticketed_skipped_without_column(self):
        header = ("org_id,org_name,domain,external_id,"
                  "user_count,ticket_count,group,notes,tags,"
                  "created_at,updated_at")
        text = (header + "\n"
                "O-1,Test org,test-org.com,EXT-1,2,5,SMB,"
                "A test org,test,2026-01-10,2026-12-01\n")
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "never-ticketed"), [])

    def test_never_ticketed_skipped_for_zero_user_org(self):
        text = make_csv([row(user_count="0", ticket_count="0",
                             last_ticket_date="")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "never-ticketed"), [])

    def test_stale_boundary_exactly_365_passes(self):
        text = make_csv([row(updated_at="2025-12-06")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "stale-organization"),
                         [])

    def test_stale_boundary_366_warns(self):
        text = make_csv([row(updated_at="2025-12-05")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            len(checks(findings, "stale-organization")), 1)

    def test_stale_days_option(self):
        text = make_csv([row(updated_at="2026-06-01")])
        _orgs, findings = run_csv(text, stale_days=30)
        self.assertEqual(
            len(checks(findings, "stale-organization")), 1)
        _orgs, findings = run_csv(text, stale_days=365)
        self.assertEqual(checks(findings, "stale-organization"),
                         [])

    def test_stale_skipped_without_updated_date(self):
        text = make_csv([row(updated_at="")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "stale-organization"),
                         [])


class TestDuplicatesAndDomains(unittest.TestCase):
    def test_duplicate_name_case_variant(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="TEST ORG")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "duplicate-organization-name")
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].org, "O-2")
        self.assertIn("O-1", bad[0].message)

    def test_duplicate_name_separator_variant(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="test-org")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            len(checks(findings, "duplicate-organization-name")),
            1)

    def test_duplicate_name_underscore_and_dot_variant(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="Test_Org"),
                         row(org_id="O-3", org_name="Test.Org")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            len(checks(findings, "duplicate-organization-name")),
            2)

    def test_distinct_names_pass(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="Billing")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            checks(findings, "duplicate-organization-name"), [])

    def test_duplicate_domain(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="Other org",
                             domain="test-org.com",
                             external_id="EXT-2")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "duplicate-domain")
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].org, "O-2")
        self.assertIn("O-1", bad[0].message)

    def test_duplicate_domain_case_and_www_variant(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="Other org",
                             domain="WWW.Test-Org.COM",
                             external_id="EXT-2")])
        _orgs, findings = run_csv(text)
        self.assertEqual(len(checks(findings, "duplicate-domain")),
                         1)

    def test_distinct_domains_pass(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="Other org",
                             domain="other.com",
                             external_id="EXT-2")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "duplicate-domain"), [])

    def test_no_domain_warns(self):
        text = make_csv([row(domain="")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "no-domain")
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].severity, "warning")

    def test_no_domain_skipped_for_zero_user_org(self):
        text = make_csv([row(domain="", user_count="0",
                             ticket_count="0")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "no-domain"), [])

    def test_no_external_id_warns(self):
        text = make_csv([row(external_id="")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "no-external-id")
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].severity, "warning")

    def test_no_external_id_skipped_without_column(self):
        header = ("org_id,org_name,domain,user_count,"
                  "ticket_count,group,notes,tags,created_at,"
                  "updated_at,last_ticket_date")
        text = (header + "\n"
                "O-1,Test org,test-org.com,2,5,SMB,A test org,"
                "test,2026-01-10,2026-12-01,2026-12-05\n")
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "no-external-id"), [])

    def test_duplicate_external_id(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="Other org",
                             domain="other.com",
                             external_id="EXT-1")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "duplicate-external-id")
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].org, "O-2")
        self.assertIn("O-1", bad[0].message)

    def test_blank_external_ids_do_not_duplicate(self):
        text = make_csv([row(external_id=""),
                         row(org_id="O-2", org_name="Other org",
                             domain="other.com",
                             external_id="")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            checks(findings, "duplicate-external-id"), [])


class TestNotesTagsGroupAndCeiling(unittest.TestCase):
    def test_no_notes_and_tags(self):
        text = make_csv([row(notes="", tags="")])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            len(checks(findings, "no-notes-and-tags")), 1)

    def test_notes_only_passes(self):
        text = make_csv([row(tags="")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "no-notes-and-tags"),
                         [])

    def test_tags_only_passes(self):
        text = make_csv([row(notes="")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "no-notes-and-tags"),
                         [])

    def test_no_group(self):
        text = make_csv([row(group="")])
        _orgs, findings = run_csv(text)
        self.assertEqual(len(checks(findings, "no-group")), 1)

    def test_no_group_skipped_without_column(self):
        header = ("org_id,org_name,domain,external_id,"
                  "user_count,ticket_count,notes,tags,"
                  "created_at,updated_at,last_ticket_date")
        text = (header + "\n"
                "O-1,Test org,test-org.com,EXT-1,2,5,"
                "A test org,test,2026-01-10,2026-12-01,"
                "2026-12-05\n")
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "no-group"), [])

    def test_merge_ceiling_tickets_exactly_10000_passes(self):
        text = make_csv([row(ticket_count="10000")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "merge-ceiling"), [])

    def test_merge_ceiling_tickets_10001_warns(self):
        text = make_csv([row(ticket_count="10001")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "merge-ceiling")
        self.assertEqual(len(bad), 1)
        self.assertIn("10001 tickets", bad[0].message)

    def test_merge_ceiling_users_exactly_10000_passes(self):
        text = make_csv([row(user_count="10000")])
        _orgs, findings = run_csv(text)
        self.assertEqual(checks(findings, "merge-ceiling"), [])

    def test_merge_ceiling_users_10001_warns(self):
        text = make_csv([row(user_count="10001")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "merge-ceiling")
        self.assertEqual(len(bad), 1)
        self.assertIn("10001 users", bad[0].message)

    def test_merge_ceiling_both_limits_one_finding(self):
        text = make_csv([row(user_count="10001",
                             ticket_count="10001")])
        _orgs, findings = run_csv(text)
        bad = checks(findings, "merge-ceiling")
        self.assertEqual(len(bad), 1)
        self.assertIn("10001 tickets", bad[0].message)
        self.assertIn("10001 users", bad[0].message)


class TestUsersFile(unittest.TestCase):
    def test_parse_users_file(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write("user_id,email,org_id\n"
                         "U-1,maya@test-org.com,O-1\n"
                         "U-2,omar@other.com,O-1\n")
            path = handle.name
        try:
            users, findings = doctor.parse_users_file(path)
        finally:
            os.unlink(path)
        self.assertEqual(len(users), 2)
        self.assertEqual(users[0]["domain"], "test-org.com")
        self.assertEqual(findings, [])

    def test_parse_users_file_missing(self):
        with self.assertRaises(ValueError):
            doctor.parse_users_file("/nonexistent/users.csv")

    def test_parse_users_file_empty(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            path = handle.name
        try:
            with self.assertRaises(ValueError):
                doctor.parse_users_file(path)
        finally:
            os.unlink(path)

    def test_parse_users_file_no_email_column(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write("user_id,org_id\nU-1,O-1\n")
            path = handle.name
        try:
            with self.assertRaises(ValueError):
                doctor.parse_users_file(path)
        finally:
            os.unlink(path)

    def test_parse_users_file_invalid_email(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write("user_id,email,org_id\n"
                         "U-1,bad-email,O-1\n"
                         "U-2,maya@test-org.com,O-1\n")
            path = handle.name
        try:
            users, findings = doctor.parse_users_file(path)
        finally:
            os.unlink(path)
        self.assertEqual(len(users), 1)
        bad = checks(findings, "invalid-email")
        self.assertEqual(len(bad), 1)
        self.assertIn("U-1", bad[0].message)

    def test_parse_users_file_no_org_id(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write("user_id,email,org_id\n"
                         "U-1,maya@test-org.com,\n")
            path = handle.name
        try:
            users, findings = doctor.parse_users_file(path)
        finally:
            os.unlink(path)
        self.assertEqual(users, [])
        bad = checks(findings, "unknown-organization")
        self.assertEqual(len(bad), 1)

    def test_parse_users_file_malformed_row(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write("user_id,email,org_id\n"
                         "U-1,maya@test-org.com\n")
            path = handle.name
        try:
            users, findings = doctor.parse_users_file(path)
        finally:
            os.unlink(path)
        self.assertEqual(users, [])
        self.assertEqual(len(checks(findings, "malformed-row")),
                         1)

    def test_email_domain_mismatch(self):
        text = make_csv([row()])
        users = [user("U-1", "maya@test-org.com", "O-1"),
                 user("U-2", "omar@other.com", "O-1")]
        _orgs, findings = run_csv(text, users=users)
        bad = checks(findings, "email-domain-mismatch")
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].org, "O-1")
        self.assertIn("U-2", bad[0].message)
        self.assertIn("other.com", bad[0].message)

    def test_email_domain_match_case_insensitive(self):
        text = make_csv([row()])
        users = [user("U-1", "maya@TEST-ORG.COM", "O-1")]
        _orgs, findings = run_csv(text, users=users)
        self.assertEqual(
            checks(findings, "email-domain-mismatch"), [])

    def test_email_domain_match_www_prefix(self):
        text = make_csv([row()])
        users = [user("U-1", "maya@www.test-org.com", "O-1")]
        _orgs, findings = run_csv(text, users=users)
        self.assertEqual(
            checks(findings, "email-domain-mismatch"), [])

    def test_email_domain_match_any_of_multiple_domains(self):
        text = make_csv([row(domain="test-org.com;test-org.net")])
        users = [user("U-1", "maya@test-org.net", "O-1")]
        _orgs, findings = run_csv(text, users=users)
        self.assertEqual(
            checks(findings, "email-domain-mismatch"), [])

    def test_email_domain_skipped_when_org_has_no_domain(self):
        text = make_csv([row(domain="")])
        users = [user("U-1", "maya@anywhere.com", "O-1")]
        _orgs, findings = run_csv(text, users=users)
        self.assertEqual(
            checks(findings, "email-domain-mismatch"), [])
        self.assertEqual(len(checks(findings, "no-domain")), 1)

    def test_unknown_organization(self):
        text = make_csv([row()])
        users = [user("U-1", "james@nowhere.com", "O-999")]
        _orgs, findings = run_csv(text, users=users)
        bad = checks(findings, "unknown-organization")
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].org, "O-999")
        self.assertIn("U-1", bad[0].message)

    def test_users_checks_skipped_without_file(self):
        text = make_csv([row()])
        _orgs, findings = run_csv(text)
        self.assertEqual(
            checks(findings, "email-domain-mismatch"), [])
        self.assertEqual(
            checks(findings, "unknown-organization"), [])

    def test_mismatch_uses_first_org_for_duplicate_id(self):
        text = make_csv([row(),
                         row(org_id="O-1", org_name="Copy org",
                             domain="copy.com",
                             external_id="EXT-2")])
        users = [user("U-1", "maya@test-org.com", "O-1")]
        _orgs, findings = run_csv(text, users=users)
        self.assertEqual(
            checks(findings, "email-domain-mismatch"), [])

    def test_mismatch_attributed_to_org_line(self):
        text = make_csv([row()])
        users = [user("U-1", "omar@other.com", "O-1")]
        orgs, findings = run_csv(text, users=users)
        summary = doctor.summarize(orgs, findings, AS_OF,
                                   users=users)
        entry = summary["per_organization"][0]
        self.assertEqual(entry["errors"], 1)
        self.assertEqual(entry["score"], 10)


class TestSummaryAndOutput(unittest.TestCase):
    def test_summary_counts(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="Empty org",
                             domain="empty.com",
                             external_id="EXT-2",
                             user_count="0", ticket_count="0",
                             group="SMB", notes="No users",
                             tags="unused")])
        orgs, findings = run_csv(text)
        summary = doctor.summarize(orgs, findings, AS_OF)
        self.assertEqual(summary["organizations"], 2)
        self.assertEqual(summary["errors"], 2)
        self.assertEqual(summary["warnings"], 0)
        self.assertEqual(summary["zero_users"], 1)
        self.assertEqual(summary["zero_tickets"], 1)
        self.assertEqual(summary["total_users"], 2)
        self.assertEqual(summary["total_tickets"], 5)
        self.assertEqual(summary["users_checked"], None)
        self.assertEqual(
            summary["largest_organization"]["organization"],
            "O-1")
        self.assertEqual(
            summary["busiest_organization"]["organization"],
            "O-1")

    def test_summary_users_checked(self):
        text = make_csv([row()])
        users = [user("U-1", "maya@test-org.com", "O-1")]
        orgs, findings = run_csv(text, users=users)
        summary = doctor.summarize(orgs, findings, AS_OF,
                                   users=users)
        self.assertEqual(summary["users_checked"], 1)

    def test_risk_levels(self):
        text = make_csv([row(user_count="0", ticket_count="0")])
        orgs, findings = run_csv(text)
        summary = doctor.summarize(orgs, findings, AS_OF)
        entry = summary["per_organization"][0]
        self.assertEqual(entry["errors"], 2)
        self.assertEqual(entry["score"], 20)
        self.assertEqual(entry["risk"], "HIGH")

    def test_risk_medium(self):
        text = make_csv([row(user_count="0", ticket_count="5",
                             last_ticket_date="2026-12-05")])
        orgs, findings = run_csv(text)
        summary = doctor.summarize(orgs, findings, AS_OF)
        entry = summary["per_organization"][0]
        self.assertEqual(entry["errors"], 1)
        self.assertEqual(entry["score"], 10)
        self.assertEqual(entry["risk"], "MEDIUM")

    def test_risk_low_single_warning(self):
        text = make_csv([row(domain="")])
        orgs, findings = run_csv(text)
        summary = doctor.summarize(orgs, findings, AS_OF)
        entry = summary["per_organization"][0]
        self.assertEqual(entry["score"], 3)
        self.assertEqual(entry["risk"], "LOW")

    def test_per_org_sorted_riskiest_first(self):
        text = make_csv([row(),
                         row(org_id="O-2", org_name="Empty org",
                             domain="empty.com",
                             external_id="EXT-2",
                             user_count="0", ticket_count="0",
                             group="SMB", notes="No users",
                             tags="unused")])
        orgs, findings = run_csv(text)
        summary = doctor.summarize(orgs, findings, AS_OF)
        self.assertEqual(
            summary["per_organization"][0]["organization"],
            "O-2")
        self.assertEqual(
            summary["per_organization"][1]["organization"],
            "O-1")

    def test_text_output_clean(self):
        text = make_csv([row()])
        orgs, findings = run_csv(text)
        summary = doctor.summarize(orgs, findings, AS_OF)
        report = doctor.render_text(orgs, findings, summary)
        self.assertIn("Organizations: 1, findings: 0, errors: 0, "
                      "warnings: 0", report)
        self.assertIn("All organizations clean.", report)

    def test_summary_line_names_busiest_organization(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            doctor.main([path, "--users-file",
                         os.path.join(EXAMPLES, "users.csv"),
                         "--as-of", "2026-12-06"])
        output = stdout.getvalue()
        counts = [line for line in output.splitlines()
                  if line.startswith("Organizations: ")]
        self.assertEqual(len(counts), 1)
        self.assertTrue(counts[0].endswith(
            ", busiest organization: O-114 (Too big to merge) "
            "with 10001 tickets"), counts[0])

    def test_summary_line_omits_busiest_without_ticket_counts(self):
        text = make_csv([row(ticket_count=""),
                         row(org_id="O-2", org_name="Other org",
                             domain="other-org.com",
                             external_id="EXT-2", ticket_count="")])
        orgs, findings = run_csv(text)
        summary = doctor.summarize(orgs, findings, AS_OF)
        self.assertIsNone(summary["busiest_organization"])
        report = doctor.render_text(orgs, findings, summary)
        counts = [line for line in report.splitlines()
                  if line.startswith("Organizations: ")]
        self.assertEqual(len(counts), 1)
        self.assertNotIn("busiest organization", counts[0])

    def test_json_output(self):
        text = make_csv([row(user_count="0", ticket_count="0")])
        orgs, findings = run_csv(text)
        summary = doctor.summarize(orgs, findings, AS_OF)
        report = json.loads(doctor.render_json(orgs, findings,
                                               summary))
        self.assertEqual(report["organizations"], 1)
        self.assertEqual(report["errors"], 2)
        self.assertEqual(report["findings"][0]["check"],
                         "zero-users")
        self.assertEqual(report["findings"][0]["organization"],
                         "O-1")

    def test_finding_str(self):
        finding = doctor.Finding("O-1", "zero-users", "error",
                                 "organization has 0 users")
        self.assertEqual(str(finding),
                         "ERROR [zero-users] O-1: "
                         "organization has 0 users")

    def test_users_file_findings_not_in_per_org_table(self):
        text = make_csv([row()])
        users = [user("U-1", "james@nowhere.com", "O-999")]
        orgs, findings = run_csv(text, users=users)
        summary = doctor.summarize(orgs, findings, AS_OF,
                                   users=users)
        self.assertEqual(summary["unknown_organizations"], 1)
        self.assertEqual(
            summary["per_organization"][0]["errors"], 0)


class TestCli(unittest.TestCase):
    def run_main(self, argv, stdin_text=None):
        """Run main with argv, capturing stdout."""
        stdout = io.StringIO()
        old_stdin = sys.stdin
        if stdin_text is not None:
            sys.stdin = io.StringIO(stdin_text)
        try:
            with contextlib.redirect_stdout(stdout):
                code = doctor.main(argv)
        finally:
            sys.stdin = old_stdin
        return code, stdout.getvalue()

    def test_check_exits_1_on_error(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        code, _output = self.run_main(
            [path, "--users-file",
             os.path.join(EXAMPLES, "users.csv"),
             "--as-of", "2026-12-06", "--check"])
        self.assertEqual(code, 1)

    def test_check_exits_0_on_clean(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, _output = self.run_main(
            [path, "--as-of", "2026-12-06", "--check"])
        self.assertEqual(code, 0)

    def test_strict_exits_1_on_warnings(self):
        path = os.path.join(EXAMPLES, "warnings-only.csv")
        code, _output = self.run_main(
            [path, "--as-of", "2026-12-06", "--check"])
        self.assertEqual(code, 0)
        code, _output = self.run_main(
            [path, "--as-of", "2026-12-06", "--check", "--strict"])
        self.assertEqual(code, 1)

    def test_json_flag(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, output = self.run_main(
            [path, "--as-of", "2026-12-06", "--json"])
        self.assertEqual(code, 0)
        report = json.loads(output)
        self.assertEqual(report["organizations"], 5)
        self.assertEqual(report["findings"], [])

    def test_out_flag(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        with tempfile.NamedTemporaryFile(
                "w", suffix=".txt", delete=False) as handle:
            out_path = handle.name
        try:
            code, output = self.run_main(
                [path, "--as-of", "2026-12-06", "--out", out_path])
            self.assertEqual(code, 0)
            self.assertEqual(output, "")
            with open(out_path, encoding="utf-8") as handle:
                self.assertIn("All organizations clean.",
                              handle.read())
        finally:
            os.unlink(out_path)

    def test_stdin_input(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        code, output = self.run_main(["-", "--as-of", "2026-12-06"],
                                     stdin_text=text)
        self.assertEqual(code, 0)
        self.assertIn("Organizations: 5", output)

    def test_missing_file_exits_2(self):
        code, _output = self.run_main(
            ["/nonexistent/organizations.csv"])
        self.assertEqual(code, 2)

    def test_bad_as_of_exits_2(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, _output = self.run_main([path, "--as-of", "notdate"])
        self.assertEqual(code, 2)

    def test_negative_idle_days_exits_2(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, _output = self.run_main([path, "--idle-days", "-1"])
        self.assertEqual(code, 2)

    def test_negative_stale_days_exits_2(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, _output = self.run_main(
            [path, "--stale-days", "-1"])
        self.assertEqual(code, 2)

    def test_missing_users_file_exits_2(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, _output = self.run_main(
            [path, "--users-file", "/nonexistent/users.csv"])
        self.assertEqual(code, 2)


class TestExamples(unittest.TestCase):
    def test_sample_with_users_file(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        users, users_findings = doctor.parse_users_file(
            os.path.join(EXAMPLES, "users.csv"))
        orgs, findings = doctor.parse_csv(path, AS_OF)
        findings = findings + users_findings + doctor.audit(
            orgs, AS_OF, users=users)
        summary = doctor.summarize(orgs, findings, AS_OF,
                                   users=users)
        self.assertEqual(len(orgs), 26)
        self.assertEqual(len(findings), 27)
        self.assertEqual(summary["errors"], 16)
        self.assertEqual(summary["warnings"], 11)
        self.assertEqual(summary["zero_users"], 1)
        self.assertEqual(summary["zero_tickets"], 2)
        self.assertEqual(summary["idle"], 2)
        self.assertEqual(summary["never_ticketed"], 1)
        self.assertEqual(summary["duplicate_names"], 1)
        self.assertEqual(summary["duplicate_domains"], 1)
        self.assertEqual(summary["no_domain"], 1)
        self.assertEqual(summary["no_external_id"], 1)
        self.assertEqual(summary["duplicate_external_ids"], 1)
        self.assertEqual(summary["no_notes_and_tags"], 1)
        self.assertEqual(summary["no_group"], 1)
        self.assertEqual(summary["stale"], 2)
        self.assertEqual(summary["merge_ceiling"], 2)
        self.assertEqual(summary["domain_mismatch"], 2)
        self.assertEqual(summary["unknown_organizations"], 1)
        self.assertEqual(summary["total_users"], 20076)
        self.assertEqual(summary["total_tickets"], 20215)
        self.assertEqual(summary["users_checked"], 8)

    def test_sample_without_users_file(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        orgs, findings = doctor.parse_csv(path, AS_OF)
        findings = findings + doctor.audit(orgs, AS_OF)
        summary = doctor.summarize(orgs, findings, AS_OF)
        self.assertEqual(len(orgs), 26)
        self.assertEqual(len(findings), 23)
        self.assertEqual(summary["errors"], 12)
        self.assertEqual(summary["warnings"], 11)
        self.assertEqual(summary["domain_mismatch"], 0)
        self.assertEqual(summary["unknown_organizations"], 0)

    def test_sample_boundaries(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        orgs, findings = doctor.parse_csv(path, AS_OF)
        findings = findings + doctor.audit(orgs, AS_OF)
        idle = [item for item in findings
                if item.check == "idle-organization"]
        self.assertEqual(
            sorted(item.org for item in idle),
            ["O-105", "O-121"])
        stale = [item for item in findings
                 if item.check == "stale-organization"]
        self.assertEqual(
            sorted(item.org for item in stale),
            ["O-113", "O-123"])
        ceiling = [item for item in findings
                   if item.check == "merge-ceiling"]
        self.assertEqual(
            sorted(item.org for item in ceiling),
            ["O-114", "O-127"])
        self.assertEqual(
            [item.org for item in findings
             if item.check == "zero-users"], ["O-103"])

    def test_clean(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        orgs, findings = doctor.parse_csv(path, AS_OF)
        findings = findings + doctor.audit(orgs, AS_OF)
        self.assertEqual(len(orgs), 5)
        self.assertEqual(findings, [])

    def test_warnings_only(self):
        path = os.path.join(EXAMPLES, "warnings-only.csv")
        orgs, findings = doctor.parse_csv(path, AS_OF)
        findings = findings + doctor.audit(orgs, AS_OF)
        summary = doctor.summarize(orgs, findings, AS_OF)
        self.assertEqual(len(orgs), 3)
        self.assertEqual(len(findings), 3)
        self.assertEqual(summary["errors"], 0)
        self.assertEqual(summary["warnings"], 3)
        self.assertEqual(summary["idle"], 1)
        self.assertEqual(summary["no_domain"], 1)
        self.assertEqual(summary["stale"], 1)


if __name__ == "__main__":
    unittest.main()
