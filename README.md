# SkyLines

[![CI](https://github.com/skylines-project/skylines/actions/workflows/ci.yml/badge.svg)](https://github.com/skylines-project/skylines/actions/workflows/ci.yml)

*SkyLines* is a web platform where pilots can share their flights with others
after, or even during flight via live tracking.  *SkyLines* is a sort of social
network for pilots including rankings, statistics and other interesting
features.  Most of all *SkyLines* is truly open in all regards compared to
other similar platforms.

*SkyLines* has started development in 2012 as a spin-off from the popular
[XCSoar](https://xcsoar.org/) glide computer. Internally *SkyLines* is still
sharing some code with XCSoar in the algorithmic areas and is providing the
base for XCSoar's live tracking functionalities.

*SkyLines* is far from finished yet, but it has been running in production for
quite some time now. You can reach the official server at
<https://skylines.aero>.

## Getting Started

### Docker (recommended)

The easiest way to run SkyLines is with Docker Compose:

```bash
git clone https://github.com/skylines-project/skylines.git
cd skylines
docker compose up --build
```

Open <http://localhost/> to see the app.

**Documentation:**
- [INSTALL.docker.md](INSTALL.docker.md) — Development setup with Docker
- [docs/DEPLOY.docker.md](docs/DEPLOY.docker.md) — Production deployment guide

### Manual Installation

For native installation without Docker, see the legacy guides:
- [INSTALL.md](INSTALL.md)
- [INSTALL.vagrant.md](INSTALL.vagrant.md)
- [INSTALL.mapserver.md](INSTALL.mapserver.md)

## Tech Stack

* [PostgreSQL](https://www.postgresql.org/) database with
  [PostGIS 2.x](https://postgis.net/) extension
* [Flask](https://flask.palletsprojects.com/) web application microframework for Python
* [SQLAlchemy](https://www.sqlalchemy.org/) ORM framework with
  [GeoAlchemy 2](https://geoalchemy-2.readthedocs.org) extension
* [Ember.js](https://emberjs.com/) frontend framework
* [gevent](https://www.gevent.org/) coroutine-based network library for Python (used for
  the live tracking server)

## Contact and Contributing

Follow news on [Facebook](https://www.facebook.com/skylines.project) and
[Twitter](https://twitter.com/skylinesproject).

Bugs and feature requests can be submitted on
[GitHub Issues](https://github.com/skylines-project/skylines/issues). New ideas
can also be discussed in the
[Wiki](https://github.com/skylines-project/skylines/wiki) first.

Patches should be submitted using
[Pull Requests](https://github.com/skylines-project/skylines/pulls).

Here are a few guidelines for creating patches:

- patches should be self-contained
- patches should be self-documenting
  (add a good description on what is changed, and why you are changing it)
- write one patch for one change

### Pre-commit Hooks

Install [pre-commit](https://pre-commit.com/) hooks to catch common issues before CI:

    $ pre-commit install
    $ pre-commit install --hook-type commit-msg

## License

This project is licensed under the [GNU Affero General Public License v3.0 or later](https://www.gnu.org/licenses/agpl-3.0.html) (SPDX: `AGPL-3.0-or-later`).

You can find the full license text in the [LICENSE](LICENSE) file.
