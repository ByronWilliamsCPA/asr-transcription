---
schema_type: common
title: "Known Vulnerabilities"
status: published
owner: core-maintainer
purpose: "Documents CVEs in project dependencies that cannot be immediately resolved."
tags:
  - security
  - dependencies
---

> Tracks CVEs that cannot be immediately resolved. Review quarterly.
> No entry may age past 60 days without reassessment; escalate or resolve.

## Open vulnerabilities

None documented.

## Entry format

Add one section per CVE, titled `CVE-YYYY-XXXXX: Package Name vX.Y`, with a
table of these fields:

| Field | Value |
| --- | --- |
| **Severity** | Critical / High / Medium |
| **CVSS Score** | X.X |
| **Affected package** | package-name >= X.Y, < X.Z |
| **Patched version** | X.Z (not yet released / available but breaks X) |
| **Date documented** | YYYY-MM-DD |
| **Reassessment due** | YYYY-MM-DD (60 days max) |

Follow the table with these paragraphs:

- **Exploitation scenario**: what an attacker needs to exploit this in context.
- **Why deferred**: upstream unpatched, breaking API change required, and so on.
- **Compensating control**: what reduces the risk while the CVE remains open.
- **Planned resolution**: target version, migration path, or timeline.
