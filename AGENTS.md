# SkyLines Agent Guidelines

Ponytail principles adapted from https://github.com/DietrichGebert/ponytail (MIT).

## Before Writing

- Read the code the change touches and trace every place it reaches: callers, tests, fixtures, config, exports
- Check what could break for users: data that could be destroyed or exposed, callers that stop working

## The Smallest Complete Change

Take the first option that fully works:

1. Skip unrequested features, options, and config
2. Reuse existing helpers and patterns in this codebase
3. Use stdlib or platform features
4. Use an installed dependency (never add one for a few lines)
5. One clear line if readable at a glance
6. Otherwise: minimum complete diff

## Bug Fixes

- Grep every caller of the function you touch first
- Fix the root cause once in shared code

## Testing

- Non-trivial logic (branches, loops, parsers, security, data handling) ships with a small test
- Trivial changes need none

## Comments

- Only where intent isn't obvious from the code itself
- Shortcuts with a known limit: `shortcut: <limit>, <when to revisit>`

## Never Cut

- Trust-boundary validation
- Error handling that prevents data loss
- Security
- Accessibility
- Anything explicitly requested

## Reply Footer

End replies with one or two lines noting what was skipped or not checked and any risk.

## Security

### Jinja2 templates (`.jinja` files)

- **Autoescape is OFF** for `.jinja` files — Flask only autoescapes `.html/.htm/.xml/.xhtml`
- Every interpolated value MUST have explicit `|e` filter
- Jinja2 binds `|e` tighter than `or`: `a|e or b|e` parses as `(a|e) or (b|e)`
- `None|e` renders as `'None'` (truthy string) — breaks `or` fallback chains
- Correct pattern: `{{ (a or b or '')|e }}`
- Widgets are served as `application/javascript` for third-party embedding — XSS here affects external sites

### JSONP / widget endpoints

- Validate `callback` against `^[A-Za-z0-9_$.]+$`
- Block `constructor`, `__proto__`, `prototype` as path segments (prototype pollution → Function constructor)

## CI / Build

- **Python 3.12** only (2.7 retired in v0.4.0) — f-strings, type hints OK
- **Black version: 26.12.0** (pinned in `.github/workflows/ci.yml`) — format with this exact version
- 9 `osgeo` failures in `test_airspace.py` are allowlisted in CI gate; any other failure blocks
- Only `--rebase` merges allowed (no merge commits, no squash)
- Fork PRs need manual CI approval via GitHub API

## Project Board

Board: [github.com/orgs/skylines-project/projects/1](https://github.com/orgs/skylines-project/projects/1)

### Status field semantics

| Status | Meaning |
|--------|---------|
| *(none)* | Sorting queue — newly added, awaiting triage. Do not set a status until triaged. |
| **Backlog** | Triaged but not targeted for the next milestone |
| **Planned** | Targeted for the next milestone |
| **In Progress** | Has a linked PR and/or checked checkboxes (`- [x]`) in the issue body |
| **Blocked** | Waiting on other dependencies (external or internal) |
| **Bugs** | Open bugs awaiting triage or fix (not yet in progress) |
| **Done** | Resolved/closed issues |

### Other fields

- **Area**: Platform, Hygiene, Product
- **Work type**: Bug, Feature, Task

### Automation (configure in board UI → Workflows)

- **Item closed** → set Status to **Done**
- **Pull request linked to issue** → set Status to **In Progress**
- **Pull request merged** → set Status to **Done**
- **Item added to project** → leave Status unset (sorting queue)
- **Auto-close issue** → disable (issues should be closed manually after verification)

When creating issues: add to board, set Area and Work type, leave Status unset for triage.
When starting work: set Status to **In Progress** and link a PR.
When blocked: set Status to **Blocked** with a comment explaining the dependency.

### Issue updates

Always update the linked GitHub issue when starting work, after significant changes, and before every handoff—even when the code is still local:

- Add a progress comment with the scope, branch/worktree or PR, verification performed, and remaining risks or blockers.
- Keep checklist boxes accurate: check only implemented and verified items, and leave open work unchecked.
- Link the PR when one exists and synchronize the project board **Status** with the semantics above.
- State explicitly when work is uncommitted or has no PR; close the issue only after final verification.

## Common Bug Patterns

- **SQLAlchemy unmapped attributes**: assigning `obj.foo = x` when `foo` isn't a column silently drops the value — no error, nothing persisted
- **Test assertions documenting bugs**: tests that assert broken behavior (`assert x is None  # issue #1234`) must be updated when the bug is fixed
- **Jinja2 `|e` + `or` precedence**: always parenthesize `(a or b)|e`, never `a|e or b|e`
- **Marshmallow 2.x `attribute=` key**: when a schema field uses `attribute="email_address"`, the deserialized data key is `email_address` (the attribute name), NOT the field name (`email`). Example: `CurrentUserSchema` field `email = fields.String(attribute="email_address")` → access via `data["email_address"]`, not `data["email"]`. Marshmallow 3.x changed this behavior.

---

## Project Rules

See `.cursor/rules/` for detailed conventions:

- `git-conventions.mdc` - Commit message format and branch hygiene
- `lean-maintainable.mdc` - Code bar and Ponytail principles
- `project-overview.mdc` - Tech stack and codebase map
- `backend-python.mdc` - Python 3.12 / Flask patterns
- `frontend-ember.mdc` - Ember.js / Glimmer conventions
- `database.mdc` - PostgreSQL / PostGIS / SQLAlchemy
- `api.mdc` - REST API design
- `testing.mdc` - pytest and ember-qunit
- `lessons-learned.mdc` - Environment quirks and fixes
