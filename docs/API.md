# SkyLines API

This document describes the sign-in, user, settings and account endpoints of the
SkyLines API as they behave today. It was checked against the code in
`skylines/api/` and the tests in `tests/api/`. Flight upload is intentionally
out of scope for this document.

All example users are made-up users from the test suite (`tests/data/users.py`):

| Name | Email | Password | Notes |
| --- | --- | --- | --- |
| John Doe | johnny@doe.com | jane123 | |
| Jane Doe | jane@doe.com | johnny | |
| Max Mustermann | max@mustermann.name | secret123 | |
| Example Manager | manager@somedomain.com | managepass | admin |

## Conventions

- **Paths** are relative to the site root. The API is mounted under `/api`, so
  e.g. the users list is reachable at `/api/users` on the same host that serves
  the frontend.
- **User-Agent required.** Every API request must send a `User-Agent` header,
  otherwise the server responds with `403` and a JSON body whose `message`
  mentions the missing header.
- **Request bodies** are JSON (`Content-Type: application/json`) unless noted
  otherwise. The OAuth endpoints expect form-encoded data instead.
- **Invalid bodies** produce two different `400` responses on the JSON
  endpoints:
  - If the body is not JSON at all (wrong or missing content type),
    `request.get_json()` returns `None` and the endpoint itself responds with
    `400 {"error": "invalid-request"}`.
  - If the body is sent with `Content-Type: application/json` but is malformed
    or empty, `request.get_json()` raises a `400` while the endpoint handles
    the request. With debug off, the response is
    `400 {"message": "The browser (or proxy) sent a request that this server could not understand."}`.
    With debug on, it is
    `400 {"message": "Failed to decode JSON object: <parser detail>"}`, where
    the detail comes from the JSON parser.
- **Error bodies** are JSON. Most endpoints return `{"error": "<code>"}`;
  validation errors add a `fields` map, and framework-level errors such as
  `404` return `{"message": "<description>"}`.
- **CORS**: responses to requests from an allowed origin carry
  `Access-Control-Allow-Origin` and `Access-Control-Allow-Credentials: true`.

## Sign-in (OAuth 2.0)

Sign-in is OAuth 2.0 with a public client (no client secret). There are two
grants on `POST /api/oauth/token`: `password` to obtain a token pair and
`refresh_token` to renew it. `POST /api/oauth/revoke` revokes a refresh token.

### Get a token: `POST /api/oauth/token`

Authentication: none (this is the sign-in). Body is form-encoded.

| Field | Description |
| --- | --- |
| `grant_type` | `password` |
| `username` | the user's email address |
| `password` | the user's password |

Example request:

```
POST /api/oauth/token
Content-Type: application/x-www-form-urlencoded

grant_type=password&username=johnny%40doe.com&password=jane123
```

Example response `200 OK`:

```json
{
  "access_token": "<JWT, abbreviated>",
  "expires_in": 900,
  "token_type": "Bearer",
  "refresh_token": "<refresh token, abbreviated>",
  "scope": ""
}
```

The access token is a signed JWT whose payload contains `user` (the user id),
`exp` (expiry as a unix timestamp), `v` (the user's token version) and `scope`
(the granted scopes, space-separated). The token generator adds `scope`
whenever the OAuth request carries a scopes list, which both grants always do;
since this client defines no scopes, it is an empty string in practice. The
token lifetime is **900 seconds (15 minutes)**. The refresh token is stored
server-side and has no expiry.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "unsupported_grant_type"}` | `grant_type` missing or not `password`/`refresh_token` |
| 400 | `{"error": "invalid_request"}` | `username` or `password` missing |
| 401 | `{"error": "invalid_grant"}` | wrong email/password combination |
| 405 | `{"message": "The method is not allowed for the requested URL."}` | any method other than `POST` |

### Use a token

Send the access token on any endpoint that requires or supports authentication:

- `Authorization: Bearer <access_token>` header, or
- `?access_token=<access_token>` query parameter.

Alternatively, **HTTP Basic auth** with the email address as username and the
password as password works on all endpoints and is checked on every request,
without issuing a token.

An invalid, expired or revoked token yields `401` with
`{"error": "invalid_token", "message": "<description>"}`.

### Refresh a token: `POST /api/oauth/token`

Authentication: none. Body is form-encoded.

| Field | Description |
| --- | --- |
| `grant_type` | `refresh_token` |
| `refresh_token` | a refresh token from a previous response |

Example response `200 OK` (same shape as the password grant; the
`refresh_token` is returned **unchanged**, it is not rotated):

```json
{
  "access_token": "<new JWT, abbreviated>",
  "expires_in": 900,
  "token_type": "Bearer",
  "refresh_token": "<the same refresh token>",
  "scope": ""
}
```

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid_request"}` | `refresh_token` missing |
| 401 | `{"error": "invalid_grant"}` | refresh token unknown or revoked |

### Revoke a token: `POST /api/oauth/revoke`

Authentication: none. Body is form-encoded with a single field `token`.

- Revoking a **refresh token** deletes it; that session can no longer refresh.
  Other sessions (other refresh tokens) of the same user keep working.
- Revoking an **access token** is a no-op: access tokens are stateless JWTs and
  stay valid until they expire.
- The endpoint returns `200 OK` even for unknown or already revoked tokens.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid_request"}` | `token` field missing |

### Session invalidation on password change and recovery

Each user has a `token_version` counter (starts at `0`), embedded as `"v"` in
newly issued access tokens. Changing the password via `POST /api/settings` or
completing a password recovery via `POST /api/users/recover` bumps the counter
and deletes **all** refresh tokens of that user. As a result:

- every previously issued access token is rejected with
  `401 {"error": "invalid_token"}` (a token whose `v` does not match the
  current counter is invalid; a missing `v` counts as `0`),
- every previously issued refresh token is rejected with
  `401 {"error": "invalid_grant"}`.

In other words, a password change or reset signs the user out **everywhere**,
on all devices. Revoking a single refresh token via `/api/oauth/revoke`, on the
other hand, only ends that one session.

## Users

### List users: `GET /api/users`

Authentication: none required (public endpoint).

Query parameters:

| Parameter | Description |
| --- | --- |
| `club` | optional club id; only list members of that club |

Users are ordered by name, case-insensitively. Without the `club` parameter
each entry includes the `club` field; with it, entries contain only `id` and
`name`.

Example response `200 OK`:

```json
{
  "users": [
    {"id": 1, "name": "John Doe", "club": null},
    {"id": 2, "name": "Jane Doe", "club": {"id": 1, "name": "LV Aachen"}}
  ]
}
```

### Register: `POST /api/users`

Authentication: none.

Request fields (JSON):

| Field | Description |
| --- | --- |
| `email` | valid email address, max 255 characters (required) |
| `firstName` | 1–255 characters, stripped (required) |
| `lastName` | 1–255 characters, stripped (required) |
| `password` | at least 6 characters (required) |

Example request:

```json
{
  "email": "hans@example.com",
  "firstName": "Jörg",
  "lastName": "Müller",
  "password": "secret123"
}
```

Example response `200 OK` (the created user in the same shape as
`GET /api/users/<id>` below):

```json
{
  "user": {
    "id": 4,
    "firstName": "Jörg",
    "lastName": "Müller",
    "name": "Jörg Müller",
    "club": null,
    "trackingCallsign": null,
    "trackingDelay": 0,
    "followers": 0,
    "following": 0
  }
}
```

The endpoint does not check whether the email address is already registered;
clients are expected to call `POST /api/users/check-email` first.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid-request"}` | body is not JSON (wrong or missing content type) |
| 422 | `{"error": "validation-failed", "fields": {...}}` | missing or invalid fields; `fields` maps field names to messages |

### View a user: `GET /api/users/<id>`

Authentication: optional.

Example response `200 OK`:

```json
{
  "id": 1,
  "firstName": "John",
  "lastName": "Doe",
  "name": "John Doe",
  "club": null,
  "trackingCallsign": null,
  "trackingDelay": 0,
  "followers": 0,
  "following": 0
}
```

- When you are signed in, the response additionally contains `"followed":
  true|false`, indicating whether **you** follow this user.
- Private fields such as `email` are never included here; use
  `GET /api/settings` for your own data.
- The query parameter `extended` adds three fields:
  - `distanceFlights`: for each distance class (`50km`, `100km`, `300km`,
    `500km`, `700km`, `1000km`), the **earliest-landed** rankable flight that
    reaches at least that distance, plus `largest`, the longest rankable
    flight. Each entry is either `null` or
    `{"id": ..., "scoreDate": "YYYY-MM-DD", "distance": <meters>}`.
  - `stats`: rankable flights of the last 365 days as
    `{"flights": <count>, "distance": <meters>, "duration": <seconds>}`.
  - `takeoffLocations`: list of `[longitude, latitude]` pairs.
- Side effect: when you are signed in, your notifications about this user's
  activity are marked as read.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 404 | `{"message": "..."}` | unknown or malformed user id |

### Delete a user: `DELETE /api/users/<id>`

Authentication: **required**, and the signed-in user must be an admin.
Regular users cannot delete accounts this way (use `DELETE /api/account` for
your own account).

Example response `200 OK`:

```json
{}
```

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 401 | `{"error": "invalid_token", ...}` | not signed in |
| 403 | `{}` | signed in, but not an admin |
| 404 | `{"message": "..."}` | unknown or malformed user id |

Deleting a user also invalidates that user's access and refresh tokens.

### Check email address: `POST /api/users/check-email`

Authentication: optional. Used e.g. by the registration form to validate the
email address while typing.

Request fields (JSON):

| Field | Description |
| --- | --- |
| `email` | the email address to check |

Example response `200 OK`:

```json
{"result": "available"}
```

`result` is one of:

| Value | Meaning |
| --- | --- |
| `available` | no user with this email address exists |
| `unavailable` | a user with this email address exists |
| `self` | the address belongs to the signed-in user making the request |

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid-request"}` | body is missing, not JSON (wrong or missing content type), or an empty object |

### Recover password: `POST /api/users/recover`

Authentication: optional. Two steps share this endpoint; the presence of a
`recoveryKey` field selects step 2.

**Step 1 — request a recovery key.** Request fields (JSON):

| Field | Description |
| --- | --- |
| `email` | the email address of the account to recover |

The server generates a recovery key and emails a recovery link to the user.
Example response `200 OK`:

```json
{}
```

If the signed-in user is an **admin**, no email is sent and the response
contains the recovery link instead:

```json
{"url": "https://skylines.aero/users/recover?key=1a2b3c4d"}
```

(The server currently hardcodes this absolute URL, including the origin.)

Error codes for step 1:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid-request"}` | body is not JSON (wrong or missing content type) |
| 422 | `{"error": "validation-failed", "fields": {...}}` | invalid email field |
| 422 | `{"error": "email-unknown"}` | no user with this email address |
| 503 | `{"error": "mail-service-unavailable"}` | the mail server could not be reached |

**Step 2 — set a new password.** Request fields (JSON):

| Field | Description |
| --- | --- |
| `recoveryKey` | the hexadecimal key from the recovery link |
| `password` | the new password, at least 6 characters |

Example request:

```json
{"recoveryKey": "1a2b3c4d", "password": "new-secret123"}
```

Example response `200 OK`:

```json
{}
```

The recovery key is cleared afterwards, and — like a password change in
settings — **all sessions of the user are revoked** (see "Session invalidation"
above).

Error codes for step 2:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid-request"}` | body is not JSON (wrong or missing content type); checked before the step is dispatched, shared with step 1 |
| 422 | `{"error": "validation-failed", "fields": {...}}` | invalid `recoveryKey`/`password` fields |
| 422 | `{"error": "recovery-key-unknown"}` | no user with this recovery key |

### List followers: `GET /api/users/<id>/followers`

Authentication: optional.

Example response `200 OK`:

```json
{
  "followers": [
    {"id": 2, "name": "Jane Doe", "club": null},
    {"id": 3, "name": "Max Mustermann", "club": null}
  ]
}
```

When you are signed in, each entry additionally contains
`"currentUserFollows": true|false`, indicating whether **you** follow that
follower.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 404 | `{"message": "..."}` | unknown or malformed user id |

### List following: `GET /api/users/<id>/following`

Authentication: optional. Lists the users that the given user follows. Response
shape and `currentUserFollows` behavior are the same as for followers, under
the key `following`:

```json
{
  "following": [
    {"id": 2, "name": "Jane Doe", "club": null}
  ]
}
```

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 404 | `{"message": "..."}` | unknown or malformed user id |

### Follow a user: `GET /api/users/<id>/follow`

> **Note:** this endpoint changes data through a `GET` request and is **likely
> to change** (e.g. move to another method) in the future. Changing it needs
> its own issue because it affects the frontend and other clients.

Authentication: **required**. Makes the signed-in user follow the given user
and creates a notification for the followed user.

Edge-case behavior, verified against the code: the follow **relation** is not
duplicated — following yourself or following someone you already follow adds
no new relation. However, the follower **event and notification are created
unconditionally**, so a self-follow or a repeat follow still produces a new
event and notification (a self-follow notifies yourself). This side effect
looks unintended and may change; no test covers it.

Example response `200 OK`:

```json
{}
```

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 401 | `{"error": "invalid_token", ...}` | not signed in |
| 404 | `{"message": "..."}` | unknown or malformed user id |

### Unfollow a user: `GET /api/users/<id>/unfollow`

> **Note:** like follow, this endpoint changes data through `GET` and is
> **likely to change** in the future.

Authentication: **required**. Removes the follow relation if it exists.

Example response `200 OK`:

```json
{}
```

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 401 | `{"error": "invalid_token", ...}` | not signed in |
| 404 | `{"message": "..."}` | unknown or malformed user id |

## Settings

All settings endpoints require authentication and operate on the signed-in
user.

### Read settings: `GET /api/settings`

Authentication: **required**.

Example response `200 OK`:

```json
{
  "email": "johnny@doe.com",
  "firstName": "John",
  "lastName": "Doe",
  "name": "John Doe",
  "club": {"id": 1, "name": "LV Aachen"},
  "trackingCallsign": "JD",
  "trackingDelay": 5,
  "trackingKey": "1E240",
  "distanceUnit": 2,
  "speedUnit": 0,
  "liftUnit": 1,
  "altitudeUnit": 1,
  "followers": 0,
  "following": 0
}
```

`trackingKey` is the user's live-tracking key as an uppercase hexadecimal
string. The unit fields are integers indexing into these lists:

| Field | Values | Default |
| --- | --- | --- |
| `distanceUnit` | 0 = m, 1 = km, 2 = NM, 3 = mi | 1 (km) |
| `speedUnit` | 0 = m/s, 1 = km/h, 2 = kt, 3 = mph | 1 (km/h) |
| `liftUnit` | 0 = m/s, 1 = kt, 2 = ft/min | 0 (m/s) |
| `altitudeUnit` | 0 = m, 1 = ft | 0 (m) |

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 401 | `{"error": "invalid_token", ...}` | not signed in or invalid token |

### Update settings: `POST /api/settings`

Authentication: **required**. All fields are optional; only the sent fields are
updated.

Request fields (JSON):

| Field | Description |
| --- | --- |
| `email` | valid email address, max 255 characters |
| `firstName` | 1–255 characters, stripped |
| `lastName` | 1–255 characters, stripped |
| `trackingCallsign` | max 5 characters, stripped |
| `trackingDelay` | integer, 0–60 (minutes) |
| `distanceUnit`, `speedUnit`, `liftUnit`, `altitudeUnit` | integers, see the table above |
| `clubId` | club id, or `null` to leave; the current owner must hand over or disband first |
| `password` | new password, at least 6 characters; requires `currentPassword` |
| `currentPassword` | the current password, required when changing the password |

Example request:

```json
{
  "firstName": "Jörg",
  "lastName": "Müller",
  "email": "joerg@example.com",
  "trackingCallsign": "JM1",
  "trackingDelay": 15,
  "distanceUnit": 2,
  "speedUnit": 0,
  "liftUnit": 1,
  "altitudeUnit": 1
}
```

Example response `200 OK`:

```json
{}
```

Side effects:

- Changing `password` revokes **all sessions** of the user (see "Session
  invalidation" above) and clears any outstanding recovery key.
- Changing `clubId` creates a club-join event and assigns the new club to all
  of the user's flights that had no club yet. Leaving the club (`clubId:
  null`) creates no event. A current club owner cannot leave or switch clubs
  before handing over ownership or disbanding; on that error, no sent fields
  are applied.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid-request"}` | body is not JSON (wrong or missing content type) |
| 401 | `{"error": "invalid_token", ...}` | not signed in or invalid token |
| 403 | `{"error": "wrong-password"}` | `currentPassword` does not match |
| 422 | `{"error": "validation-failed", "fields": {...}}` | invalid field values |
| 422 | `{"error": "email-exists-already"}` | another user already uses this email address |
| 422 | `{"error": "current-password-missing"}` | `password` sent without `currentPassword` |
| 422 | `{"error": "unknown-club"}` | `clubId` does not exist |
| 422 | `{"error": "owner-must-transfer"}` | current club owner tried to leave or switch clubs |

### Check password: `POST /api/settings/password/check`

Authentication: **required**. Lets the client verify the current password
before showing password-changing UI.

Request fields (JSON):

| Field | Description |
| --- | --- |
| `password` | the password to check |

Example response `200 OK`:

```json
{"result": true}
```

A wrong password is **not** an error; the response is `200` with
`{"result": false}`.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid-request"}` | body is missing, not JSON (wrong or missing content type), or an empty object |
| 401 | `{"error": "invalid_token", ...}` | not signed in or invalid token |

### Create a new tracking key: `POST /api/settings/tracking/key`

Authentication: **required**. Generates a new random live-tracking key and
replaces the old one. No request body.

Example response `200 OK`:

```json
{"key": "1E240"}
```

`key` is the new tracking key as an uppercase hexadecimal string.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 401 | `{"error": "invalid_token", ...}` | not signed in or invalid token |

## Account

### Delete your own account: `DELETE /api/account`

Authentication: **required**. Deletes the signed-in user's account. Unlike
`DELETE /api/users/<id>`, this needs no admin rights, but the current password
must be supplied.

Request fields (JSON):

| Field | Description |
| --- | --- |
| `password` | the current password (required) |

Example request:

```json
{"password": "jane123"}
```

Example response `200 OK`:

```json
{}
```

The account's access and refresh tokens stop working immediately after
deletion.

Error codes:

| Status | Body | Cause |
| --- | --- | --- |
| 400 | `{"error": "invalid-request"}` | body is not JSON (wrong or missing content type) |
| 400 | `{"error": "password-missing"}` | no `password` field sent |
| 401 | `{"error": "invalid_token", ...}` | not signed in or invalid token |
| 403 | `{"error": "wrong-password"}` | password does not match |
