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
