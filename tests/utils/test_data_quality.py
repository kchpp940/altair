"""Tests for data quality checking functionality."""

from __future__ import annotations

import json
import tempfile
import warnings
from pathlib import Path

import pandas as pd
import polars as pl
import pytest

import altair as alt
from altair.utils.data_quality import (
    COMPOSITE_CHILD_ATTRS,
    COMPOSITE_SPEC_ATTRS,
    DataQualityChecker,
    DataQualityIssue,
    DataQualityReport,
)


class TestDataQualityIssue:
    """Tests for DataQualityIssue dataclass."""

    def test_issue_creation(self):
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Field 'x' has 5 missing values",
            details={"count": 5},
        )
        assert issue.field == "x"
        assert issue.type == "missing_values"
        assert issue.severity == "warning"
        assert issue.message == "Field 'x' has 5 missing values"
        assert issue.details == {"count": 5}
        assert issue.source is None

    def test_issue_with_source(self):
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Test",
            source="LayerChart.layer[0]",
        )
        assert issue.source == "LayerChart.layer[0]"

    def test_issue_to_dict(self):
        issue = DataQualityIssue(
            field="x",
            type="high_cardinality",
            severity="warning",
            message="Test message",
            details={"unique_count": 100},
            source="Chart",
        )
        d = issue.to_dict()
        assert isinstance(d, dict)
        assert d["field"] == "x"
        assert d["type"] == "high_cardinality"
        assert d["severity"] == "warning"
        assert d["message"] == "Test message"
        assert d["details"] == {"unique_count": 100}
        assert d["source"] == "Chart"

    def test_issue_to_warning(self):
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Missing",
            source="Chart",
        )
        warning = issue.to_warning()
        assert isinstance(warning, UserWarning)
        assert "[Chart]" in str(warning)
        assert "Missing" in str(warning)

    def test_issue_to_warning_no_source(self):
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Missing",
            source=None,
        )
        warning = issue.to_warning()
        assert isinstance(warning, UserWarning)
        assert "[Chart]" not in str(warning)
        assert "Missing" in str(warning)

    def test_issue_emit_warning(self):
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Missing values",
            source="TestChart",
        )
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            issue.emit_warning(stacklevel=2)
            assert len(w) == 1
            assert "[TestChart]" in str(w[0].message)


class TestDataQualityReport:
    """Tests for DataQualityReport dataclass."""

    def test_empty_report(self):
        report = DataQualityReport()
        assert report.issues == []
        assert report.num_rows == 0
        assert report.num_fields == 0
        assert report.sources == {}
        assert not report.has_issues
        assert not report.has_warnings
        assert not report.has_errors
        assert len(report) == 0
        assert bool(report) is False

    def test_report_with_issues(self):
        report = DataQualityReport(
            issues=[
                DataQualityIssue(
                    field="x",
                    type="missing_values",
                    severity="warning",
                    message="Missing values",
                    source="Chart",
                ),
                DataQualityIssue(
                    field="y",
                    type="high_cardinality",
                    severity="warning",
                    message="High cardinality",
                    source="Chart",
                ),
            ],
            num_rows=100,
            num_fields=2,
            sources={"Chart": (100, 2)},
        )
        assert len(report) == 2
        assert report.has_issues
        assert report.has_warnings
        assert not report.has_errors
        assert list(report) == report.issues
        assert report.sources == {"Chart": (100, 2)}

    def test_report_with_errors(self):
        report = DataQualityReport(
            issues=[
                DataQualityIssue(
                    field="x",
                    type="missing_values",
                    severity="error",
                    message="All values missing",
                )
            ],
            num_rows=10,
            num_fields=1,
        )
        assert report.has_errors
        assert not report.has_warnings

    def test_report_warnings_method(self):
        warning = DataQualityIssue(
            field="x", type="missing_values", severity="warning", message="Warning"
        )
        error = DataQualityIssue(
            field="y", type="missing_values", severity="error", message="Error"
        )
        report = DataQualityReport(issues=[warning, error])
        warnings_list = report.warnings()
        assert len(warnings_list) == 1
        assert warnings_list[0] is warning

    def test_report_errors_method(self):
        warning = DataQualityIssue(
            field="x", type="missing_values", severity="warning", message="Warning"
        )
        error = DataQualityIssue(
            field="y", type="missing_values", severity="error", message="Error"
        )
        report = DataQualityReport(issues=[warning, error])
        errors_list = report.errors()
        assert len(errors_list) == 1
        assert errors_list[0] is error

    def test_report_by_type(self):
        issue1 = DataQualityIssue(
            field="x", type="missing_values", severity="warning", message="Missing"
        )
        issue2 = DataQualityIssue(
            field="y", type="high_cardinality", severity="warning", message="High card"
        )
        issue3 = DataQualityIssue(
            field="z", type="missing_values", severity="warning", message="Missing 2"
        )
        report = DataQualityReport(issues=[issue1, issue2, issue3])
        missing = report.by_type("missing_values")
        assert len(missing) == 2
        assert issue1 in missing
        assert issue3 in missing

    def test_report_by_source(self):
        issue1 = DataQualityIssue(
            field="x", type="missing_values", severity="warning", message="Missing", source="Chart1"
        )
        issue2 = DataQualityIssue(
            field="y", type="high_cardinality", severity="warning", message="High card", source="Chart2"
        )
        report = DataQualityReport(issues=[issue1, issue2])
        chart1_issues = report.by_source("Chart1")
        assert len(chart1_issues) == 1
        assert chart1_issues[0] is issue1

    def test_report_to_dict(self):
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Missing",
            details={"count": 1},
            source="Chart",
        )
        report = DataQualityReport(
            issues=[issue],
            num_rows=10,
            num_fields=1,
            sources={"Chart": (10, 1)},
        )
        d = report.to_dict()
        assert isinstance(d, dict)
        assert d["num_rows"] == 10
        assert d["num_fields"] == 1
        assert d["has_warnings"] is True
        assert d["has_errors"] is False
        assert d["sources"] == {"Chart": (10, 1)}
        assert len(d["issues"]) == 1
        assert d["issues"][0]["source"] == "Chart"

    def test_report_to_json(self):
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Missing",
            source="Chart",
        )
        report = DataQualityReport(
            issues=[issue],
            num_rows=10,
            num_fields=1,
        )
        json_str = report.to_json()
        parsed = json.loads(json_str)
        assert "issues" in parsed
        assert "num_rows" in parsed
        assert "sources" in parsed

    def test_report_to_json_compact(self):
        report = DataQualityReport(num_rows=10, num_fields=1)
        json_str = report.to_json(indent=None)
        assert "\n" not in json_str

    def test_report_emit_warnings(self):
        issue1 = DataQualityIssue(
            field="x", type="missing_values", severity="warning", message="Missing 1", source="Chart"
        )
        issue2 = DataQualityIssue(
            field="y", type="high_cardinality", severity="warning", message="High card", source="Chart"
        )
        report = DataQualityReport(issues=[issue1, issue2])
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            report.emit_warnings(stacklevel=2)
            assert len(w) == 2

    def test_report_summary_empty(self):
        report = DataQualityReport()
        summary = report.summary()
        assert "No data quality issues detected" in summary

    def test_report_summary_with_issues(self):
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Field 'x' has 5 missing values",
            source="Chart",
        )
        report = DataQualityReport(issues=[issue], num_rows=10, num_fields=1)
        summary = report.summary()
        assert "1 issue(s)" in summary
        assert "missing_values" in summary
        assert "[Chart]" in summary
        assert "WARNING" in summary

    def test_report_add(self):
        report1 = DataQualityReport(
            issues=[DataQualityIssue(field="x", type="missing_values", severity="warning", message="M1")],
            num_rows=10,
            num_fields=2,
            sources={"Chart1": (10, 2)},
        )
        report2 = DataQualityReport(
            issues=[DataQualityIssue(field="y", type="high_cardinality", severity="warning", message="HC1")],
            num_rows=20,
            num_fields=3,
            sources={"Chart2": (20, 3)},
        )
        combined = report1 + report2
        assert len(combined) == 2
        assert combined.num_rows == 30
        assert combined.num_fields == 3
        assert "Chart1" in combined.sources
        assert "Chart2" in combined.sources

    def test_report_iadd(self):
        report1 = DataQualityReport(
            issues=[DataQualityIssue(field="x", type="missing_values", severity="warning", message="M1")],
            num_rows=10,
            sources={"Chart1": (10, 1)},
        )
        report2 = DataQualityReport(
            issues=[DataQualityIssue(field="y", type="high_cardinality", severity="warning", message="HC1")],
            num_rows=20,
            sources={"Chart2": (20, 1)},
        )
        report1 += report2
        assert len(report1) == 2
        assert report1.num_rows == 30
        assert "Chart1" in report1.sources
        assert "Chart2" in report1.sources


class TestDataQualityChecker:
    """Tests for DataQualityChecker class."""

    def test_check_empty_dataframe(self):
        df = pd.DataFrame({"x": [], "y": []})
        report = DataQualityChecker.check(df)
        assert report.num_rows == 0
        assert not report.has_issues

    def test_check_no_issues(self):
        df = pd.DataFrame({"x": [1, 2, 3, 4, 5], "y": ["a", "b", "c", "d", "e"]})
        report = DataQualityChecker.check(df)
        assert not report.has_issues
        assert report.num_rows == 5
        assert report.num_fields == 2

    def test_check_missing_values_pandas(self):
        df = pd.DataFrame({"x": [1, 2, None, 4, 5], "y": ["a", "b", "c", None, "e"]})
        report = DataQualityChecker.check(df)
        assert report.has_issues
        missing = report.by_type("missing_values")
        assert len(missing) == 2
        fields = {issue.field for issue in missing}
        assert "x" in fields
        assert "y" in fields

    def test_check_missing_values_polars(self):
        df = pl.DataFrame({"x": [1, 2, None, 4, 5], "y": ["a", "b", "c", None, "e"]})
        report = DataQualityChecker.check(df)
        assert report.has_issues
        missing = report.by_type("missing_values")
        assert len(missing) == 2

    def test_check_missing_values_all_null(self):
        df = pd.DataFrame({"x": [None, None, None]})
        report = DataQualityChecker.check(df)
        errors = report.errors()
        assert len(errors) == 1
        assert errors[0].severity == "error"

    def test_check_disable_missing(self):
        df = pd.DataFrame({"x": [1, 2, None]})
        report = DataQualityChecker.check(df, check_missing=False)
        assert not report.has_issues

    def test_check_high_cardinality(self):
        df = pd.DataFrame({"x": list(range(100))})
        report = DataQualityChecker.check(df, high_cardinality_threshold=50)
        high_card = report.by_type("high_cardinality")
        assert len(high_card) == 1
        assert high_card[0].field == "x"

    def test_check_disable_high_cardinality(self):
        df = pd.DataFrame({"x": list(range(100))})
        report = DataQualityChecker.check(df, check_high_cardinality=False)
        assert not report.has_issues

    def test_check_high_cardinality_custom_threshold(self):
        df = pd.DataFrame({"x": list(range(100))})
        report = DataQualityChecker.check(df, high_cardinality_threshold=200)
        assert not report.has_issues

    def test_check_mixed_types(self):
        df = pd.DataFrame({"x": [1, 2, "3", 4, 5, "6", "7", "8", "9", "10"]})
        report = DataQualityChecker.check(df)
        mixed = report.by_type("mixed_types")
        assert len(mixed) == 1

    def test_check_disable_mixed_types(self):
        df = pd.DataFrame({"x": [1, 2, "3", 4, 5]})
        report = DataQualityChecker.check(df, check_mixed_types=False)
        assert not report.by_type("mixed_types")

    def test_check_mixed_date_formats(self):
        df = pd.DataFrame(
            {
                "dates": [
                    "2024-01-15",
                    "2024/02/20",
                    "2024-03-10",
                    "03/15/2024",
                ]
            }
        )
        report = DataQualityChecker.check(df)
        date_issues = report.by_type("mixed_date_formats")
        assert len(date_issues) == 1

    def test_check_disable_date_formats(self):
        df = pd.DataFrame({"dates": ["2024-01-15", "01/15/2024"]})
        report = DataQualityChecker.check(df, check_mixed_date_formats=False)
        assert not report.by_type("mixed_date_formats")

    def test_check_dict_data(self):
        data = {
            "values": [
                {"x": 1, "y": "a"},
                {"x": 2, "y": "b"},
                {"x": None, "y": "c"},
            ]
        }
        report = DataQualityChecker.check(data)
        assert report.has_issues
        assert report.num_rows == 3
        missing = report.by_type("missing_values")
        assert len(missing) == 1
        assert missing[0].field == "x"

    def test_check_none_data(self):
        report = DataQualityChecker.check(None)
        assert not report.has_issues
        assert report.num_rows == 0

    def test_check_undefined(self):
        from altair.utils import Undefined

        report = DataQualityChecker.check(Undefined)
        assert not report.has_issues


class TestDataQualityCheckerCompositeCharts:
    """Tests for composite chart data collection."""

    def test_collect_chart_data_simple(self):
        data = pd.DataFrame({"x": [1, 2, 3], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point()

        collected = DataQualityChecker._collect_chart_data(chart)
        assert len(collected) == 1
        assert collected[0][0] == "Chart"
        assert collected[0][1] is data

    def test_collect_chart_data_with_name(self):
        data = pd.DataFrame({"x": [1, 2, 3], "y": ["a", "b", "c"]})
        chart = alt.Chart(data, name="MyChart").mark_point()

        collected = DataQualityChecker._collect_chart_data(chart)
        assert len(collected) == 1
        assert "Chart(MyChart)" in collected[0][0]

    def test_collect_chart_data_layer(self):
        data1 = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"x": [4, 5, 6], "z": ["d", "e", None]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        collected = DataQualityChecker._collect_chart_data(layer_chart)
        source_names = [name for name, _ in collected]
        assert any(".layer[0]" in name for name in source_names)
        assert any(".layer[1]" in name for name in source_names)

    def test_collect_chart_data_hconcat(self):
        data1 = pd.DataFrame({"x": [1, 2, 3]})
        data2 = pd.DataFrame({"y": [4, 5, 6]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_bar()
        concat_chart = chart1 | chart2

        collected = DataQualityChecker._collect_chart_data(concat_chart)
        source_names = [name for name, _ in collected]
        assert any(".hconcat[0]" in name for name in source_names)
        assert any(".hconcat[1]" in name for name in source_names)

    def test_collect_chart_data_vconcat(self):
        data1 = pd.DataFrame({"x": [1, 2, 3]})
        data2 = pd.DataFrame({"y": [4, 5, 6]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_bar()
        concat_chart = chart1 & chart2

        collected = DataQualityChecker._collect_chart_data(concat_chart)
        source_names = [name for name, _ in collected]
        assert any(".vconcat[0]" in name for name in source_names)
        assert any(".vconcat[1]" in name for name in source_names)

    def test_collect_chart_data_facet(self):
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6], "cat": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet_chart = chart.facet(column="cat")

        collected = DataQualityChecker._collect_chart_data(facet_chart)
        source_names = [name for name, _ in collected]
        assert len(collected) == 1
        assert any("FacetChart" in name for name in source_names)

    def test_check_chart_recursive(self):
        data1 = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"x": [4, 5, 6], "z": ["d", None, "f"]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        report = DataQualityChecker.check_chart(layer_chart, recursive=True)
        assert report.has_issues
        sources = report.sources
        assert len(sources) == 2

        missing_issues = report.by_type("missing_values")
        assert len(missing_issues) == 2

    def test_check_chart_non_recursive(self):
        data1 = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"x": [4, 5, 6], "z": ["d", None, "f"]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        report = DataQualityChecker.check_chart(layer_chart, recursive=False)
        assert not report.has_issues


class TestChartDataQualityIntegration:
    """Integration tests for data quality checking with charts."""

    def test_chart_check_data_quality_missing_values(self):
        data = pd.DataFrame({"x": [1, 2, None, 4], "y": ["a", "b", "c", "d"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        report = chart.check_data_quality()
        assert report.has_issues
        assert report.num_rows == 4
        missing = report.by_type("missing_values")
        assert len(missing) == 1
        assert missing[0].field == "x"
        assert missing[0].source == "Chart"

    def test_chart_check_data_quality_warn(self):
        data = pd.DataFrame({"x": [1, 2, None, 4], "y": ["a", "b", "c", "d"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            report = chart.check_data_quality(warn=True)
            assert len(w) == 1
            assert "missing" in str(w[0].message).lower()

        assert report.has_issues

    def test_chart_check_data_quality_mixed_types(self):
        data = pd.DataFrame({"x": [1, 2, "3", 4, 5, "6", "7", "8", "9", "10"]})
        chart = alt.Chart(data).mark_point().encode(x="x")
        report = chart.check_data_quality()
        mixed = report.by_type("mixed_types")
        assert len(mixed) == 1

    def test_chart_check_data_quality_mixed_date_formats(self):
        data = pd.DataFrame({"dates": ["2024-01-15", "2024/02/20", "03/15/2024"]})
        chart = alt.Chart(data).mark_point().encode(x="dates:T")
        report = chart.check_data_quality()
        date_issues = report.by_type("mixed_date_formats")
        assert len(date_issues) == 1

    def test_chart_check_data_quality_high_cardinality(self):
        data = pd.DataFrame({"x": list(range(100))})
        chart = alt.Chart(data).mark_point().encode(x="x")
        report = chart.check_data_quality(high_cardinality_threshold=50)
        high_card = report.by_type("high_cardinality")
        assert len(high_card) == 1

    def test_chart_no_data(self):
        chart = alt.Chart().mark_point()
        report = chart.check_data_quality()
        assert not report.has_issues
        assert report.num_rows == 0

    def test_chart_check_data_quality_recursive_layer(self):
        data1 = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"x": [4, 5, 6], "y": ["d", None, "f"]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        report = layer_chart.check_data_quality(recursive=True)
        assert report.has_issues
        missing = report.by_type("missing_values")
        assert len(missing) == 2

    def test_chart_check_data_quality_non_recursive(self):
        data1 = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"x": [4, 5, 6], "y": ["d", None, "f"]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        report = layer_chart.check_data_quality(recursive=False)
        assert not report.has_issues

    def test_chart_check_data_quality_output_formats(self):
        data = pd.DataFrame({"x": [1, 2, None, 4], "y": ["a", "b", "c", "d"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        report = chart.check_data_quality()

        assert isinstance(report.to_json(), str)
        assert isinstance(report.to_dict(), dict)
        assert isinstance(report.summary(), str)

        parsed = json.loads(report.to_json())
        assert "issues" in parsed
        assert "num_rows" in parsed

    def test_save_without_check_returns_none(self):
        data = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            result = chart.save(filepath, check_data_quality=False)
            assert result is None

    def test_save_with_check_returns_report(self):
        data = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            report = chart.save(filepath, check_data_quality=True)
            assert report is not None
            assert isinstance(report, DataQualityReport)
            assert report.has_warnings

    def test_save_with_data_quality_check_issues_warnings(self):
        data = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                report = chart.save(filepath, check_data_quality=True)
                assert len(w) >= 1

    def test_save_with_data_quality_kwargs(self):
        data = pd.DataFrame({"x": list(range(100)), "y": ["a"] * 100})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            report = chart.save(
                filepath,
                check_data_quality=True,
                data_quality_kwargs={
                    "high_cardinality_threshold": 200,
                    "check_missing": False,
                },
            )

            assert report is not None
            assert not report.by_type("high_cardinality")

    def test_save_semantics_preserved(self):
        data = pd.DataFrame({"x": [1, 2, 3], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath1 = Path(tmpdir) / "chart1.json"
            filepath2 = Path(tmpdir) / "chart2.json"

            result1 = chart.save(filepath1, check_data_quality=False)
            result2 = chart.save(filepath2, check_data_quality=True)

            with open(filepath1, "r") as f:
                content1 = json.load(f)
            with open(filepath2, "r") as f:
                content2 = json.load(f)

            assert result1 is None
            assert result2 is not None
            assert content1 == content2

    def test_save_to_string_io(self):
        data = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        import io

        buffer = io.StringIO()
        report = chart.save(buffer, format="json", check_data_quality=True)

        assert report is not None
        assert isinstance(report, DataQualityReport)

        buffer.seek(0)
        content = buffer.read()
        assert "mark" in content

    def test_layer_chart_data_quality_recursive(self):
        data1 = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"x": [4, 5, 6], "y": ["d", None, "f"]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        report = layer_chart.check_data_quality()
        assert report.has_issues
        sources = list(report.sources.keys())
        assert any(".layer[0]" in s for s in sources)
        assert any(".layer[1]" in s for s in sources)

        missing = report.by_type("missing_values")
        assert len(missing) == 2

    def test_hconcat_chart_data_quality(self):
        data1 = pd.DataFrame({"x": [1, None, 3], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"x": [4, 5, 6], "z": [None, "e", "f"]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_bar()
        concat_chart = chart1 | chart2

        report = concat_chart.check_data_quality()
        assert report.has_issues
        sources = list(report.sources.keys())
        assert any(".hconcat[0]" in s for s in sources)
        assert any(".hconcat[1]" in s for s in sources)

    def test_facet_chart_data_quality(self):
        data = pd.DataFrame({"x": [1, None, 3], "y": [4, 5, 6], "cat": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet_chart = chart.facet(column="cat")

        report = facet_chart.check_data_quality()
        assert report.has_issues
        sources = list(report.sources.keys())
        assert any("FacetChart" in s for s in sources)
        missing = report.by_type("missing_values")
        assert len(missing) == 1
        assert missing[0].field == "x"

    def test_nested_composite_charts(self):
        data1 = pd.DataFrame({"x": [1, None, 3]})
        data2 = pd.DataFrame({"x": [4, 5, None]})
        data3 = pd.DataFrame({"y": [None, 8, 9]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        chart3 = alt.Chart(data3).mark_bar()
        nested_chart = layer_chart | chart3

        report = nested_chart.check_data_quality()
        assert report.has_issues
        missing = report.by_type("missing_values")
        assert len(missing) == 3

    def test_layer_chart_save_check(self):
        data1 = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"x": [4, 5, 6], "z": ["d", None, "f"]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            report = layer_chart.save(filepath, check_data_quality=True)
            assert report is not None
            assert report.has_warnings
            assert len(report.by_type("missing_values")) == 2

    def test_all_detection_types_together(self):
        mixed_vals = []
        for i in range(50):
            mixed_vals.append(i)
            mixed_vals.append(f"s{i}")
        data = pd.DataFrame(
            {
                "missing": [1, 2, None, 4, 5] + [6] * 95,
                "mixed": mixed_vals,
                "dates": ["2024-01-15", "01/20/2024", "2024/03/10", "04-15-2024"] + ["2024-05-20"] * 96,
                "high_card": list(range(100)),
            }
        )
        chart = alt.Chart(data).mark_point().encode(x="missing", y="high_card")

        report = chart.check_data_quality(high_cardinality_threshold=50)

        assert len(report.by_type("missing_values")) == 1
        assert len(report.by_type("mixed_types")) == 1
        assert len(report.by_type("mixed_date_formats")) == 1
        assert len(report.by_type("high_cardinality")) >= 1


class TestCompositeAttrs:
    """Tests for composite chart attributes constants."""

    def test_composite_child_attrs(self):
        assert "layer" in COMPOSITE_CHILD_ATTRS
        assert "hconcat" in COMPOSITE_CHILD_ATTRS
        assert "vconcat" in COMPOSITE_CHILD_ATTRS

    def test_composite_spec_attrs(self):
        assert "spec" in COMPOSITE_SPEC_ATTRS


class TestSaveSemanticsBoundary:
    """Comprehensive boundary tests for save() semantics."""

    def test_save_without_check_data_quality_arg(self):
        """Test plain save() without check_data_quality argument at all.
        
        This tests the original behavior: no check, returns None.
        """
        data = pd.DataFrame({"x": [1, 2, 3], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            result = chart.save(filepath)
            assert result is None
            assert filepath.exists()

    def test_save_with_check_data_quality_false_explicit(self):
        """Test save(check_data_quality=False) explicitly.
        
        Same behavior as plain save(): no check, returns None.
        """
        data = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            result = chart.save(filepath, check_data_quality=False)
            assert result is None
            assert filepath.exists()

    def test_save_with_check_data_quality_true_with_issues(self):
        """Test save(check_data_quality=True) with data quality issues.
        
        Returns DataQualityReport with issues.
        """
        data = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                report = chart.save(filepath, check_data_quality=True)
                
                assert report is not None
                assert isinstance(report, DataQualityReport)
                assert report.has_warnings
                assert len(w) >= 1

            assert filepath.exists()

    def test_save_with_check_data_quality_true_no_issues(self):
        """Test save(check_data_quality=True) with clean data.
        
        Returns DataQualityReport with no issues.
        """
        data = pd.DataFrame({"x": [1, 2, 3], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                report = chart.save(filepath, check_data_quality=True)
                
                assert report is not None
                assert isinstance(report, DataQualityReport)
                assert not report.has_issues
                assert len(w) == 0

            assert filepath.exists()

    def test_save_three_modes_write_same_content(self):
        """Verify all three save modes produce identical file content."""
        data = pd.DataFrame({"x": [1, 2, None], "y": ["a", "b", "c"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath1 = Path(tmpdir) / "chart_plain.json"
            filepath2 = Path(tmpdir) / "chart_false.json"
            filepath3 = Path(tmpdir) / "chart_true.json"

            result1 = chart.save(filepath1)
            result2 = chart.save(filepath2, check_data_quality=False)
            result3 = chart.save(filepath3, check_data_quality=True)

            assert result1 is None
            assert result2 is None
            assert result3 is not None

            with open(filepath1, "r") as f:
                content1 = json.load(f)
            with open(filepath2, "r") as f:
                content2 = json.load(f)
            with open(filepath3, "r") as f:
                content3 = json.load(f)

            assert content1 == content2 == content3

    def test_save_check_data_quality_does_not_block_writing(self):
        """Even with data quality issues, save() should still write the file."""
        mixed_vals = []
        for i in range(30):
            mixed_vals.append(i)
            mixed_vals.append(f"s{i}")
        data = pd.DataFrame(
            {
                "missing": [1, 2, None, 4, 5] + [6] * 55,
                "mixed": mixed_vals,
                "dates": ["2024-01-15", "01/20/2024", "2024/03/10"] + ["2024-05-20"] * 57,
                "high_card": list(range(60)),
            }
        )
        chart = alt.Chart(data).mark_point().encode(x="missing", y="high_card")

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "chart.json"
            
            with warnings.catch_warnings(record=True):
                warnings.simplefilter("always")
                report = chart.save(filepath, check_data_quality=True, high_cardinality_threshold=30)

            assert filepath.exists()
            assert report is not None
            assert len(report.by_type("missing_values")) == 1
            assert len(report.by_type("mixed_types")) == 1
            assert len(report.by_type("mixed_date_formats")) == 1
            assert len(report.by_type("high_cardinality")) >= 1


class TestCompositeChartFourStructures:
    """Comprehensive tests for the four composite chart data structures."""

    def test_composite_chart_shared_top_level_data(self):
        """Test 1: Composite chart with shared top-level data.
        
        LayerChart with data on the parent, sub-charts inherit.
        """
        data = pd.DataFrame({"x": [1, 2, None, 4], "y": [4, None, 6, 7], "cat": ["a", "b", "c", "d"]})
        
        base = alt.Chart(data)
        chart1 = base.mark_point().encode(x="x", y="y")
        chart2 = base.mark_line().encode(x="x", y="y")
        layer_chart = chart1 + chart2

        report = layer_chart.check_data_quality()
        
        assert report.has_issues
        sources = list(report.sources.keys())
        assert any("LayerChart" in s for s in sources)
        
        missing = report.by_type("missing_values")
        assert len(missing) == 2
        fields = {issue.field for issue in missing}
        assert "x" in fields
        assert "y" in fields

    def test_composite_chart_subchart_independent_data(self):
        """Test 2: Composite chart with independent data on each sub-chart.
        
        LayerChart with each layer having its own data.
        """
        data1 = pd.DataFrame({"x": [1, None, 3], "y": ["a", "b", "c"]})
        data2 = pd.DataFrame({"z": [4, 5, None], "w": ["d", "e", "f"]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        report = layer_chart.check_data_quality()
        
        assert report.has_issues
        sources = list(report.sources.keys())
        assert any(".layer[0]" in s for s in sources)
        assert any(".layer[1]" in s for s in sources)
        
        missing = report.by_type("missing_values")
        assert len(missing) == 2
        fields = {issue.field for issue in missing}
        assert "x" in fields
        assert "z" in fields

    def test_composite_chart_facet_promoted_data(self):
        """Test 3: FacetChart with promoted data.
        
        Data on the inner chart, facet should check it.
        """
        data = pd.DataFrame({"x": [1, None, 3, 4], "y": [4, 5, 6, None], "cat": ["a", "b", "a", "b"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet_chart = chart.facet(column="cat")

        report = facet_chart.check_data_quality()
        
        assert report.has_issues
        sources = list(report.sources.keys())
        assert any("FacetChart" in s for s in sources) or any("spec" in s for s in sources)
        
        missing = report.by_type("missing_values")
        assert len(missing) == 2
        fields = {issue.field for issue in missing}
        assert "x" in fields
        assert "y" in fields

    def test_composite_chart_nested_layer_and_concat(self):
        """Test 4: Deeply nested composite charts (layer inside concat, multiple layers).
        
        Tests complex nesting: layer charts with data, concatenated together.
        """
        data1 = pd.DataFrame({"x": [1, None, 3]})
        data2 = pd.DataFrame({"y": [4, 5, None]})
        data3 = pd.DataFrame({"z": [None, 8, 9]})
        data4 = pd.DataFrame({"w": [10, 11, None]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        inner_layer1 = chart1 + chart2

        chart3 = alt.Chart(data3).mark_bar()
        chart4 = alt.Chart(data4).mark_area()
        inner_layer2 = chart3 + chart4

        outer_hconcat = inner_layer1 | inner_layer2

        report = outer_hconcat.check_data_quality()
        
        assert report.has_issues
        missing = report.by_type("missing_values")
        assert len(missing) == 4
        
        fields = {issue.field for issue in missing}
        assert "x" in fields
        assert "y" in fields
        assert "z" in fields
        assert "w" in fields

    def test_concat_chart_all_four_patterns_together(self):
        """Test hconcat and vconcat with all patterns together."""
        shared_data = pd.DataFrame({"x": [1, None, 3], "y": [4, 5, 6]})
        
        base = alt.Chart(shared_data)
        chart1 = base.mark_point().encode(x="x", y="y")
        chart2 = base.mark_line().encode(x="x", y="y")
        
        data3 = pd.DataFrame({"z": [None, 8, 9]})
        chart3 = alt.Chart(data3).mark_bar()
        
        layer_chart = chart1 + chart2
        vconcat_chart = layer_chart & chart3
        
        report = vconcat_chart.check_data_quality()
        
        assert report.has_issues
        missing = report.by_type("missing_values")
        assert len(missing) == 2
        
        all_fields = {issue.field for issue in missing}
        assert "x" in all_fields
        assert "z" in all_fields


class TestStableOutputFormats:
    """Tests for stable emit_warnings() and to_json() output."""

    def test_to_json_has_all_required_fields(self):
        """Verify to_json() includes source/path/type/severity/message fields."""
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Field 'x' has 5 missing values",
            details={"count": 5},
            source="LayerChart.layer[0]",
        )
        report = DataQualityReport(
            issues=[issue],
            num_rows=100,
            num_fields=2,
            sources={"LayerChart.layer[0]": (100, 2)},
        )

        json_str = report.to_json()
        parsed = json.loads(json_str)

        assert "issues" in parsed
        assert len(parsed["issues"]) == 1
        
        parsed_issue = parsed["issues"][0]
        assert parsed_issue["field"] == "x"
        assert parsed_issue["type"] == "missing_values"
        assert parsed_issue["severity"] == "warning"
        assert parsed_issue["message"] == "Field 'x' has 5 missing values"
        assert parsed_issue["source"] == "LayerChart.layer[0]"
        assert parsed_issue["details"] == {"count": 5}

        assert "num_rows" in parsed
        assert "num_fields" in parsed
        assert "has_warnings" in parsed
        assert "has_errors" in parsed
        assert "sources" in parsed

    def test_to_json_roundtrip(self):
        """Verify to_json() -> json.loads() roundtrips correctly."""
        issue1 = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Missing 5 values",
            details={"count": 5, "percentage": 0.05},
            source="HConcatChart.hconcat[0]",
        )
        issue2 = DataQualityIssue(
            field="y",
            type="high_cardinality",
            severity="warning",
            message="High cardinality",
            details={"unique_count": 200, "threshold": 50},
            source="HConcatChart.hconcat[1]",
        )
        report = DataQualityReport(
            issues=[issue1, issue2],
            num_rows=100,
            num_fields=5,
            sources={
                "HConcatChart.hconcat[0]": (50, 3),
                "HConcatChart.hconcat[1]": (50, 2),
            },
        )

        json_str = report.to_json()
        parsed = json.loads(json_str)

        assert parsed["num_rows"] == 100
        assert parsed["num_fields"] == 5
        assert len(parsed["issues"]) == 2

        assert parsed["issues"][0]["source"] == "HConcatChart.hconcat[0]"
        assert parsed["issues"][1]["source"] == "HConcatChart.hconcat[1]"

    def test_emit_warnings_stable_format(self):
        """Verify emit_warnings() produces stable format with source."""
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Field 'x' has 3 missing values",
            source="LayerChart.layer[0]",
        )
        report = DataQualityReport(issues=[issue])

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            report.emit_warnings(stacklevel=2)
            assert len(w) == 1
            warning_msg = str(w[0].message)
            
            assert "[LayerChart.layer[0]]" in warning_msg
            assert "data quality warning" in warning_msg.lower()
            assert "Field 'x'" in warning_msg

    def test_emit_warnings_multiple_issues(self):
        """Verify emit_warnings() handles multiple issues correctly."""
        issues = [
            DataQualityIssue(
                field="x",
                type="missing_values",
                severity="warning",
                message="Missing in x",
                source="Chart",
            ),
            DataQualityIssue(
                field="y",
                type="high_cardinality",
                severity="warning",
                message="High cardinality in y",
                source="Chart",
            ),
            DataQualityIssue(
                field="dates",
                type="mixed_date_formats",
                severity="warning",
                message="Mixed date formats",
                source="LayerChart.layer[1]",
            ),
        ]
        report = DataQualityReport(issues=issues)

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            report.emit_warnings(stacklevel=2)
            assert len(w) == 3

            sources_in_warnings = []
            for warning in w:
                msg = str(warning.message)
                if "[Chart]" in msg:
                    sources_in_warnings.append("Chart")
                if "[LayerChart.layer[1]]" in msg:
                    sources_in_warnings.append("LayerChart.layer[1]")

            assert sources_in_warnings.count("Chart") == 2
            assert "LayerChart.layer[1]" in sources_in_warnings

    def test_to_json_without_source(self):
        """Verify to_json() works when source is None."""
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Missing 5 values",
            source=None,
        )
        report = DataQualityReport(issues=[issue])

        json_str = report.to_json()
        parsed = json.loads(json_str)

        assert parsed["issues"][0]["source"] is None

    def test_issue_to_warning_without_source(self):
        """Verify to_warning() works when source is None."""
        issue = DataQualityIssue(
            field="x",
            type="missing_values",
            severity="warning",
            message="Missing 5 values",
            source=None,
        )
        warning = issue.to_warning()
        warning_msg = str(warning)

        assert "[" not in warning_msg
        assert "data quality warning" in warning_msg.lower()
        assert "Missing 5 values" in warning_msg

    def test_composite_chart_report_json_contains_paths(self):
        """Verify composite chart report to_json() contains proper paths."""
        data1 = pd.DataFrame({"x": [1, None, 3]})
        data2 = pd.DataFrame({"y": [4, 5, None]})

        chart1 = alt.Chart(data1).mark_point()
        chart2 = alt.Chart(data2).mark_line()
        layer_chart = chart1 + chart2

        report = layer_chart.check_data_quality()
        json_str = report.to_json()
        parsed = json.loads(json_str)

        sources_found = [issue["source"] for issue in parsed["issues"]]
        assert any(".layer[0]" in s for s in sources_found)
        assert any(".layer[1]" in s for s in sources_found)

        all_types = [issue["type"] for issue in parsed["issues"]]
        assert all(t == "missing_values" for t in all_types)

