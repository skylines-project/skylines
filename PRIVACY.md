# Privacy Policy

Last updated: 2027-01-01

## Controller and contact

SkyLines is operated by **Philipp Wollschlegel**, who is the controller for the
personal data described in this policy.

Privacy questions and requests can be sent to
[folken@kabelsalat.ch](mailto:folken@kabelsalat.ch).

This policy applies to `skylines.aero`, its API, and its live-tracking services.
It describes the rights available under the Swiss Federal Act on Data
Protection (FADP) and, where applicable, the EU General Data Protection
Regulation (GDPR).

## Data classification and retention

SkyLines stores account data, user-uploaded flights, optional live-tracking
positions, and technical operational data. Public profile and flight content
can be visible to anyone; do not upload information you are not comfortable
sharing.

The lifetimes below are the approved SkyLines retention policy. All automated
retention windows are **rolling UTC age windows**, not calendar-day or midnight
cutoffs. Existing cleanup jobs run in hardened, non-root Docker Compose timer
containers.

The status column distinguishes controls that are already enforced from
retention definitions whose technical rollout is still pending. Pending items
are described honestly rather than presented as active controls.

| Category | Data and sensitivity | Approved lifetime | Status on 2027-01-01 |
| --- | --- | --- | --- |
| Account profile and credentials | Email address, name, salted password hash, settings, tracking key, login time, club and follower relationships | Active account lifetime. Unverified signups: **7 days**. Owned data is erased on account deletion, subject to backup expiry | Account deletion exists, but complete ownership and residual-data cleanup is pending in [#2652](https://github.com/skylines-project/skylines/issues/2652). Unverified-signup expiry is pending in [#2653](https://github.com/skylines-project/skylines/issues/2653). Login time is updated on password grant |
| Account IP addresses | `created_ip`, `recover_ip`, and `login_ip` | **24 hours** rolling UTC | Recovery IP clearing is enforced with the recovery-key TTL. Registration and login IP cleanup is defined but not yet automated; login IP is updated on password grant |
| Authentication tokens and browser session | OAuth access/refresh tokens and the Ember Simple Auth browser session | Access tokens: **15 minutes**. Refresh tokens: at most **30 days**, with expired rows deleted hourly. Browser copies remain until logout, token expiry, or site-data clearing; the fallback cookie is a browser-session cookie | Server-side expiry and cleanup are enforced. Ember Simple Auth uses `localStorage` key `ember_simple_auth-session`, with a cookie fallback |
| Uploaded flights and IGC files | Raw IGC files on disk and in `igc_files`, flight metadata and geometry, phases, chunks, meetings, and stored WeGlide responses | Until the user deletes the flight or account; active accounts and their uploaded flights may be retained permanently | User/admin deletion and disk-file cleanup exist. Complete cascades for residual flight, comment, and club references are pending in [#2652](https://github.com/skylines-project/skylines/issues/2652) |
| Comments and community content | Flight comments, clubs, follower relationships, and pilot/copilot free-text names | Until the relevant comment, club, flight, or account is deleted; residual account references are erased or anonymized on account deletion | Comment text, some pilot references, and club ownership can currently survive account deletion. Cleanup is pending in [#2652](https://github.com/skylines-project/skylines/issues/2652); comment-deletion UI remains part of [#2630](https://github.com/skylines-project/skylines/issues/2630) |
| Activity feed | `events` and `notifications`, including actor, recipient, flight, and message metadata | **90 days** rolling UTC | Defined but not yet automated; entries currently accumulate until related account or flight deletion |
| Live tracking | Position/fix data and source IPs; session start/finish IPs, client, device, GPS, and aircraft metadata | Fixes and finished sessions: **48 hours** rolling UTC. Partition dropping can make fix retention effectively **48–72 hours**. Active sessions: **48 hours after last activity** | Fix and finished-session cleanup is enforced. Finished-session cleanup currently uses creation time; active-session last-activity expiry is defined but not yet implemented |
| Application and infrastructure logs | Caddy, Gunicorn/Flask, Celery, UDP tracking, PostgreSQL, MapProxy, host, and Docker logs, including IPs, user IDs, request paths, error payloads, pilot names, and locations where present | **7 days** rolling UTC for every listed log type, with rotation. Personal fields must be redacted when no longer needed for security or operations and deleted with the log by day 7 | Defined but not yet enforced uniformly. Rotation currently depends on host configuration; UDP tracking logs can contain source IP, pilot name, and location. Sentry is not currently used |
| Backups and operational copies | PostgreSQL backups, IGC-file archives, and isolated release-QA database copies | **30 days** rolling UTC. Backups must be encrypted and access-controlled; account erasure propagates as affected copies expire | Defined but not yet fully implemented. Current documented backups are manual, and automated encryption/retention is pending in [#2633](https://github.com/skylines-project/skylines/issues/2633). Existing copies can retain deleted data until removed or expired |
| Account and recovery email | Email address, account messages, recovery link, and the requesting IP included in recovery email | SkyLines recovery records: **24 hours**. Mailbox and SMTP-provider copies follow the provider's retention schedule | SMTP delivery is active. SkyLines does not control retention in the recipient's mailbox or the configured mail provider |

## Public visibility and privacy choices

- Public profiles can include name, club, tracking callsign, and follower
  counts. Email addresses are not included in public profile responses; they
  are available in the account owner's settings data.
- New flight uploads start as private and become public during verification.
  Flight privacy levels are public, link-only, and private. Public content can
  be copied and redistributed by others.
- **Raw IGC warning:** `/files/<filename>` currently serves raw files without
  authentication or a flight-privacy check. Treat raw file URLs as potentially
  public, including URLs associated with private flights.
- Recent live-tracking positions can be publicly visible through the live API.
  Tracking data is retained according to the schedule above.
- WeGlide export is opt-in per upload. When enabled, SkyLines sends the IGC
  file, WeGlide user ID, and date of birth to WeGlide. Leave it disabled for
  uploads you do not want to share with WeGlide.

## Third-party processors

The following providers receive data when the corresponding feature is used.
Their own privacy policies govern copies they retain; SkyLines does not control
those copies. Each entry notes whether the flow is default-on or opt-in.

### Map and terrain tiles (requested by the browser)

Map tiles are requested **directly by the visitor's browser** from the
provider. The provider sees the visitor's IP address, browser request headers,
and the requested map area and zoom level. No SkyLines account data, flight
data, or session cookies are included in these requests. The base-layer choice
is stored in a `base_layer` cookie in the visitor's browser.

| Provider | Used for | Data sent | Activation |
| --- | --- | --- | --- |
| OpenTopoMap (`tile.opentopomap.org`) | "OpenTopoMap" relief base map (map data © OpenStreetMap contributors; SRTM elevation © Viewfinder Panoramas) | IP address, requested tiles | **Default-on** — this is the default base layer |
| OpenStreetMap (`tile.openstreetmap.org`) | "OpenStreetMap" base map | IP address, requested tiles | Opt-in — only when selected in the layer switcher |
| Esri ArcGIS Online (`server.arcgisonline.com`) | "Satellite" imagery base map | IP address, requested tiles | Opt-in — only when selected in the layer switcher |
| Cesium ion (`ion.cesium.com`) | 3D globe terrain (Cesium World Terrain, asset ID 1) | IP address, requested terrain tiles; requests authenticate with a public access token embedded in the SkyLines JavaScript bundle | Opt-in — only after clicking the 3D button on a flight or tracking page |

Selecting the "Empty" base layer disables external base-map requests.

### Self-hosted map and elevation data (no third-party requests)

- **MapProxy and MapServer** run inside the SkyLines deployment and serve the
  airspace (© OpenAIP), airport, and Mountain Wave Project overlay layers
  under `/mapproxy`. MapProxy has **no external upstream configured**; these
  tile requests never leave the SkyLines servers.
- **Elevation data** (SRTM) is downloaded once at setup from
  [Viewfinder Panoramas](https://viewfinderpanoramas.org/) and stored in a
  local PostGIS raster table. This is a one-time administrative import: no
  user data is sent, and no runtime requests go to Viewfinder Panoramas.

### WeGlide (opt-in flight export)

- WeGlide export is **opt-in per upload** and disabled by default.
- When enabled, the SkyLines **server** sends the raw IGC file, the user's
  WeGlide user ID, and date of birth to `https://api.weglide.org/v1/igcfile`.
  This is a server-to-server request: WeGlide sees the SkyLines server's IP
  address, not the visitor's.
- The HTTP status and JSON response are stored with the uploaded flight
  (`igc_files.weglide_status`, `igc_files.weglide_data`) and retained
  according to the uploaded-flights row in the retention table above.
- WeGlide's own privacy policy governs the copy it retains.

### Live tracking ingest (inbound only)

- SkyLines exposes a LiveTrack24-compatible endpoint (`/track.php`,
  `/client.php`) so that tracking devices and apps can push position fixes
  **to** SkyLines using the user's tracking key. This flow is inbound only;
  SkyLines does not send tracking data to LiveTrack24.

### Email, TLS, and code hosting

- **Configured SMTP relay:** delivers account and recovery email. Recovery
  email includes the requesting IP address.
- **Let's Encrypt:** is used for certificate issuance and renewal when
  automatic TLS is enabled (`SITE_ADDRESS` set to a public hostname).
- **GitHub, GHCR, and GitHub Actions:** process source code, user-submitted
  issues, CI metadata, and container-registry data. The SkyLines application
  itself sends no user data to GitHub at runtime. Do not include sensitive
  personal data in public issues or reports.

### Audited services not in use

The following services were audited for this policy and are **not integrated**
in the current codebase; no data is sent to them:

- **Bing Maps** — not used; no Bing maps, tiles, or keys exist in the codebase.
- **Mapbox** — not used; no Mapbox maps, tiles, or keys exist in the codebase.
- **maps-for-free.com** — not used; elevation data comes from Viewfinder
  Panoramas (see above).
- **Sentry** — not used; no Sentry DSN or SDK is configured in the backend,
  frontend, or Docker Compose files, and no error data is transmitted to
  third-party error-reporting services.

## Security

SkyLines uses HTTPS in production, salted password hashes, short-lived access
tokens, and hardened cleanup containers. No transmission or storage method is
completely secure. Automated encrypted backups and uniform log redaction are
retention-policy requirements whose rollout status is listed above.

## Your rights

Where applicable under the FADP or GDPR, you may request access, correction,
deletion, restriction of processing, data portability, or objection to
processing. You may also withdraw consent for optional processing such as
WeGlide export and lodge a complaint with the Swiss Federal Data Protection and
Information Commissioner (FDPIC) or your local supervisory authority.

Self-service account deletion is available, but the residual-data limitations
listed above still apply. For a machine-readable export or help with residual
data, contact [folken@kabelsalat.ch](mailto:folken@kabelsalat.ch). We may need
to verify your identity before completing a request.

## Policy updates

The current policy is published at `/privacy` and in the SkyLines source
repository. Material changes will update the date at the top of this document.
