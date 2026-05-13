from __future__ import annotations

import io
import json
import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from altair.vegalite.v6.api import Chart


@contextmanager
def temp_file_with_suffix(
    suffix: str,
) -> Generator[Path, None, None]:
    """Context manager for creating a temporary file with a specific suffix.

    Similar to tempfile.mkstemp but returns a Path and handles cleanup.
    """
    fid, filename = tempfile.mkstemp(suffix="." + suffix)
    try:
        os.close(fid)
        yield Path(filename)
    finally:
        Path(filename).unlink(missing_ok=True)


@contextmanager
def temp_chart_file(
    suffix: str = "json",
) -> Generator[Path, None, None]:
    """Context manager for creating a temporary file for saving charts.

    Parameters
    ----------
    suffix : str
        File suffix without the dot (e.g., "json", "html", "png").
    """
    fid, filename = tempfile.mkstemp(suffix="." + suffix)
    os.close(fid)
    try:
        yield Path(filename)
    finally:
        Path(filename).unlink(missing_ok=True)


def save_and_read_chart(
    chart: Chart,
    filepath: Path | str,
    format: str | None = None,
    **save_kwargs: Any,
) -> Any:
    """Save a chart to a file and read its contents.

    Parameters
    ----------
    chart : Chart
        The chart to save.
    filepath : Path | str
        Path to save the chart to.
    format : str | None
        Format to use (json, html, png, svg, pdf, vega).
        If None, infer from filepath extension.
    **save_kwargs
        Additional keyword arguments passed to chart.save().

    Returns
    -------
    Any
        The file contents. For JSON/vega formats, returns parsed dict.
        For text formats (html, svg), returns string.
        For binary formats (png, pdf), returns bytes.
    """
    if format is None:
        format = Path(filepath).suffix.lstrip(".")

    is_binary = format in {"png", "pdf"}

    chart.save(filepath, format=format, **save_kwargs)

    if format in {"json", "vega"}:
        with open(filepath, "r") as f:
            return json.load(f)
    elif is_binary:
        with open(filepath, "rb") as f:
            return f.read()
    else:
        with open(filepath, "r") as f:
            return f.read()


def save_and_compare_json(
    chart: Chart,
    filepath: Path | str,
    expected_spec: dict[str, Any] | None = None,
    **save_kwargs: Any,
) -> dict[str, Any]:
    """Save chart as JSON and compare with expected spec (optional).

    Parameters
    ----------
    chart : Chart
        The chart to save.
    filepath : Path | str
        Path to save the chart to.
    expected_spec : dict[str, Any] | None
        Optional expected specification to compare against.
    **save_kwargs
        Additional keyword arguments passed to chart.save().

    Returns
    -------
    dict[str, Any]
        The saved JSON specification.
    """
    actual_spec = save_and_read_chart(chart, filepath, format="json", **save_kwargs)

    if expected_spec is not None:
        assert actual_spec == expected_spec

    return actual_spec


def assert_json_has_schema(spec: dict[str, Any]) -> None:
    """Assert that a JSON spec has the expected $schema field."""
    assert "$schema" in spec
    assert spec["$schema"].startswith("http")


def assert_html_content(
    content: str,
    *,
    starts_with_doctype: bool = True,
    contains_cdn: bool | None = None,
    contains_inline_scripts: bool | None = None,
    contains_vega: bool | None = None,
    contains_vega_lite: bool | None = None,
    contains_vega_embed: bool | None = None,
    contains_data: bool = True,
) -> None:
    """Assert that HTML content meets expected criteria.

    Parameters
    ----------
    content : str
        The HTML content to check.
    starts_with_doctype : bool
        Check if content starts with <!DOCTYPE html>.
    contains_cdn : bool | None
        Check if content contains CDN references.
    contains_inline_scripts : bool | None
        Check if content contains inline <script> tags.
    contains_vega : bool | None
        Check if content references vega.
    contains_vega_lite : bool | None
        Check if content references vega-lite.
    contains_vega_embed : bool | None
        Check if content references vega-embed.
    contains_data : bool
        Check if content contains chart data.
    """
    if starts_with_doctype:
        assert content.startswith("<!DOCTYPE html>")

    if contains_cdn is True:
        assert 'src="https://cdn.jsdelivr.net' in content
    elif contains_cdn is False:
        assert 'src="https://cdn.jsdelivr.net' not in content

    if contains_inline_scripts is True:
        assert '<script type="text/javascript">' in content
    elif contains_inline_scripts is False:
        assert '<script type="text/javascript">' not in content

    if contains_vega is True:
        assert "vega" in content.lower()
    elif contains_vega is False:
        assert "vega" not in content.lower()

    if contains_vega_lite is True:
        assert "vega-lite" in content.lower()
    elif contains_vega_lite is False:
        assert "vega-lite" not in content.lower()

    if contains_vega_embed is True:
        assert "vega-embed" in content.lower()
    elif contains_vega_embed is False:
        assert "vega-embed" not in content.lower()

    if contains_data:
        assert (
            "datasets" in content
            or '"values"' in content
            or "data-" in content
        )


def assert_png_content(content: bytes) -> None:
    """Assert that bytes content is a valid PNG."""
    assert content.startswith(b"\x89PNG")


def assert_pdf_content(content: bytes) -> None:
    """Assert that bytes content is a valid PDF."""
    assert content.startswith(b"%PDF-")


def assert_svg_content(content: str) -> None:
    """Assert that content is a valid SVG."""
    assert content.startswith("<svg")


def assert_vega_spec(spec: dict[str, Any]) -> None:
    """Assert that a spec is a valid Vega (not Vega-Lite) specification."""
    assert "$schema" in spec
    assert "vega/v" in spec["$schema"]
    assert "vega-lite" not in spec["$schema"]
    assert "marks" in spec
    assert "scales" in spec


def save_to_memory_and_assert(
    chart: Chart,
    format: str,
    **save_kwargs: Any,
) -> Any:
    """Save a chart to an in-memory buffer and return the content.

    Parameters
    ----------
    chart : Chart
        The chart to save.
    format : str
        Format to use (json, html, png, svg, pdf, vega).
    **save_kwargs
        Additional keyword arguments passed to chart.save().

    Returns
    -------
    Any
        The saved content.
    """
    if format in {"pdf", "png"}:
        buffer = io.BytesIO()
    else:
        buffer = io.StringIO()

    chart.save(buffer, format=format, **save_kwargs)
    buffer.seek(0)
    content = buffer.read()

    if format in {"json", "vega"}:
        return json.loads(content)

    return content


def compare_saved_files_equal(
    chart: Chart,
    filepath1: Path | str,
    filepath2: Path | str,
    format: str | None = None,
    **save_kwargs: Any,
) -> bool:
    """Save the same chart to two different file paths and verify contents are equal.

    Parameters
    ----------
    chart : Chart
        The chart to save.
    filepath1 : Path | str
        First file path.
    filepath2 : Path | str
        Second file path.
    format : str | None
        Format to use. If None, infer from file extension.
    **save_kwargs
        Additional keyword arguments passed to chart.save().

    Returns
    -------
    bool
        True if contents are equal.
    """
    content1 = save_and_read_chart(chart, filepath1, format=format, **save_kwargs)
    content2 = save_and_read_chart(chart, filepath2, format=format, **save_kwargs)

    assert content1 == content2
    return True
