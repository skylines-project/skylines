# Changelog

All notable user-facing changes to SkyLines are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.4.0] - 2026-12-31

### Added

- Club owners and site admins can hand over clubs to current members, remove members, and disband clubs without deleting pilot accounts or flights
- Club owners must hand over or disband a club before leaving it or switching to another club
- The 3D map can be panned, tilted, and zoomed with on-screen buttons, mouse, and keyboard controls
- National CUP airfield waypoint importer with atomic imports
- Airspace files are now read from OpenAIP as the sole source

### Changed

- Only the current owner and site admins can edit club details; ordinary members can no longer edit them, and a club without a current owner needs a site admin to assign one
- The backend runs on Python 3.12 with Celery 5; drain the Celery 3 queue before upgrading as described in the deployment runbook
- QNH altitudes are rounded instead of truncated, matching the previous fixed-point behaviour
- Facebook and Twitter share buttons removed; the GitHub mark is updated to the current logo
- Legacy OpenAir/SUA airspace refreshes raise `ImportError` on Python 3.12 until [#2802](https://github.com/skylines-project/skylines/issues/2802) is implemented; failed imports preserve existing rows

### Fixed

- Flights widget links work on sites that embed the widget
- Flights widget shows the IGC registration when a flight has none
- Upload form includes the current user in the pilot selection and selects them by default
- Clicking the nav Upload button resets a previous upload result instead of showing a stale or duplicate result
- Search `type:` and `id:` filters no longer return an error
- `GET /api/users?club=` with an empty or non-integer club parameter no longer returns HTTP 500
- The open map layer switcher no longer covers the play, fullscreen, and 3D buttons on the flight page
- Live tracking club traffic no longer shows pilots without a club to each other
- LiveTrack24 fixes without a position no longer trigger an elevation lookup
- MWP import saves the country code and vertical speed
- WELT2000 import handles airport names with umlauts on Python 3
- A failed airspace import no longer leaves the country without airspaces
- Batch of verified frontend form and reactivity bugs
- XCSoar triangle closing-pair validation: traces no longer end before the third turnpoint

### Security

- Fixed reflected XSS in the flights widget `table_class` and `callback` parameters
- OAuth sessions are revoked on password change and reset
- OAuth access tokens shortened to 15 minutes; refresh tokens expire after 30 days
- PostgreSQL: revoked CREATE on schema public from PUBLIC for the mapserver role

## [0.3.2] - 2026-12-28

### Fixed

- The header no longer shows you as logged in after you log out
- The map layer switcher can be closed again, shows a thumbnail for each layer, and lists the default map first

## [0.3.1] - 2026-12-28

### Fixed

- Esri World Imagery tiles load correctly again
- OpenTopoMap tiles load correctly again
- Live barogram bounds no longer jump unexpectedly during flight tracking

## [0.3.0] - 2026-12-12

### Added

- App version is shown in the footer and links to the new changelog page
- What’s New summary on the home page, taken from the latest changelog release

## [0.2.1] - 2026-12-12

### Added

- Register link in the top navigation for logged-out visitors

### Fixed

- License page works again in production
- Mountain Wave Project and weather map labels render properly again
- Password recovery and map attribution links use HTTPS
- Tracking setup page: updated XCSoar instructions and removed the obsolete SkyLines Tracker app
- Removed the misleading “error was reported to developers” notice on error pages
- Community link now points to GitHub Discussions

## [0.2.0] - 2026-12-12

### Fixed

- Live tracking no longer breaks when a flight crosses midnight UTC
- Flight upload and contest analysis handle UTC midnight correctly
- Mountain Wave Project map tiles work again
- Flight pages return a clear error when an IGC file is missing instead of failing hard
- Team page under About works again in production
- Search results stay in a stable order when scores are tied
