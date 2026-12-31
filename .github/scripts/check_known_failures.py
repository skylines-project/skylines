#!/usr/bin/env python3
"""Fail on any test failure; no failures are allowlisted."""

import argparse
import sys
import xml.etree.ElementTree as ET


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
    """Return (failures, gate problems)."""
    cases = list(root.iter("testcase"))
    failures = []
    problems = []

    for case in cases:
        for result in case:
            if result.tag not in ("failure", "error"):
                continue
            failures.append((_display_name(case), result.get("message", "")))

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
        if declared_failures != len(failures):
            problems.append(
                "JUnit declares %d failures/errors but contains %d"
                % (declared_failures, len(failures))
            )

    if not cases:
        problems.append("JUnit report contains no test cases")
    if pytest_exit_code not in (0, 1):
        problems.append("pytest exited with status %d" % pytest_exit_code)
    elif pytest_exit_code == 0 and failures:
        problems.append("pytest exited successfully despite JUnit failures")
    elif pytest_exit_code == 1 and not failures:
        problems.append("pytest failed without a JUnit failure detail")

    return failures, problems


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

    failures, problems = evaluate_junit(root, args.pytest_exit_code)
    print("Failures: %d" % len(failures))
    for name, message in failures:
        print("  FAILURE %s -- %s" % (name, message.splitlines()[0]))
    for problem in problems:
        print("  GATE ERROR %s" % problem)

    if failures or problems:
        print("CI gate failed; no test failures are allowed")
        return 1
    print("CI gate passed; no test failures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
