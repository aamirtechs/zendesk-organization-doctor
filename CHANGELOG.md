# Changelog

## Unreleased

* The one-line summary counts also name the busiest
  organization by tickets, when any organization has a
  known ticket count; JSON output is unchanged (#2).

## 1.0.0 - 2026-12-08

Initial release.

* Zendesk organizations audit over an organizations CSV
  export: organizations with zero users, organizations
  with zero tickets, organizations with users but no
  ticket in 180 days, duplicate organization names
  ignoring case and separators, duplicate domains shared
  by two organizations, organizations with no domain,
  organizations with no external id, duplicate external
  ids, organizations with no notes and no tags,
  organizations with no group assigned, organizations
  not updated in 365 days, organizations above the
  10,000 ticket or 10,000 user merge ceiling, and users
  whose email domain does not match their organization
  domain (via an optional --users-file), plus bad data
  such as malformed rows, invalid dates and counts, and
  duplicate organization ids.
* Users file format (--users-file): a CSV with a header
  row, one row per user: user id, email, org id. A user
  whose email domain does not match the organization
  domain is reported, a user filed under an organization
  id that is not in the export is reported as an unknown
  organization, and a user with an email that has no
  usable domain is reported as an invalid email and
  skipped. Without the file those three checks are
  skipped, not failed.
* Name normalization drops case and every separator, so
  "Acme Corp", "acme-corp", "ACME_CORP", and "Acme.Corp"
  all count as the same name. One finding per later
  organization, naming the organization it duplicates.
* Domain normalization lowercases, drops a leading
  "www.", and drops a trailing dot, so "Acme.COM",
  "www.acme.com", and "acme.com." all count as the same
  domain. An organization field may hold several domains
  separated by semicolons; an email domain matches when
  it equals any of them. Duplicate-domain findings fire
  once per later organization per shared domain.
* Judgment calls, all documented in the README edge
  cases: no-domain is a warning, not an error, and it
  only fires when the organization has users or an
  unknown user count, because routing skips an
  undomained organization rather than breaking, and a
  zero-user organization is already reported by the
  zero-users error. No-external-id is a warning, while
  duplicate-external-id is an error, because a missing
  external id only blocks matching to another system.
  The idle warning is gated on ticket_count not being
  0, so a zero-ticket organization gets the zero-tickets
  error instead of also being called idle; when the
  ticket count is unknown, the last ticket date alone
  decides. The never-ticketed warning fires when the
  organization has users, even when its ticket count is
  0, matching the sibling groups tool. The merge-ceiling
  warning is one finding per organization even when
  both the ticket and user limits are exceeded, and the
  message names both. When two export rows share one
  organization id, the first row wins for user matching,
  because the duplicate row is the erroneous export.
  Users-file findings carry no source line, so they
  cannot collide with organization lines in the health
  table; the email-domain-mismatch finding is
  attributed to the organization line, so it raises
  that organization's score, while the
  unknown-organization finding is not attributed to any
  organization.
* Data quality checks: duplicate organization ids,
  malformed rows, empty organization names, invalid or
  future timestamps, invalid counts, and invalid emails
  and malformed rows in the users file.
* Per-organization health table ranked riskiest first,
  with errors, warnings, and a risk score (10 per error,
  3 per warning; HIGH 20+, MEDIUM 6+), and an
  organization summary with the total users, total
  tickets, users checked against organizations when a
  users file is given, the largest organization by
  users, and the busiest organization by tickets.
  Findings are attributed to organizations by source
  line, so two rows sharing one organization id are
  scored separately.
* Boundary rules are inclusive: an organization with
  exactly 0 users fails, 1 passes; a last ticket date
  exactly --idle-days before the audit date passes, one
  day more warns; an updated date exactly --stale-days
  before the audit date passes, one day more warns; an
  organization with 10,000 tickets or 10,000 users
  passes the merge ceiling, 10,001 warns.
* Defensive timestamp parsing (ISO 8601 with or without
  a timezone, plus common day/month/year forms); a bad
  row is reported as a finding and never crashes the
  run. UTF-8 BOM headers and extra columns handled.
  A CSV can be read from a file or from stdin with "-".
* Findings carry an organization id, a check name, a
  severity (error or warning), and a message; errors and
  warnings are counted in the summary.
* Text and --json output, --out file output, --idle-days,
  --stale-days, --users-file, and --as-of thresholds,
  and a --check CI gate that exits 1 on errors (and on
  warnings with --strict).
* Zero dependencies, Python 3.9 or newer.
