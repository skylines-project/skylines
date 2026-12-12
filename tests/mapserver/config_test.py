# -*- coding: utf-8 -*-
"""Smoke tests for MapServer configuration files."""

from __future__ import unicode_literals

import os
import re

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
MAPSERVER_DIR = os.path.join(REPO_ROOT, "mapserver")
DOCKERFILE_PATH = os.path.join(REPO_ROOT, "Dockerfile")


def collect_map_files():
    """Collect all .map files in the mapserver directory."""
    map_files = []
    for root, _dirs, files in os.walk(MAPSERVER_DIR):
        for f in files:
            if f.endswith(".map"):
                map_files.append(os.path.join(root, f))
    return map_files


def parse_fontset(fontset_path):
    """Parse a MapServer FONTSET file and return a dict of alias -> path."""
    fonts = {}
    if not os.path.exists(fontset_path):
        return fonts
    with open(fontset_path, "r") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                parts = line.split()
                if len(parts) >= 2:
                    fonts[parts[0]] = parts[1]
    return fonts


def extract_fonts_from_map(map_content):
    """Extract all FONT directives from a .map file."""
    return re.findall(r'FONT\s+"([^"]+)"', map_content)


def extract_symbols_from_map(map_content):
    """Extract all SYMBOL references from a .map file."""
    return re.findall(r"SYMBOL\s+'([^']+)'", map_content)


def parse_symbols_map(symbols_path):
    """Parse symbols.map and return set of defined symbol names."""
    symbols = set()
    if not os.path.exists(symbols_path):
        return symbols
    with open(symbols_path, "r") as f:
        content = f.read()
    for match in re.finditer(r"SYMBOL\s*\n\s*NAME\s+'([^']+)'", content):
        symbols.add(match.group(1))
    return symbols


class TestMapServerConfig(object):
    """Tests for MapServer configuration files."""

    def test_fontset_file_exists(self):
        """FONTSET file referenced in skylines.map must exist."""
        fontset_path = os.path.join(MAPSERVER_DIR, "fonts", "truetype.txt")
        assert os.path.exists(fontset_path), "fonts/truetype.txt must exist"

    def test_fontset_has_required_fonts(self):
        """FONTSET must define all fonts used by layer configs."""
        fontset_path = os.path.join(MAPSERVER_DIR, "fonts", "truetype.txt")
        fonts = parse_fontset(fontset_path)

        all_used_fonts = set()
        for map_file in collect_map_files():
            with open(map_file, "r") as f:
                content = f.read()
            all_used_fonts.update(extract_fonts_from_map(content))

        missing = all_used_fonts - set(fonts.keys())
        assert not missing, "Fonts used but not defined in FONTSET: {}".format(missing)

    def test_symbols_map_exists(self):
        """symbols.map file must exist."""
        symbols_path = os.path.join(MAPSERVER_DIR, "symbols.map")
        assert os.path.exists(symbols_path), "symbols.map must exist"

    def test_symbols_are_defined(self):
        """All SYMBOL references must be defined in symbols.map."""
        symbols_path = os.path.join(MAPSERVER_DIR, "symbols.map")
        defined_symbols = parse_symbols_map(symbols_path)

        all_used_symbols = set()
        for map_file in collect_map_files():
            with open(map_file, "r") as f:
                content = f.read()
            all_used_symbols.update(extract_symbols_from_map(content))

        missing = all_used_symbols - defined_symbols
        assert not missing, "Symbols used but not defined: {}".format(missing)

    def test_mwp_layer_config_exists(self):
        """MWP layer config file must exist."""
        mwp_path = os.path.join(
            MAPSERVER_DIR, "mountain_wave_project", "mountain_wave_project.map"
        )
        assert os.path.exists(mwp_path), "MWP layer config must exist"

    def test_skylines_map_includes_mwp(self):
        """Main skylines.map must include MWP layer."""
        skylines_map = os.path.join(MAPSERVER_DIR, "skylines.map")
        with open(skylines_map, "r") as f:
            content = f.read()
        assert "mountain_wave_project" in content, "skylines.map must include MWP layer"


class TestDockerFontInstall(object):
    """Validate Dockerfile installs fonts required by MapServer."""

    def test_dockerfile_installs_dejavu_fonts(self):
        """
        Dockerfile must install fonts-dejavu-core for MapServer font rendering.

        The MWP layer uses TrueType fonts (FONT "serif" in MWP_Label). The fontset
        (mapserver/fonts/truetype.txt) references DejaVu fonts at
        /usr/share/fonts/truetype/dejavu/. Without fonts-dejavu-core in the Docker
        image, MapServer fails to render these layers, causing HTTP 500 errors.
        """
        with open(DOCKERFILE_PATH, "r") as f:
            dockerfile = f.read()

        assert "fonts-dejavu-core" in dockerfile, (
            "Dockerfile must install fonts-dejavu-core. "
            "MapServer layers using TrueType fonts (e.g., MWP_Label) will fail "
            "with 'no image returned from source WMS' without this package."
        )

    def test_fontset_paths_match_dejavu_package(self):
        """Font paths in FONTSET must match files shipped by fonts-dejavu-core.

        Debian Buster fonts-dejavu-core installs only these six TTFs (oblique /
        italic / condensed variants live in fonts-dejavu-extra). Keep the
        FONTSET limited to this set so the Docker image needs no extra packages.
        """
        # Files shipped by fonts-dejavu-core on debian:buster-slim (Dockerfile).
        dejavu_core_files = frozenset(
            [
                "DejaVuSans.ttf",
                "DejaVuSans-Bold.ttf",
                "DejaVuSerif.ttf",
                "DejaVuSerif-Bold.ttf",
                "DejaVuSansMono.ttf",
                "DejaVuSansMono-Bold.ttf",
            ]
        )
        fontset_path = os.path.join(MAPSERVER_DIR, "fonts", "truetype.txt")
        fonts = parse_fontset(fontset_path)

        assert fonts, "FONTSET must define at least one font"

        dejavu_prefix = "/usr/share/fonts/truetype/dejavu/"
        for alias, path in fonts.items():
            assert path.startswith(dejavu_prefix), (
                "Font '{}' path '{}' must be under {} "
                "(provided by fonts-dejavu-core in Dockerfile)"
            ).format(alias, path, dejavu_prefix)

            basename = os.path.basename(path)
            assert basename in dejavu_core_files, (
                "Font '{}' path '{}' is not shipped by fonts-dejavu-core. "
                "Use one of: {}"
            ).format(alias, path, ", ".join(sorted(dejavu_core_files)))

            # If the package is installed locally (e.g. in Docker), verify the
            # file exists. Skip on hosts without /usr/share/fonts/truetype/dejavu.
            if os.path.isdir(dejavu_prefix):
                assert os.path.isfile(path), (
                    "Font '{}' path '{}' is missing on this host"
                ).format(alias, path)
