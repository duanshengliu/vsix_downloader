"""Run the test suite with readable CI status icons and standard exit codes."""

import argparse
import html
import json
import os
from pathlib import Path
import sys
import traceback
import unittest


class IconTestResult(unittest.TextTestResult):
    successful_tests = 0

    def addSuccess(self, test):
        self.successful_tests += 1
        super().addSuccess(test)

    def annotate_error(self, test, err):
        if os.environ.get("GITHUB_ACTIONS") != "true":
            return
        message = "".join(traceback.format_exception_only(*err[:2])).strip()
        stage = getattr(test, "ci_stage", "Test execution")
        def escape_data(value):
            return str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

        title = escape_data(test.id()).replace(",", "%2C").replace(":", "%3A")
        print(f"::error title={title}::{escape_data(stage + ': ' + message)}", flush=True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.annotate_error(test, err)

    def addError(self, test, err):
        super().addError(test, err)
        self.annotate_error(test, err)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.annotate_error(test, err)

    def _write_status(self, test, status):
        if status == "ok":
            status = "✅ ok"
        elif status in {"FAIL", "ERROR"}:
            status = f"❌ {status}"
        super()._write_status(test, status)

    def printErrorList(self, flavour, errors):
        super().printErrorList(f"❌ {flavour}", errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pattern", default="test_*.py", help="Test filename pattern to discover"
    )
    parser.add_argument(
        "--list-modules", action="store_true", help="Print CI test groups as JSON"
    )
    parser.add_argument("--keyword", help="Run only tests whose names contain this text")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.list_modules:
        modules = sorted(path.stem for path in (root / "tests").glob("test_*.py"))
        if not modules:
            print("❌ No test modules found.", file=sys.stderr)
            return 1
        print(json.dumps(modules))
        return 0
    sys.path.insert(0, str(root))
    if args.keyword:
        unittest.defaultTestLoader.testNamePatterns = [f"*{args.keyword}*"]
    suite = unittest.defaultTestLoader.discover(
        str(root / "tests"), pattern=args.pattern
    )
    if suite.countTestCases() == 0:
        print(f"❌ No tests matched {args.pattern!r}.", file=sys.stderr)
        return 1
    result = unittest.TextTestRunner(
        verbosity=2, resultclass=IconTestResult
    ).run(suite)
    total = result.testsRun
    print(
        f"✅ {result.successful_tests}/{total} passed | "
        f"❌ {len(result.failures)}/{total} failed | "
        f"❌ {len(result.errors)}/{total} errors | "
        f"⏭ {len(result.skipped)}/{total} skipped",
        file=sys.stderr,
    )
    print(
        "✅ Test suite passed." if result.wasSuccessful() else "❌ Test suite failed.",
        file=sys.stderr,
    )
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write(
                f"## {'✅' if result.wasSuccessful() else '❌'} {html.escape(args.pattern)}\n\n"
                f"✅ {result.successful_tests}/{total} passed · "
                f"❌ {len(result.failures)}/{total} failed · "
                f"❌ {len(result.errors)}/{total} errors · "
                f"⏭ {len(result.skipped)}/{total} skipped\n\n"
            )
            for test, detail in result.failures + result.errors:
                summary.write(
                    f"### ❌ {html.escape(test.id())}\n\n"
                    f"Stage: {html.escape(getattr(test, 'ci_stage', 'Test execution'))}\n\n"
                    f"<pre>{html.escape(detail)}</pre>\n\n"
                )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
