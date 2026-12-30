#!/usr/bin/env python3
"""Allow only the nine authorized legacy-airspace osgeo failures."""

from __future__ import print_function

import argparse
import sys
import xml.etree.ElementTree as ET

KNOWN_ERROR = "ModuleNotFoundError: No module named 'osgeo'"
KNOWN_NODE_IDS = (
    "tests/commands/import_/test_airspace.py::test_openair_import_blacklist_filter_and_limits",
    "tests/commands/import_/test_airspace.py::test_openair_reimport_replaces_country",
    "tests/commands/import_/test_airspace.py::test_sua_import_type_mapping_and_nonascii",
    "tests/commands/import_/test_airspace.py::test_invalid_openair_keeps_old_airspaces",
    "tests/commands/import_/test_airspace.py::test_invalid_sua_keeps_old_airspaces",
    "tests/commands/import_/test_airspace.py::test_blacklisted_only_keeps_old_airspaces",
    "tests/commands/import_/test_airspace.py::test_save_failure_after_delete_rolls_back",
    "tests/commands/import_/test_airspace.py::test_list_continues_after_invalid_country",
    "tests/commands/import_/test_airspace.py::test_local_temp_file_kept_downloaded_folder_removed",
)


def _node_key(node_id):
    path, name = node_id.split("::", 1)
    return path[:-3].replace("/", "."), name


# pytest JUnit reports these function tests as dotted classname plus name.
KNOWN_FAILURES = frozenset(_node_key(node_id) for node_id in KNOWN_NODE_IDS)


def _case_key(case):
    return case.get("classname", ""), case.get("name", "")


def _display_name(case):
    classname, name = _case_key(case)
    module, separator, class_name = classname.rpartition(".")
    if separator and class_name.startswith("Test"):
        return "%s.py::%s::%s" % (
            module.replace(".", "/"),
            class_name,
            name,
        )
    return "%s.py::%s" % (classname.replace(".", "/"), name)


def evaluate_junit(root, pytest_exit_code):
    """Return (known failures, unexpected failures, gate problems)."""
    cases = list(root.iter("testcase"))
    known = []
    unexpected = []
    problems = []

    for case in cases:
        for result in case:
            if result.tag not in ("failure", "error"):
                continue
            message = result.get("message", "")
            item = (_display_name(case), message)
            if (
                result.tag == "failure"
                and _case_key(case) in KNOWN_FAILURES
                and message.strip() == KNOWN_ERROR
            ):
                known.append(item)
            else:
                unexpected.append(item)

    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    if suites:
        declared_tests = sum(int(suite.get("tests", "0")) for suite in suites)
        declared_failures = sum(
            int(suite.get("failures", "0")) + int(suite.get("errors", "0"))
            for suite in suites
        )
        if declared_tests != len(cases):
            problems.append(
                "JUnit declares %d tests but contains %d test cases"
                % (declared_tests, len(cases))
            )
        if declared_failures != len(known) + len(unexpected):
            problems.append(
                "JUnit declares %d failures/errors but contains %d"
                % (declared_failures, len(known) + len(unexpected))
            )

    if not cases:
        problems.append("JUnit report contains no test cases")
    if pytest_exit_code not in (0, 1):
        problems.append("pytest exited with status %d" % pytest_exit_code)
    elif pytest_exit_code == 0 and (known or unexpected):
        problems.append("pytest exited successfully despite JUnit failures")
    elif pytest_exit_code == 1 and not (known or unexpected):
        problems.append("pytest failed without a JUnit failure detail")

    return known, unexpected, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("junit_xml")
    parser.add_argument("--pytest-exit-code", type=int, required=True)
    args = parser.parse_args(argv)

    try:
        root = ET.parse(args.junit_xml).getroot()
    except (ET.ParseError, IOError, OSError) as error:
        print("Unable to read JUnit report: %s" % error, file=sys.stderr)
        return 1

    known, unexpected, problems = evaluate_junit(root, args.pytest_exit_code)
    print("Known non-blocking osgeo failures: %d" % len(known))
    for name, message in known:
        print("  KNOWN %s -- %s" % (name, message))
    print("Unexpected failures: %d" % len(unexpected))
    for name, message in unexpected:
        print("  UNEXPECTED %s -- %s" % (name, message.splitlines()[0]))
    for problem in problems:
        print("  GATE ERROR %s" % problem)

    if unexpected or problems:
        print("CI gate failed; only the exact nine osgeo failures are allowed")
        return 1
    print("CI gate passed; no failure outside the authorized allowlist")
    return 0


if __name__ == "__main__":
    sys.exit(main())
