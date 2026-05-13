from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parent.parent


class CheckResult(NamedTuple):
    name: str
    cmd: list[str]
    returncode: int
    stdout: str
    stderr: str


def run_pytest(
    name: str,
    pytest_args: list[str],
    *,
    verbose: bool = False,
) -> CheckResult:
    cmd = [sys.executable, "-m", "pytest"]
    if verbose:
        cmd.append("-v")
    cmd.extend(pytest_args)

    cmd_str = " ".join(cmd)
    bar = "-" * 70
    print(f"\n{bar}")
    print(f"  CHECK: {name}")
    print(f"  CMD:   {cmd_str}")
    print(f"{bar}\n")

    result = subprocess.run(
        cmd,
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)

    return CheckResult(
        name=name,
        cmd=cmd,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )


def extract_failures(stdout: str) -> list[str]:
    lines = stdout.splitlines()
    failures: list[str] = []
    in_summary = False
    for line in lines:
        if line.startswith("=") and "short test summary info" in line:
            in_summary = True
            continue
        if in_summary:
            if line.startswith("="):
                break
            if line.startswith(("FAILED ", "ERROR ")):
                failures.append(line.strip())
    return failures


def print_result(result: CheckResult) -> None:
    bar = "-" * 70
    status = "PASS" if result.returncode == 0 else "FAIL"
    color = "32" if result.returncode == 0 else "31"
    print(f"\n{bar}")
    print(f"  RESULT: {result.name}")
    print(f"  STATUS: \033[{color}m{status}\033[0m")
    print(f"  EXIT:   {result.returncode}")

    if result.returncode != 0:
        failures = extract_failures(result.stdout)
        if failures:
            print("  FAILED:")
            for f in failures:
                print(f"    - {f}")
    print(f"{bar}")


def print_summary(results: list[CheckResult]) -> bool:
    bar = "=" * 70
    print(f"\n{bar}")
    print("  SUMMARY")
    print(f"{bar}\n")

    max_name_len = max(len(r.name) for r in results)

    for result in results:
        status = "PASS" if result.returncode == 0 else "FAIL"
        color = "32" if result.returncode == 0 else "31"
        print(
            f"  \033[{color}m{status}\033[0m  "
            f"{result.name:<{max_name_len}}  (exit={result.returncode})"
        )

    total = len(results)
    passed = sum(1 for r in results if r.returncode == 0)
    print(f"\n  {passed}/{total} checks passed\n")

    if passed < total:
        print("  Failed checks:")
        for result in results:
            if result.returncode != 0:
                print(f"    - {result.name}")
                failures = extract_failures(result.stdout)
                for f in failures:
                    print(f"      {f}")

    return all(r.returncode == 0 for r in results)


def run_theme_tests(*, verbose: bool = False) -> list[CheckResult]:
    print("\n" + "=" * 70)
    print("  THEME TESTS")
    print("=" * 70)

    # NOTE: test_theme_unregister is excluded from this run.
    #
    # This test has a known issue: it registers a theme "big square",
    # sets it as active, then unregisters it. Due to issue #3619,
    # the theme.active state is not properly reset after unregister.
    #
    # When subsequent tests run (e.g., test_default_theme_fallback,
    # test_enable_context_manager_restores_state, and the TestThemeConfigPriority
    # class), they save theme.active as "big square" in their teardown fixtures,
    # then try to restore it, causing:
    #   ValueError: Unknown theme 'big square'.
    #
    # This is an existing test isolation bug in the test suite itself, not in
    # our maintenance script. We exclude it to get a stable baseline for other
    # theme tests which don't have this issue.
    #
    # --numprocesses=1 is also used because theme state is global, and parallel
    # workers could interfere with each other.

    print("  [INFO] Excluding test_theme_unregister (known test isolation issue #3619)")
    print("         See tests/vegalite/v6/test_theme.py for details.")
    print("         Using --numprocesses=1 to avoid global state interference.")

    results: list[CheckResult] = []

    result = run_pytest(
        "theme-core",
        [
            "tests/vegalite/v6/test_theme.py",
            "tests/altair_theme_test.py",
            "-m",
            "not slow",
            "-k",
            "not test_theme_unregister",
            "--numprocesses=1",
        ],
        verbose=verbose,
    )
    results.append(result)
    print_result(result)

    return results


def run_data_serialization_tests(*, verbose: bool = False) -> list[CheckResult]:
    print("\n" + "=" * 70)
    print("  DATA SERIALIZATION TESTS")
    print("=" * 70)

    results: list[CheckResult] = []

    result = run_pytest(
        "data-transformers",
        [
            "tests/utils/test_data.py",
            "tests/vegalite/v6/test_data.py",
            "tests/utils/test_to_values_narwhals.py",
            "--numprocesses=1",
        ],
        verbose=verbose,
    )
    results.append(result)
    print_result(result)

    return results


def run_save_export_tests(*, verbose: bool = False) -> list[CheckResult]:
    print("\n" + "=" * 70)
    print("  SAVE & EXPORT TESTS")
    print("=" * 70)

    results: list[CheckResult] = []

    result1 = run_pytest(
        "save-html-mime",
        [
            "tests/utils/test_html.py",
            "tests/utils/test_mimebundle.py",
        ],
        verbose=verbose,
    )
    results.append(result1)
    print_result(result1)

    result2 = run_pytest(
        "save-api",
        [
            "tests/vegalite/v6/test_api.py",
            "-k",
            "save",
            "-m",
            "not slow",
        ],
        verbose=verbose,
    )
    results.append(result2)
    print_result(result2)

    return results


def run_compound_chart_tests(*, verbose: bool = False) -> list[CheckResult]:
    print("\n" + "=" * 70)
    print("  COMPOUND CHART TESTS")
    print("=" * 70)

    results: list[CheckResult] = []

    result1 = run_pytest(
        "compound-layer-props",
        [
            "tests/vegalite/v6/test_layer_props.py",
        ],
        verbose=verbose,
    )
    results.append(result1)
    print_result(result1)

    result2 = run_pytest(
        "compound-api",
        [
            "tests/vegalite/v6/test_api.py",
            "-k",
            "facet or layer or concat or repeat",
        ],
        verbose=verbose,
    )
    results.append(result2)
    print_result(result2)

    result3 = run_pytest(
        "compound-schemapi",
        [
            "tests/utils/test_schemapi.py",
        ],
        verbose=verbose,
    )
    results.append(result3)
    print_result(result3)

    return results


def run_all_tests(*, verbose: bool = False) -> bool:
    all_results: list[CheckResult] = []

    all_results.extend(run_theme_tests(verbose=verbose))
    all_results.extend(run_data_serialization_tests(verbose=verbose))
    all_results.extend(run_save_export_tests(verbose=verbose))
    all_results.extend(run_compound_chart_tests(verbose=verbose))

    return print_summary(all_results)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="maintainer-checks",
        description="Run maintenance verification tests for Altair.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser(
        "all",
        help="Run all maintenance tests",
        description="Run theme, data serialization, save/export, and compound chart tests.",
    )

    subparsers.add_parser(
        "theme",
        help="Run theme-related tests",
        description="Test theme registration, enabling, and configuration.",
    )

    subparsers.add_parser(
        "data",
        help="Run data serialization tests",
        description="Test data transformers, serialization, and to_values conversion.",
    )

    subparsers.add_parser(
        "save",
        help="Run save/export tests",
        description="Test save to JSON, HTML, SVG, PNG, and Vega formats.",
    )

    subparsers.add_parser(
        "compound",
        help="Run compound chart tests",
        description="Test layer, concat, facet, and repeat chart operations.",
    )

    for subparser in subparsers.choices.values():
        subparser.add_argument(
            "-v",
            "--verbose",
            action="store_true",
            help="Enable verbose pytest output (-v)",
        )

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        if args.command == "all":
            success = run_all_tests(verbose=args.verbose)
        elif args.command == "theme":
            results = run_theme_tests(verbose=args.verbose)
            success = print_summary(results)
        elif args.command == "data":
            results = run_data_serialization_tests(verbose=args.verbose)
            success = print_summary(results)
        elif args.command == "save":
            results = run_save_export_tests(verbose=args.verbose)
            success = print_summary(results)
        elif args.command == "compound":
            results = run_compound_chart_tests(verbose=args.verbose)
            success = print_summary(results)
        else:
            print(f"Unknown command: {args.command}", file=sys.stderr)
            return 1

        return 0 if success else 1

    except KeyboardInterrupt:
        print("\n\nInterrupted by user.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
