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


def test_any_failure_is_blocking():
    failures, problems = EVALUATE(
        _suite(
            _case("test_cors", "AssertionError", "tests.api.cors_test"),
            _case("test_passing"),
        ),
        1,
    )

    assert len(failures) == 1
    assert "tests/api/cors_test.py::test_cors" == failures[0][0]
    assert problems == []


def test_error_kind_is_blocking():
    failures, problems = EVALUATE(
        _suite(
            _case("test_cors", "AssertionError", "tests.api.cors_test", kind="error")
        ),
        1,
    )

    assert len(failures) == 1
    assert problems == []


def test_pytest_collection_failure_is_blocking():
    failures, problems = EVALUATE(_suite(_case("test_passing")), 2)

    assert failures == []
    assert problems == ["pytest exited with status 2"]


def test_green_suite_is_accepted():
    failures, problems = EVALUATE(_suite(_case("test_passing")), 0)

    assert failures == []
    assert problems == []


def test_pytest_success_despite_failures_is_blocking():
    failures, problems = EVALUATE(
        _suite(_case("test_cors", "AssertionError", "tests.api.cors_test")), 0
    )

    assert len(failures) == 1
    assert problems == ["pytest exited successfully despite JUnit failures"]


def test_pytest_failure_without_detail_is_blocking():
    failures, problems = EVALUATE(_suite(_case("test_passing")), 1)

    assert failures == []
    assert problems == ["pytest failed without a JUnit failure detail"]


def test_inconsistent_junit_counts_are_blocking():
    suite = _suite(_case("test_passing"))
    suite.set("tests", "2")

    failures, problems = EVALUATE(suite, 0)

    assert failures == []
    assert problems == ["JUnit declares 2 tests but contains 1 test cases"]
