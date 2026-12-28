# Releasing SkyLines

## Versioning Policy

SkyLines uses [Semantic Versioning](https://semver.org/) starting at `v0.2.0`:

- **Major** (`X.0.0`): Breaking API or data changes
- **Minor** (`0.X.0`): New features, backwards-compatible
- **Patch** (`0.0.X`): Bug fixes, backwards-compatible

The `v1.0.0` release is reserved for after privacy and security hardening milestones are complete.

## Release Checklist

1. **Bump version** in both files (must match):
   - `skylines/__about__.py`: `__version__ = "X.Y.Z"`
   - `ember/package.json`: `"version": "X.Y.Z"`

2. **Update `CHANGELOG.md`**: move items from the Unreleased / upcoming section
   into a new `## [X.Y.Z] - YYYY-MM-DD` release heading. Keep the tone
   pilot-facing (what users and self-hosters notice); skip internal CI/tooling churn.

3. **Commit and push** to `master`:

   ```bash
   git add skylines/__about__.py ember/package.json CHANGELOG.md
   git commit -m "Release: Bump version to X.Y.Z"
   git push origin master
   ```

4. **Verify release candidate against a production database copy** (required gate):
   - Run the release candidate (built from `master`) against a fresh copy of the production database
   - Execute `alembic upgrade head` and verify migrations succeed
   - Run cleanup/maintenance jobs if applicable
   - Perform API and UI smoke tests

   **Security/GDPR guardrails:**
   - Keep the prod DB clone strictly on the trusted host (never in CI, laptops, or shared artifacts)
   - Run verification with outbound side effects disabled: set `MAIL_SUPPRESS_SEND=True` or use a dummy SMTP server, and disable WeGlide upload so real users cannot be emailed or duplicate flights pushed
   - Drop the scratch DB copy immediately after verification passes

5. **Create and push an annotated tag**:

   ```bash
   git tag -a vX.Y.Z -m "SkyLines X.Y.Z"
   git push origin vX.Y.Z
   ```

6. **Wait for CI** to build and publish:
   - Docker image pushed to `ghcr.io/skylines-project/skylines:X.Y.Z`
   - GitHub Release created with auto-generated notes

## v0.4.0 Release Notes

The `migrate` service runs `db grant_mapserver` on every deploy, so the first
v0.4.0 deploy automatically revokes `CREATE ON SCHEMA public FROM PUBLIC`. The
QA prod-clone gate verifies this — run `\dn+ public` and confirm the access
privileges show `=U/skylines` (USAGE only, no C for CREATE on PUBLIC).

## Tag Protection

Protect `v*` tags via a GitHub tag ruleset to prevent accidental deletion or force-pushes:

1. Go to **Settings > Rules > Rulesets**
2. Create a new **Tag ruleset**
3. Set target pattern: `v*`
4. Enable: **Restrict deletions**, **Restrict force pushes**, **Require linear history**

## Production Deployments

Pin production deployments to immutable image references:

```yaml
# Preferred: digest-pinned (immutable)
image: ghcr.io/skylines-project/skylines@sha256:abc123...

# Alternative: short-SHA tag
image: ghcr.io/skylines-project/skylines:sha-abc1234
```

Avoid using `latest` or bare version tags in production as they are mutable.

### Deploy Script

Use `scripts/deploy.sh` for pull-based deployments:

```bash
./scripts/deploy.sh sha256:0123456789abcdef...
```

The script validates the digest format, pulls and verifies the image, rolls out
app services with health checks, restarts Caddy, and prints a rollback command.
Changes to `db` or `redis` configuration are not rolled out by the script and
need a planned restart in a maintenance window. See
[DEPLOY.docker.md](DEPLOY.docker.md#using-the-deploy-script-recommended) for
full usage.
