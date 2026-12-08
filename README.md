# zendesk-organization-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/zendesk-organization-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/zendesk-organization-doctor/issues)

A zero-dependency Python CLI that audits a Zendesk
organizations CSV export for the organization sprawl
that quietly pollutes the ticket picker, routing
conditions, and reports grouped by organization:
organizations with zero users, organizations with zero
tickets, organizations with users but no ticket in 180
days, duplicate organization names ignoring case and
separators, duplicate domains shared by two
organizations, organizations with no domain,
organizations with no external id, duplicate external
ids, organizations with no notes and no tags,
organizations with no group assigned, organizations
not updated in 365 days, organizations above the 10,000
ticket or 10,000 user merge ceiling, and users whose
email domain does not match their organization domain
(via an optional users file), plus bad data such as
malformed rows, invalid dates and counts, and duplicate
organization ids.

Zendesk says more than 80,000 companies use it, and
BuiltWith counts 284,793 live websites running Zendesk,
so the audience is large. Organizations accumulate
because adding one takes seconds and nobody removes
them, and an unused organization costs nothing and
breaks nothing yet still shows up in the ticket picker,
in routing conditions, and in reports grouped by
organization, with nothing in Zendesk flagging one, so
finding them takes a per-organization count of users and
tickets. The organizations list inside the paid Admin
Center has no audit view, the documented cleanup method
is per-organization API counting by hand or a paid GDPR
app, and merges are permanent and only work when the
merging organization has 10,000 or fewer tickets and
10,000 or fewer users, so no free offline CLI audits an
organizations export for dead, duplicate, undomained,
and unmapped organizations.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install zendesk-organization-doctor
```

Or run it straight from the source checkout:

```bash
python3 zendesk_organization_doctor.py examples/sample.csv --users-file examples/users.csv --as-of 2026-12-06
```

## Input format

A CSV export with a header row, one row per
organization. Columns used: `org_id` (or
`organization_id`, `id`), `org_name`, `domain`,
`external_id`, `user_count`, `ticket_count`, `group`,
`notes`, `tags`, `created_at`, `updated_at`, and
`last_ticket_date`. Extra columns are ignored, so a
full organizations export works as-is. A UTF-8 BOM
header is handled. Only `org_id` is required; the other
columns are optional, and the checks that need a
missing column are skipped.

`org_name` also accepts `organization_name`, `name`, or
`title`; `domain` also accepts `domains`;
`external_id` also accepts `externalid`; `user_count`
also accepts `users_count`, `users`, or `user_total`;
`ticket_count` also accepts `tickets_count`, `tickets`,
or `ticket_total`; `group` also accepts `org_group`;
`notes` also accepts `note`; `tags` also accepts `tag`;
`last_ticket_date` also accepts `last_ticket` or
`last_ticket_at`; `created_at` also accepts `created`
or `created_date`; `updated_at` also accepts `updated`
or `updated_date`.

User counts and ticket counts accept whole numbers with
optional thousands commas. The `tags` column holds
semicolon-separated tags, for example:

```
vip;enterprise
```

The `domain` column may hold several domains separated
by semicolons, as Zendesk organizations can carry more
than one domain, for example:

```
acme.com;acme.net
```

### Users file

One optional CSV file, one row per user with a header
row: `user_id`, `email`, `org_id`. It powers the
checks that need outside knowledge. Without it those
checks are skipped, not failed:

* `--users-file`: the users that currently exist, so a
  user whose email domain does not match the
  organization domain is reported, a user filed under
  an organization id that is not in the export is
  reported as an unknown organization, and a user with
  an email that has no usable domain is reported as an
  invalid email and skipped. Email domains are compared
  case-insensitively, with a leading `www.` ignored,
  and an email domain matches when it equals any of the
  organization's domains.

```csv
user_id,email,org_id
U-1,maya@acme.com,O-101
U-2,omar@acme.com,O-101
U-3,priya@beta-retail.com,O-102
```

`user_id` also accepts `user` or `id`; `email` also
accepts `email_address`; `org_id` also accepts
`organization_id` or `organization`.

Dates accept ISO 8601 with or without a timezone
(`2026-12-01`, `2026-12-01T09:30:00Z`), plus
day/month/year and month/day/year forms. A date with no
timezone is read as UTC.

## What it checks

Errors, the ones that mean a dead, duplicated,
misconfigured, or badly recorded organization:

* `zero-users`: the organization has 0 users, so no one
  belongs to it.
* `zero-tickets`: the organization has 0 tickets, so it
  has never been used for support.
* `duplicate-organization-name`: the organization has
  the same normalized name as another organization, so
  the two organizations are the same organization under
  two names. One finding per later organization, naming
  the organization it duplicates.
* `duplicate-domain`: the organization shares a domain
  with another organization, so two organizations claim
  the same domain. One finding per later organization
  per shared domain, naming the organization it shares
  with. Two organizations sharing one domain fail even
  when both have tickets.
* `duplicate-external-id`: the organization shares an
  external id with another organization, so two
  organizations claim the same external record. One
  finding per later organization, naming the
  organization it shares with.
* `email-domain-mismatch`: a user in the users file has
  an email domain that does not match the organization
  domain, so the user may belong to a different
  organization. One finding per user, attributed to the
  organization.
* `unknown-organization`: a user in the users file
  belongs to an organization id that is not in the
  export, so the user is filed under an organization
  that does not exist here. One finding per user.
* `invalid-email`: a user in the users file has an email
  with no usable domain, so the user was skipped. One
  finding per user.
* `duplicate-organization-id`: the same organization id
  twice in the export, so the organization was exported
  twice.
* `malformed-row`: a row with the wrong number of
  fields, in the organizations export or in the users
  file. The row is skipped and reported, never a
  crash.
* `empty-name`: a row with no organization name. The row
  is skipped and reported.
* `invalid-timestamp`: a last ticket, created, or updated
  date that matches no known format. The row is still
  audited on the fields that did parse.
* `future-timestamp`: a last ticket, created, or updated
  date after `--as-of` (default now).
* `invalid-count`: a user count or ticket count that is
  not a valid non-negative whole number.

Warnings, patterns worth investigating:

* `idle-organization`: the organization has users and
  its last ticket was more than `--idle-days` (default
  180) ago.
* `never-ticketed`: the organization has users but no
  last ticket date at all, so it may never have received
  a ticket. The warning only fires when the export has
  a last ticket column, the field is blank, and the
  organization has at least one user.
* `no-domain`: the organization has no domain, so
  routing and domain-based reports skip it. It only
  fires when the organization has users or an unknown
  user count, because a zero-user organization is
  already reported by the zero-users error.
* `no-external-id`: the organization has no external
  id, so it cannot be matched to a record in another
  system.
* `no-notes-and-tags`: the organization has no notes
  and no tags, so there is nothing saying what it is
  for.
* `no-group`: the organization has no group assigned, so
  no team owns it.
* `stale-organization`: the organization was last
  updated more than `--stale-days` (default 365) ago.
* `merge-ceiling`: the organization has more than
  10,000 tickets or more than 10,000 users, so it can
  no longer be merged away. One finding per
  organization, naming the limits exceeded.

The summary reports total organizations, total
findings, errors, and warnings, with per-check counts,
a per-organization health table ranked riskiest first
(score 10 per error, 3 per warning; HIGH 20+, MEDIUM
6+), and an organization summary with the total users,
total tickets, users checked against organizations
when a users file is given, the largest organization
by users, and the busiest organization by tickets.
The one-line summary counts also name the busiest
organization, when any organization has a known
ticket count.

## Usage

```bash
python3 zendesk_organization_doctor.py examples/sample.csv --users-file examples/users.csv --as-of 2026-12-06
```

Captured output:

```
ERROR [invalid-count] O-115: user_count 'abc' is not a valid non-negative whole number
ERROR [future-timestamp] O-116: last_ticket_date 2027-01-15 00:00 is after the as-of date 2026-12-06 00:00
ERROR [invalid-timestamp] O-117: last_ticket_date 'not a date' is not a readable date
ERROR [duplicate-organization-id] O-101: organization id appears more than once in the export, so the organization was exported twice
ERROR [malformed-row] row 20: row has 3 fields but the header has 12, so the row was skipped
ERROR [empty-name] O-119: row has no organization name, so the row was skipped
ERROR [invalid-email] users: user U-7 has email 'bad-email', which has no usable domain, so the user was skipped
ERROR [zero-users] O-103: organization has 0 users, so no one belongs to it
ERROR [zero-tickets] O-103: organization has 0 tickets, so it has never been used for support
ERROR [zero-tickets] O-104: organization has 0 tickets, so it has never been used for support
WARNING [never-ticketed] O-104: organization has users but no last ticket date, so it may never have received a ticket
WARNING [idle-organization] O-105: organization had its last ticket 2026-06-08, more than 180 days before the audit date
WARNING [no-domain] O-108: organization has no domain, so routing and domain-based reports skip it
WARNING [no-external-id] O-109: organization has no external id, so it cannot be matched to a record in another system
WARNING [no-notes-and-tags] O-111: organization has no notes and no tags, so there is nothing saying what it is for
WARNING [no-group] O-112: organization has no group assigned, so no team owns it
WARNING [stale-organization] O-113: organization was last updated 2025-06-01, more than 365 days before the audit date
WARNING [merge-ceiling] O-114: organization has 10001 tickets, above the 10000 merge ceiling, so it can no longer be merged away
WARNING [idle-organization] O-121: organization had its last ticket 2026-06-08, more than 180 days before the audit date
WARNING [stale-organization] O-123: organization was last updated 2025-12-05, more than 365 days before the audit date
WARNING [merge-ceiling] O-127: organization has 10001 users, above the 10000 merge ceiling, so it can no longer be merged away
ERROR [duplicate-organization-name] O-106: organization name 'acme-corp' duplicates organization O-101, so the two organizations are the same organization under two names
ERROR [duplicate-domain] O-107: domain 'acme.com' is also used by organization O-101, so two organizations claim the same domain
ERROR [duplicate-external-id] O-110: external id 'EXT-101' is also used by organization O-101, so two organizations claim the same external record
ERROR [email-domain-mismatch] O-101: user U-4 has email domain 'other-domain.com', which does not match organization domain acme.com, so the user may belong to a different organization
ERROR [unknown-organization] O-999: user U-6 (james@nowhere.com) belongs to organization O-999, which is not in the export, so the user is filed under an organization that does not exist here
ERROR [email-domain-mismatch] O-106: user U-8 has email domain 'acme.com', which does not match organization domain acme-corp.com, so the user may belong to a different organization

Organizations: 26, findings: 27, errors: 16, warnings: 11, busiest organization: O-114 (Too big to merge) with 10001 tickets
Zero users: 1, zero tickets: 2, idle: 2, never ticketed: 1, duplicate names: 1, duplicate domains: 1, no domain: 1, no external id: 1, duplicate external ids: 1, no notes and tags: 1, no group: 1, stale: 2, merge ceiling: 2, domain mismatch: 2, unknown organizations: 1

Per-organization health table (riskiest first):
org      name                      users tickets last ticket errors warnings score risk  
O-103    Empty org                     0       0 2026-12-05      2        0    20 HIGH  
O-106    acme-corp                     3       9 2026-12-05      2        0    20 HIGH  
O-104    No tickets org                5       0 never           1        1    13 MEDIUM
O-101    Acme Corp                    12      48 2026-12-05      1        0    10 MEDIUM
O-101    Acme Corp Copy                2       5 2026-12-05      1        0    10 MEDIUM
O-107    Shared domain org             4      11 2026-12-05      1        0    10 MEDIUM
O-110    Duplicate external id         3       8 2026-12-05      1        0    10 MEDIUM
O-115    Bad count org                 -       4 2026-12-01      1        0    10 MEDIUM
O-116    Future date org               2       8 2027-01-15      1        0    10 MEDIUM
O-117    Bad date org                  2       8 never           1        0    10 MEDIUM
O-105    Idle org                      6      14 2026-06-08      0        1     3 LOW   
O-108    No domain org                 7      19 2026-12-05      0        1     3 LOW   
O-109    No external id                2       6 2026-12-05      0        1     3 LOW   
O-111    Bare org                      2       5 2026-12-05      0        1     3 LOW   
O-112    Ungrouped org                 2       4 2026-12-05      0        1     3 LOW   
O-113    Stale org                     2       6 2026-12-05      0        1     3 LOW   
O-114    Too big to merge              2   10001 2026-12-05      0        1     3 LOW   
O-121    Boundary idle 181 days        2       6 2026-06-08      0        1     3 LOW   
O-123    Boundary stale 366 days       2       6 2026-12-05      0        1     3 LOW   
O-127    Merge users 10001         10001       5 2026-12-05      0        1     3 LOW   
O-102    Beta Retail                   8      22 2026-12-04      0        0     0 LOW   
O-120    Boundary idle exactly 18      2       6 2026-06-09      0        0     0 LOW   
O-122    Boundary stale exactly 3      2       6 2026-12-05      0        0     0 LOW   
O-124    Boundary merge ceiling 1      2   10000 2026-12-05      0        0     0 LOW   
O-125    Boundary users 1              1       3 2026-12-05      0        0     0 LOW   
O-126    Boundary merge users 100  10000       5 2026-12-05      0        0     0 LOW   

Organization summary:
Total users across organizations: 20076
Total tickets across organizations: 20215
Users checked against organizations: 8
Largest organization: O-127 (Merge users 10001) with 10001 users
Busiest organization: O-114 (Too big to merge) with 10001 tickets
```

The sample has 28 rows; the malformed row 20 and the
row with no name are skipped, so 26 organizations are
audited. The headline numbers are 27 findings, 16
errors and 11 warnings, with 1 organization with zero
users, 2 with zero tickets, 2 idle, 1 never ticketed,
1 duplicate name, 1 duplicate domain, 1 with no domain,
1 with no external id, 1 duplicate external id, 1 with
no notes and no tags, 1 with no group, 2 stale, 2 over
the merge ceiling, 2 email domain mismatches, and 1
unknown organization. The worst cases are O-103, with
zero users and zero tickets, and O-106, which duplicates
O-101 under a different spelling, "acme-corp" against
"Acme Corp", and also has a user, Lena Ortiz, on the
wrong email domain. O-104 gets both the zero-tickets
error and the never-ticketed warning, because it has
users and no last ticket date. Tom Reed, U-4, is filed
under O-101 with an other-domain.com email, James Park,
U-6, belongs to O-999, which is not in the export, and
U-7 has no usable email domain at all. The two O-101
rows are two export rows sharing one organization id,
scored separately by source line, and the first row
wins for user matching. The boundaries all behave as
documented: O-120, last ticket exactly 180 days before
the audit date, passes, O-121, 181 days, warns, O-122,
updated exactly 365 days before the audit date, passes,
O-123, 366 days, warns, O-124 with exactly 10,000
tickets passes the merge ceiling while O-114 with
10,001 warns, O-126 with exactly 10,000 users passes
while O-127 with 10,001 warns, and O-125 with exactly
1 user passes while O-103 with 0 fails.

Use it as a CI gate: `--check` exits 1 when any error is
found, and 0 otherwise. On the sample above it exits 1:

```bash
python3 zendesk_organization_doctor.py examples/sample.csv --users-file examples/users.csv --as-of 2026-12-06 --check
```

On `examples/clean.csv`, five clean organizations, it exits 0:

```

Organizations: 5, findings: 0, errors: 0, warnings: 0, busiest organization: C-201 (Acme Corp) with 48 tickets
Zero users: 0, zero tickets: 0, idle: 0, never ticketed: 0, duplicate names: 0, duplicate domains: 0, no domain: 0, no external id: 0, duplicate external ids: 0, no notes and tags: 0, no group: 0, stale: 0, merge ceiling: 0, domain mismatch: 0, unknown organizations: 0

Per-organization health table (riskiest first):
org      name                      users tickets last ticket errors warnings score risk  
C-201    Acme Corp                    12      48 2026-12-05      0        0     0 LOW   
C-202    Beta Retail                   8      22 2026-12-04      0        0     0 LOW   
C-203    Gamma Support                 5      14 2026-12-03      0        0     0 LOW   
C-204    Delta Logistics               3       9 2026-12-05      0        0     0 LOW   
C-205    Epsilon Health                2       7 2026-12-02      0        0     0 LOW   

Organization summary:
Total users across organizations: 30
Total tickets across organizations: 100
Largest organization: C-201 (Acme Corp) with 12 users
Busiest organization: C-201 (Acme Corp) with 48 tickets

All organizations clean.
```

The clean file also passes at the default "now" (checked
2026-12-06); the `--as-of` date in the commands above
pins the run so the output stays reproducible. The clean
and warnings-only files are run without `--users-file`,
because `examples/users.csv` is the sample roster:
running them with it would flag the sample-only users
as unknown organizations.

With `--strict`, `--check` also fails on warnings.
`examples/warnings-only.csv` has one idle organization,
one organization with no domain, and one stale
organization, so it passes `--check` (exit 0) and fails
`--check --strict` (exit 1), with 3 findings, 0 errors,
and 3 warnings:

```
WARNING [idle-organization] W-301: organization had its last ticket 2026-05-01, more than 180 days before the audit date
WARNING [no-domain] W-302: organization has no domain, so routing and domain-based reports skip it
WARNING [stale-organization] W-303: organization was last updated 2025-06-01, more than 365 days before the audit date

Organizations: 3, findings: 3, errors: 0, warnings: 3, busiest organization: W-302 (No domain org) with 6 tickets
Zero users: 0, zero tickets: 0, idle: 1, never ticketed: 0, duplicate names: 0, duplicate domains: 0, no domain: 1, no external id: 0, duplicate external ids: 0, no notes and tags: 0, no group: 0, stale: 1, merge ceiling: 0, domain mismatch: 0, unknown organizations: 0

Per-organization health table (riskiest first):
org      name                      users tickets last ticket errors warnings score risk  
W-301    Idle org                      2       4 2026-05-01      0        1     3 LOW   
W-302    No domain org                 2       6 2026-12-05      0        1     3 LOW   
W-303    Stale org                     2       5 2026-12-05      0        1     3 LOW   

Organization summary:
Total users across organizations: 6
Total tickets across organizations: 15
Largest organization: W-301 (Idle org) with 2 users
Busiest organization: W-302 (No domain org) with 6 tickets
```

Without the users file the email domain checks are
skipped, not failed, so the same sample run gives 23
findings, 12 errors, and 11 warnings, with 0 domain
mismatches and 0 unknown organizations:

```bash
python3 zendesk_organization_doctor.py examples/sample.csv --as-of 2026-12-06
```

With a shorter idle window the idle warnings grow:

```bash
python3 zendesk_organization_doctor.py examples/sample.csv --users-file examples/users.csv --as-of 2026-12-06 --idle-days 30
```

That run gives 28 findings, 16 errors, and 12 warnings,
with 3 idle organizations instead of 2: O-120, last
ticket 2026-06-09, joins the list, while O-102, last
ticket 2026-12-04, still passes, because 2 days is
inside the 30-day window. With a shorter stale window
the stale warnings grow the same way:

```bash
python3 zendesk_organization_doctor.py examples/sample.csv --users-file examples/users.csv --as-of 2026-12-06 --stale-days 30
```

That run gives 28 findings, 16 errors, and 12 warnings,
with 3 stale organizations instead of 2: O-122, updated
2025-12-06, joins the list, while O-101, updated
2026-12-01, still passes, because 5 days is inside the
30-day window.

You can also pipe a CSV in on stdin instead of passing
a file:

```bash
cat organizations.csv | python3 zendesk_organization_doctor.py -
```

`--json` emits the summary, the per-organization health
table, and the findings as JSON, and `--out` writes the
report to a file. The start of the JSON output for the
sample run looks like this:

```json
{
  "organizations": 26,
  "findings": [
    {
      "organization": "O-115",
      "check": "invalid-count",
      "severity": "error",
      "message": "user_count 'abc' is not a valid non-negative whole number"
    },
    {
      "organization": "O-116",
      "check": "future-timestamp",
      "severity": "error",
      "message": "last_ticket_date 2027-01-15 00:00 is after the as-of date 2026-12-06 00:00"
    },
    {
      "organization": "O-117",
      "check": "invalid-timestamp",
      "severity": "error",
      "message": "last_ticket_date 'not a date' is not a readable date"
    },
    {
      "organization": "O-101",
      "check": "duplicate-organization-id",
      "severity": "error",
      "message": "organization id appears more than once in the export, so the organization was exported twice"
    },
    {
      "organization": "row 20",
      "check": "malformed-row",
      "severity": "error",
      "message": "row has 3 fields but the header has 12, so the row was skipped"
    },
    {
      "organization": "O-119",
      "check": "empty-name",
      "severity": "error",
      "message": "row has no organization name, so the row was skipped"
    },
    {
```

## Options

| Flag | Meaning |
| --- | --- |
| `--idle-days` | An organization with users and no ticket for more than this many days is idle (default: 180) |
| `--stale-days` | An organization not updated for more than this many days is stale (default: 365) |
| `--users-file` | CSV of users (user id, email, org id) to check email domains against organization domains |
| `--as-of` | Date to compare last ticket and updated dates against, for example 2026-12-06 (default: now) |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error is found |
| `--strict` | With --check, also exit 1 on warnings |
| `--out` | Write the report to a file |

## Edge cases

* A row with too many or too few fields is a malformed-row
  error and is skipped; the rest of the file is still
  audited.
* A row with no organization name is an empty-name error
  and is skipped.
* A bad date is an invalid-timestamp error, and the row
  is still audited on the fields that did parse, so one
  bad date never hides the other problems on the
  organization. A bad date never also produces a
  never-ticketed warning: that warning only fires when
  the last ticket field is blank.
* A bad count is an invalid-count error, and the row is
  still audited; the count is then unknown, so the
  organization is skipped by the checks that need it.
* Boundary rules are inclusive: an organization with
  exactly 0 users fails, 1 passes; a last ticket date
  exactly `--idle-days` before the audit date passes,
  one day more warns; an updated date exactly
  `--stale-days` before the audit date passes, one day
  more warns; an organization with exactly 10,000
  tickets or exactly 10,000 users passes the merge
  ceiling, 10,001 warns.
* Duplicate means the same normalized organization name.
  Normalization lowercases and drops every character
  that is not a letter or digit, so `Acme Corp`,
  `acme-corp`, `ACME_CORP`, and `Acme.Corp` are all the
  same name, while `Acme Corp` and `Acme Corp Copy` are
  different names. Duplicate domains are compared after
  the same kind of normalization: lowercased, with a
  leading `www.` and a trailing dot dropped, so
  `Acme.COM`, `www.acme.com`, and `acme.com.` are the
  same domain.
* The no-domain warning only fires when the organization
  has users or an unknown user count. A zero-user
  organization gets no no-domain warning, because an
  empty organization is already reported by the
  zero-users error. No-domain is a warning, not an
  error, because routing skips an undomained
  organization rather than breaking.
* No-external-id is a warning, while
  duplicate-external-id is an error, because a missing
  external id only blocks matching to a record in
  another system.
* The idle warning is gated on the ticket count not
  being 0, so a zero-ticket organization gets the
  zero-tickets error instead of also being called idle.
  When the ticket count is unknown, the last ticket
  date alone decides. The never-ticketed warning fires
  when the organization has users, even when its ticket
  count is 0.
* The merge-ceiling warning is one finding per
  organization even when both the ticket and user limits
  are exceeded, and the message names both.
* When two export rows share one organization id, the
  first row wins for user matching, because the
  duplicate row is the erroneous export. Both rows are
  still audited and scored separately by source line.
* Users-file findings carry no source line, so they
  cannot collide with organization lines in the health
  table. The email-domain-mismatch finding is
  attributed to the organization line, so it raises
  that organization's score, while the
  unknown-organization finding is not attributed to any
  organization.
* A user whose organization has no domain is skipped
  by the email-domain-mismatch check, because there is
  nothing to match against, and the organization already
  carries the no-domain warning.
* An organization with a blank external id never also
  produces a duplicate-external-id finding: empty
  external ids are not compared.
* A blank line in the file is skipped silently. An
  organization name longer than 24 characters is
  truncated in the health table.
* `--as-of` makes runs reproducible: without it, the
  future-timestamp check compares against the current
  time.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

111 tests, all passing: timestamp, count, semicolon-list,
organization name, domain, and email domain parsing,
header aliases and BOM handling, duplicate organization
ids, malformed rows, empty names, invalid and future
timestamps, invalid counts, zero-user and zero-ticket
organizations, idle boundaries at exactly 180 and 181
days, never-ticketed including the invalid-date and
missing-column cases, stale boundaries at exactly 365
and 366 days, duplicate organization names including
case, separator, underscore, and dot variants,
duplicate domains including case and www variants,
no-domain including the zero-user case, no-external-id
and duplicate external ids, no-notes-and-tags,
no-group, merge-ceiling boundaries at exactly 10,000
and 10,001 for tickets and users, the users file
including parsing, invalid emails, missing organization
ids, malformed rows, email-domain mismatch including
case, www, and multi-domain matches, unknown
organizations, duplicate-id user matching, and
mismatch attribution to the organization line, summary
counts and the per-organization health table including
risk levels and attribution by source line, text and
JSON output, `--check` and `--strict` exit codes, stdin
input, `--out` file output, and bad flag values, plus
end-to-end runs of all three example files and the
boundary rows in the sample. pytest is not installed on
the machine this was built on, so the suite was verified
under unittest only.

## License

MIT. See [LICENSE](LICENSE).
