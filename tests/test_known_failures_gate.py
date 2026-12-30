from __future__ import print_function

import os
import runpy
import xml.etree.ElementTree as ET


GATE_PATH = os.path.join(
    os.path.dirname(__file__),
    "..",
    ".github",
    "scripts",
    "check_known_failures.py",
)
GATE = runpy.run_path(GATE_PATH)
EVALUATE = GATE["evaluate_junit"]
KNOWN_ERROR = GATE["KNOWN_ERROR"]
KNOWN_CLASS = "tests.commands.import_.test_airspace"
KNOWN_NAME = "test_openair_import_blacklist_filter_and_limits"


def _case(name, message=None, classname="tests.example", kind="failure"):
    case = ET.Element("testcase", {"classname": classname, "name": name})
    if message is not None:
        result = ET.SubElement(case, kind, {"message": message})
        result.text = message
    return case


def _suite(*cases):
    failures = sum(case.find("failure") is not None for case in cases)
    errors = sum(case.find("error") is not None for case in cases)
    suite = ET.Element(
        "testsuite",
        {
            "tests": str(len(cases)),
            "failures": str(failures),
            "errors": str(errors),
        },
    )
    for case in cases:
        suite.append(case)
    return suite


def test_known_osgeo_failure_is_nonblocking():
    known, unexpected, problems = EVALUATE(
        _suite(
            _case(KNOWN_NAME, KNOWN_ERROR, KNOWN_CLASS),
            _case("test_passing"),
        ),
        1,
    )

    assert len(known) == 1
    assert unexpected == []
    assert problems == []


def test_new_failure_is_blocking():
    known, unexpected, problems = EVALUATE(
        _suite(
            _case(KNOWN_NAME, KNOWN_ERROR, KNOWN_CLASS),
            _case("test_cors", "AssertionError", "tests.api.cors_test"),
        ),
        1,
    )

    assert len(known) == 1
    assert len(unexpected) == 1
    assert "tests/api/cors_test.py::test_cors" == unexpected[0][0]
    assert problems == []


def test_known_test_with_different_error_is_blocking():
    known, unexpected, problems = EVALUATE(
        _suite(_case(KNOWN_NAME, "AssertionError", KNOWN_CLASS)),
        1,
    )

    assert known == []
    assert len(unexpected) == 1
    assert problems == []


def test_known_test_error_is_blocking():
    known, unexpected, problems = EVALUATE(
        _suite(_case(KNOWN_NAME, KNOWN_ERROR, KNOWN_CLASS, kind="error")),
        1,
    )

    assert known == []
    assert len(unexpected) == 1
    assert problems == []


def test_pytest_collection_failure_is_blocking():
    known, unexpected, problems = EVALUATE(_suite(_case("test_passing")), 2)

    assert known == []
    assert unexpected == []
    assert problems == ["pytest exited with status 2"]


def test_green_suite_is_accepted():
    known, unexpected, problems = EVALUATE(_suite(_case("test_passing")), 0)

    assert known == []
    assert unexpected == []
    assert problems == []


def test_inconsistent_junit_counts_are_blocking():
    suite = _suite(_case("test_passing"))
    suite.set("tests", "2")

    known, unexpected, problems = EVALUATE(suite, 0)

    assert known == []
    assert unexpected == []
    assert problems == ["JUnit declares 2 tests but contains 1 test cases"]
