# -*- coding: utf-8 -*-
import re

_HEADING_RE = re.compile(r"^##\s+\[([^\]]+)\](?:\s*-\s*(.+))?\s*$")
_BULLET_RE = re.compile(r"^-\s+(.+)$")


def parse_latest_release(content, max_items=3):
    """Return the first Keep a Changelog release section.

    :param unicode|str content: full CHANGELOG.md text
    :param int max_items: maximum bullet points to include
    :returns: dict with ``title`` and ``items``, or ``None``
    """
    title = None
    items = []
    in_section = False

    for line in content.splitlines():
        heading = _HEADING_RE.match(line)
        if heading:
            if in_section:
                break

            version = heading.group(1).strip()
            date = (heading.group(2) or "").strip()
            if date:
                title = u"{0} — {1}".format(version, date)
            else:
                title = version
            in_section = True
            continue

        if not in_section:
            continue

        bullet = _BULLET_RE.match(line)
        if bullet:
            items.append(bullet.group(1).strip())
            if len(items) >= max_items:
                break

    if not title:
        return None

    return {u"title": title, u"items": items}
