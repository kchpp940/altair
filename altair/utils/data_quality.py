"""Data quality utilities for Altair charts.

This module provides utilities for detecting data quality issues such as:
- Missing values
- Mixed data types in the same field
- Mixed date formats
- High cardinality fields
"""

from __future__ import annotations

import json
import re
import warnings
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar

import narwhals.stable.v1 as nw
from narwhals.stable.v1.dependencies import is_pandas_dataframe, is_polars_dataframe

from altair.utils.core import to_eager_narwhals_dataframe
from altair.utils.data import DataType
from altair.utils.schemapi import Undefined

if TYPE_CHECKING:
    from collections.abc import Iterator


DATE_FORMATS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^\d{4}-\d{2}-\d{2}$"), "%Y-%m-%d"),
    (re.compile(r"^\d{4}/\d{2}/\d{2}$"), "%Y/%m/%d"),
    (re.compile(r"^\d{2}/\d{2}/\d{4}$"), "%m/%d/%Y"),
    (re.compile(r"^\d{2}-\d{2}-\d{4}$"), "%d-%m-%Y"),
    (re.compile(r"^\d{4}\d{2}\d{2}$"), "%Y%m%d"),
    (
        re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:?\d{2})?$"),
        "%Y-%m-%dT%H:%M:%S",
    ),
    (re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"), "%Y-%m-%d %H:%M:%S"),
]


COMPOSITE_CHILD_ATTRS: tuple[str, ...] = ("layer", "hconcat", "vconcat")
COMPOSITE_SPEC_ATTRS: tuple[str, ...] = ("spec",)


@dataclass
class DataQualityIssue:
    """A single data quality issue.

    Attributes:
        field: The name of the field with the issue
        type: The type of issue (e.g., 'missing_values', 'mixed_types')
        severity: The severity level ('warning' or 'error')
        message: A human-readable message describing the issue
        details: Additional details about the issue
        source: Optional identifier for the source of this issue (e.g.,
            chart name, layer index, etc.)
    """

    field: str | None
    type: str
    severity: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    source: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to a dictionary representation."""
        return {
            "field": self.field,
            "type": self.type,
            "severity": self.severity,
            "message": self.message,
            "details": self.details,
            "source": self.source,
        }

    def to_warning(self, stacklevel: int = 2) -> UserWarning:
        """Convert to a UserWarning."""
        prefix = f"[{self.source}] " if self.source else ""
        return UserWarning(f"{prefix}Data quality {self.severity}: {self.message}")

    def emit_warning(self, stacklevel: int = 3) -> None:
        """Emit this issue as a warning."""
        warnings.warn(self.to_warning(), stacklevel=stacklevel)


@dataclass
class DataQualityReport:
    """A report of data quality issues.

    Attributes:
        issues: A list of data quality issues
        num_rows: The number of rows in the dataset
        num_fields: The number of fields in the dataset
        sources: A mapping of source identifiers to (num_rows, num_fields) tuples
            for composite charts with multiple data sources.
    """

    issues: list[DataQualityIssue] = field(default_factory=list)
    num_rows: int = 0
    num_fields: int = 0
    sources: dict[str, tuple[int, int]] = field(default_factory=dict)

    @property
    def has_warnings(self) -> bool:
        """Check if the report contains any warnings."""
        return any(issue.severity == "warning" for issue in self.issues)

    @property
    def has_errors(self) -> bool:
        """Check if the report contains any errors."""
        return any(issue.severity == "error" for issue in self.issues)

    @property
    def has_issues(self) -> bool:
        """Check if the report contains any issues."""
        return len(self.issues) > 0

    def warnings(self) -> list[DataQualityIssue]:
        """Get all warning-level issues."""
        return [issue for issue in self.issues if issue.severity == "warning"]

    def errors(self) -> list[DataQualityIssue]:
        """Get all error-level issues."""
        return [issue for issue in self.issues if issue.severity == "error"]

    def by_type(self, issue_type: str) -> list[DataQualityIssue]:
        """Get all issues of a specific type."""
        return [issue for issue in self.issues if issue.type == issue_type]

    def by_source(self, source: str) -> list[DataQualityIssue]:
        """Get all issues from a specific source."""
        return [issue for issue in self.issues if issue.source == source]

    def to_dict(self) -> dict[str, Any]:
        """Convert to a dictionary representation."""
        return {
            "issues": [issue.to_dict() for issue in self.issues],
            "num_rows": self.num_rows,
            "num_fields": self.num_fields,
            "has_warnings": self.has_warnings,
            "has_errors": self.has_errors,
            "sources": self.sources,
        }

    def to_json(self, indent: int | None = 2) -> str:
        """Convert to a JSON string representation.

        Parameters
        ----------
        indent : int, default 2
            Indentation level for pretty-printing. Use None for compact output.

        Returns
        -------
        str
            JSON string representation of the report.
        """
        return json.dumps(self.to_dict(), indent=indent, default=str)

    def emit_warnings(self, stacklevel: int = 4) -> None:
        """Emit all issues as warnings.

        Parameters
        ----------
        stacklevel : int, default 4
            Stack level for warning. Adjust if calling from nested functions.
        """
        for issue in self.issues:
            issue.emit_warning(stacklevel=stacklevel)

    def summary(self) -> str:
        """Get a human-readable summary of the report.

        Returns
        -------
        str
            A summary string describing the issues found.
        """
        if not self.issues:
            return "No data quality issues detected."

        parts = [f"Data quality report ({len(self.issues)} issue(s)):"]

        type_counts: dict[str, int] = {}
        severity_counts: dict[str, int] = {}
        for issue in self.issues:
            type_counts[issue.type] = type_counts.get(issue.type, 0) + 1
            severity_counts[issue.severity] = severity_counts.get(issue.severity, 0) + 1

        if severity_counts:
            parts.append(
                "  Severity: "
                + ", ".join(f"{k}: {v}" for k, v in sorted(severity_counts.items()))
            )
        if type_counts:
            parts.append(
                "  Types: " + ", ".join(f"{k}: {v}" for k, v in sorted(type_counts.items()))
            )

        for issue in self.issues:
            source_prefix = f"[{issue.source}] " if issue.source else ""
            parts.append(f"  - {issue.severity.upper()}: {source_prefix}{issue.message}")

        return "\n".join(parts)

    def __iter__(self) -> Iterator[DataQualityIssue]:
        return iter(self.issues)

    def __len__(self) -> int:
        return len(self.issues)

    def __bool__(self) -> bool:
        return self.has_issues

    def __add__(self, other: DataQualityReport) -> DataQualityReport:
        """Combine two reports."""
        if not isinstance(other, DataQualityReport):
            return NotImplemented

        combined = DataQualityReport(
            issues=list(self.issues) + list(other.issues),
            num_rows=self.num_rows + other.num_rows,
            num_fields=max(self.num_fields, other.num_fields),
            sources={**self.sources, **other.sources},
        )
        return combined

    def __iadd__(self, other: DataQualityReport) -> DataQualityReport:
        """Combine with another report in-place."""
        if not isinstance(other, DataQualityReport):
            return NotImplemented

        self.issues.extend(other.issues)
        self.num_rows += other.num_rows
        self.num_fields = max(self.num_fields, other.num_fields)
        self.sources.update(other.sources)
        return self


class DataQualityChecker:
    """Check for data quality issues in a dataset.

    This class provides methods to detect various data quality issues
    that may affect the quality of Altair visualizations.

    Attributes:
        high_cardinality_threshold: The threshold for considering a field
            as having high cardinality. Defaults to 50 unique values.
        mixed_type_threshold: The threshold (as a fraction) of non-dominant
            types needed to flag a field as having mixed types. Defaults to 0.1.
    """

    high_cardinality_threshold: ClassVar[int] = 50
    mixed_type_threshold: ClassVar[float] = 0.1

    @classmethod
    def _to_narwhals(cls, data: DataType) -> nw.DataFrame[Any] | None:
        """Convert data to narwhals DataFrame if possible."""
        if data is None or data is Undefined:
            return None

        if isinstance(data, dict):
            values = data.get("values", None)
            if values is None:
                return None
            try:
                import pandas as pd

                return nw.from_native(pd.DataFrame(values), eager_only=True)
            except Exception:
                return None

        try:
            return to_eager_narwhals_dataframe(data)
        except Exception:
            return None

    @classmethod
    def _count_missing(cls, data: nw.DataFrame[Any], field: str) -> int:
        """Count missing values in a field."""
        try:
            return int(data.select(nw.col(field).is_null().sum()).item())
        except Exception:
            return 0

    @classmethod
    def _count_unique(cls, data: nw.DataFrame[Any], field: str) -> int:
        """Count unique values in a field."""
        try:
            return int(data.select(nw.col(field).n_unique()).item())
        except Exception:
            return 0

    @classmethod
    def _get_type(cls, value: Any) -> str:
        """Get a string representation of a value's type."""
        if value is None:
            return "null"
        if isinstance(value, (int, float)):
            return "numeric"
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, str):
            return "string"
        if hasattr(value, "isoformat"):
            return "datetime"
        if isinstance(value, (list, tuple)):
            return "array"
        if isinstance(value, dict):
            return "object"
        return type(value).__name__

    @classmethod
    def _detect_mixed_types(
        cls, data: nw.DataFrame[Any], field: str, total_rows: int, mt_threshold: float
    ) -> DataQualityIssue | None:
        """Detect mixed types in a field by looking at actual values."""
        try:
            values = data.select(nw.col(field)).to_native()
            if is_pandas_dataframe(values):
                values = values[field].tolist()
            elif is_polars_dataframe(values):
                values = values[field].to_list()

            type_counts: dict[str, int] = {}
            for val in values:
                val_type = cls._get_type(val)
                type_counts[val_type] = type_counts.get(val_type, 0) + 1

            if len(type_counts) <= 1:
                return None

            null_count = type_counts.get("null", 0)
            effective_count = total_rows - null_count

            if effective_count == 0:
                return None

            sorted_types = sorted(
                [(t, c) for t, c in type_counts.items() if t != "null"],
                key=lambda x: x[1],
                reverse=True,
            )

            if len(sorted_types) < 2:
                return None

            dominant_type, dominant_count = sorted_types[0]

            fraction_non_dominant = 1.0 - (dominant_count / effective_count)

            if fraction_non_dominant >= mt_threshold:
                return DataQualityIssue(
                    field=field,
                    type="mixed_types",
                    severity="warning",
                    message=f"Field '{field}' contains mixed types: {', '.join(f'{t} ({c})' for t, c in sorted_types[:3])}",
                    details={
                        "type_counts": type_counts,
                        "dominant_type": dominant_type,
                        "fraction_non_dominant": fraction_non_dominant,
                    },
                )
        except Exception:
            pass
        return None

    @classmethod
    def _detect_date_format(cls, value: str) -> str | None:
        """Attempt to detect the format of a date string."""
        for pattern, fmt in DATE_FORMATS:
            if pattern.match(value):
                return fmt
        return None

    @classmethod
    def _detect_mixed_date_formats(
        cls, data: nw.DataFrame[Any], field: str
    ) -> DataQualityIssue | None:
        """Detect mixed date formats in a string field."""
        try:
            values = data.select(nw.col(field)).to_native()
            if is_pandas_dataframe(values):
                values = values[field].tolist()
            elif is_polars_dataframe(values):
                values = values[field].to_list()

            format_counts: dict[str, int] = {}
            for val in values:
                if val is None or not isinstance(val, str):
                    continue
                fmt = cls._detect_date_format(val)
                if fmt is not None:
                    format_counts[fmt] = format_counts.get(fmt, 0) + 1

            if len(format_counts) > 1:
                return DataQualityIssue(
                    field=field,
                    type="mixed_date_formats",
                    severity="warning",
                    message=f"Field '{field}' contains mixed date formats: {', '.join(format_counts.keys())}",
                    details={
                        "format_counts": format_counts,
                    },
                )
        except Exception:
            pass
        return None

    @classmethod
    def _collect_chart_data(
        cls, chart: Any, source_prefix: str = ""
    ) -> list[tuple[str, Any]]:
        """Recursively collect data from a chart and its children.

        Parameters
        ----------
        chart : Any
            An Altair chart object.
        source_prefix : str, default ''
            Prefix to use for source identifiers.

        Returns
        -------
        list[tuple[str, Any]]
            List of (source_identifier, data) tuples.
        """
        collected: list[tuple[str, Any]] = []

        chart_type = type(chart).__name__
        chart_name = getattr(chart, "name", Undefined)
        name_suffix = f"({chart_name})" if chart_name is not Undefined and chart_name else ""
        chart_label = f"{chart_type}{name_suffix}"

        current_source = f"{source_prefix}{chart_label}" if source_prefix else chart_label

        data = getattr(chart, "data", Undefined)
        if data is not Undefined and data is not None:
            collected.append((current_source, data))

        for attr in COMPOSITE_CHILD_ATTRS:
            children = getattr(chart, attr, None)
            if children and isinstance(children, (list, tuple)):
                for i, child in enumerate(children):
                    child_source = f"{current_source}.{attr}[{i}]"
                    collected.extend(cls._collect_chart_data(child, source_prefix=f"{child_source}/"))

        for attr in COMPOSITE_SPEC_ATTRS:
            spec = getattr(chart, attr, Undefined)
            if spec is not Undefined and spec is not None:
                spec_source = f"{current_source}.{attr}"
                collected.extend(cls._collect_chart_data(spec, source_prefix=f"{spec_source}/"))

        return collected

    @classmethod
    def check_chart(
        cls,
        chart: Any,
        check_missing: bool = True,
        check_high_cardinality: bool = True,
        check_mixed_types: bool = True,
        check_mixed_date_formats: bool = True,
        high_cardinality_threshold: int | None = None,
        mixed_type_threshold: float | None = None,
        recursive: bool = True,
    ) -> DataQualityReport:
        """Check a chart's data (and optionally its sub-charts) for quality issues.

        Parameters
        ----------
        chart : Any
            An Altair chart object.
        check_missing : bool, default True
            Whether to check for missing values.
        check_high_cardinality : bool, default True
            Whether to check for high cardinality fields.
        check_mixed_types : bool, default True
            Whether to check for fields with mixed data types.
        check_mixed_date_formats : bool, default True
            Whether to check for fields with mixed date formats.
        high_cardinality_threshold : int, optional
            Threshold for high cardinality detection. If not provided, uses
            the class default of 50.
        mixed_type_threshold : float, optional
            Threshold (fraction) for mixed type detection. If not provided,
            uses the class default of 0.1 (10%).
        recursive : bool, default True
            Whether to recursively check composite charts (layer, hconcat,
            vconcat, facet, repeat).

        Returns
        -------
        DataQualityReport
            A report containing all detected data quality issues.
        """
        report = DataQualityReport()

        hc_threshold = (
            high_cardinality_threshold
            if high_cardinality_threshold is not None
            else cls.high_cardinality_threshold
        )
        mt_threshold = (
            mixed_type_threshold
            if mixed_type_threshold is not None
            else cls.mixed_type_threshold
        )

        if recursive:
            data_sources = cls._collect_chart_data(chart)
        else:
            data = getattr(chart, "data", Undefined)
            if data is not Undefined and data is not None:
                chart_type = type(chart).__name__
                chart_name = getattr(chart, "name", Undefined)
                name_suffix = f"({chart_name})" if chart_name is not Undefined and chart_name else ""
                chart_label = f"{chart_type}{name_suffix}"
                data_sources = [(chart_label, data)]
            else:
                data_sources = []

        for source, data in data_sources:
            source_report = cls.check(
                data,
                check_missing=check_missing,
                check_high_cardinality=check_high_cardinality,
                check_mixed_types=check_mixed_types,
                check_mixed_date_formats=check_mixed_date_formats,
                high_cardinality_threshold=hc_threshold,
                mixed_type_threshold=mt_threshold,
            )

            for issue in source_report.issues:
                issue.source = source

            if source_report.num_rows > 0:
                report.sources[source] = (source_report.num_rows, source_report.num_fields)

            report += source_report

        return report

    @classmethod
    def check(
        cls,
        data: DataType,
        check_missing: bool = True,
        check_high_cardinality: bool = True,
        check_mixed_types: bool = True,
        check_mixed_date_formats: bool = True,
        high_cardinality_threshold: int | None = None,
        mixed_type_threshold: float | None = None,
    ) -> DataQualityReport:
        """Check a dataset for data quality issues.

        Parameters
        ----------
        data : DataType
            The dataset to check. Can be a DataFrame, dict with 'values',
            or other Altair-supported data type.
        check_missing : bool, default True
            Whether to check for missing values.
        check_high_cardinality : bool, default True
            Whether to check for high cardinality fields.
        check_mixed_types : bool, default True
            Whether to check for fields with mixed data types.
        check_mixed_date_formats : bool, default True
            Whether to check for fields with mixed date formats.
        high_cardinality_threshold : int, optional
            Threshold for high cardinality detection. If not provided, uses
            the class default of 50.
        mixed_type_threshold : float, optional
            Threshold (fraction) for mixed type detection. If not provided,
            uses the class default of 0.1 (10%).

        Returns
        -------
        DataQualityReport
            A report containing all detected data quality issues.
        """
        report = DataQualityReport()

        if data is None or data is Undefined:
            return report

        hc_threshold = (
            high_cardinality_threshold
            if high_cardinality_threshold is not None
            else cls.high_cardinality_threshold
        )
        mt_threshold = (
            mixed_type_threshold
            if mixed_type_threshold is not None
            else cls.mixed_type_threshold
        )

        df = cls._to_narwhals(data)
        if df is None:
            return report

        report.num_rows = len(df)
        report.num_fields = len(df.columns)

        if report.num_rows == 0:
            return report

        for field in df.columns:
            if check_missing:
                missing_count = cls._count_missing(df, field)
                if missing_count > 0:
                    missing_pct = (missing_count / report.num_rows) * 100
                    report.issues.append(
                        DataQualityIssue(
                            field=field,
                            type="missing_values",
                            severity="warning" if missing_count < report.num_rows else "error",
                            message=f"Field '{field}' has {missing_count} ({missing_pct:.1f}%) missing values",
                            details={
                                "missing_count": missing_count,
                                "missing_percentage": missing_pct,
                            },
                        )
                    )

            if check_high_cardinality:
                unique_count = cls._count_unique(df, field)
                if unique_count >= hc_threshold:
                    unique_pct = (unique_count / report.num_rows) * 100
                    report.issues.append(
                        DataQualityIssue(
                            field=field,
                            type="high_cardinality",
                            severity="warning",
                            message=f"Field '{field}' has high cardinality: {unique_count} unique values ({unique_pct:.1f}% of {report.num_rows} rows)",
                            details={
                                "unique_count": unique_count,
                                "unique_percentage": unique_pct,
                                "threshold": hc_threshold,
                            },
                        )
                    )

            if check_mixed_types:
                issue = cls._detect_mixed_types(df, field, report.num_rows, mt_threshold)
                if issue is not None:
                    report.issues.append(issue)

            if check_mixed_date_formats:
                issue = cls._detect_mixed_date_formats(df, field)
                if issue is not None:
                    report.issues.append(issue)

        return report
