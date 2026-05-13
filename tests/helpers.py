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


def read_chart_file(
    filepath: Path | str,
    format: str | None = None,
) -> Any:
    """Read a chart file that was previously saved.

    Parameters
    ----------
    filepath : Path | str
        Path to the saved chart file.
    format : str | None
        Format to use (json, html, png, svg, pdf, vega).
        If None, infer from filepath extension.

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
    starts_with_doctype: bool = False,
    ends_with_html: bool = False,
    starts_with_style: bool = False,
    ends_with_script: bool = False,
    contains_cdn: bool | None = None,
    contains_cdn_jsdelivr: bool | None = None,
    contains_inline_scripts: bool | None = None,
    contains_vega: bool | None = None,
    contains_vega_lite: bool | None = None,
    contains_vega_embed: bool | None = None,
    contains_vega_version: str | None = None,
    contains_vegalite_version: str | None = None,
    contains_vegaembed_version: str | None = None,
    contains_requirejs: bool | None = None,
    contains_data: bool = False,
    contains_datasets: bool = False,
    contains_theme: bool = False,
    contains_theme_colors: bool = False,
    contains_exact_strings: list[str] | None = None,
    not_contains_strings: list[str] | None = None,
) -> None:
    """Assert that HTML content meets expected criteria.

    Parameters
    ----------
    content : str
        The HTML content to check.
    starts_with_doctype : bool
        Check if content starts with <!DOCTYPE html>.
    ends_with_html : bool
        Check if content ends with </html>.
    starts_with_style : bool
        Check if content starts with <style>.
    ends_with_script : bool
        Check if content ends with </script>.
    contains_cdn : bool | None
        Check if content contains CDN references.
    contains_cdn_jsdelivr : bool | None
        Check if content contains cdn.jsdelivr.net references.
    contains_inline_scripts : bool | None
        Check if content contains inline <script> tags.
    contains_vega : bool | None
        Check if content references vega.
    contains_vega_lite : bool | None
        Check if content references vega-lite.
    contains_vega_embed : bool | None
        Check if content references vega-embed.
    contains_vega_version : str | None
        Check if content contains specific vega version (e.g., "4.0").
    contains_vegalite_version : str | None
        Check if content contains specific vega-lite version (e.g., "3.0").
    contains_vegaembed_version : str | None
        Check if content contains specific vega-embed version (e.g., "3.12").
    contains_requirejs : bool | None
        Check if content contains require().
    contains_data : bool
        Check if content contains chart data.
    contains_datasets : bool
        Check if content contains datasets key.
    contains_theme : bool
        Check if content contains theme-related keys.
    contains_theme_colors : bool
        Check if content contains dark theme colors (#333, #fff, #888).
    contains_exact_strings : list[str] | None
        List of exact strings that should be present in content.
    not_contains_strings : list[str] | None
        List of strings that should NOT be present in content.
    """
    if starts_with_doctype:
        assert content.startswith("<!DOCTYPE html>")

    if ends_with_html:
        assert content.endswith("</html>")

    if starts_with_style:
        assert content.startswith("<style>")

    if ends_with_script:
        assert content.endswith("</script>")

    if contains_cdn is True:
        assert 'src="https://cdn.jsdelivr.net' in content
    elif contains_cdn is False:
        assert 'src="https://cdn.jsdelivr.net' not in content

    if contains_cdn_jsdelivr is True:
        assert "cdn.jsdelivr.net" in content
    elif contains_cdn_jsdelivr is False:
        assert "cdn.jsdelivr.net" not in content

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

    if contains_vega_version is not None:
        assert f"vega@{contains_vega_version}" in content

    if contains_vegalite_version is not None:
        assert f"vega-lite@{contains_vegalite_version}" in content

    if contains_vegaembed_version is not None:
        assert f"vega-embed@{contains_vegaembed_version}" in content

    if contains_requirejs is True:
        assert "require(" in content
    elif contains_requirejs is False:
        assert "require(" not in content

    if contains_data:
        assert (
            "datasets" in content
            or '"values"' in content
            or "data-" in content
        )

    if contains_datasets:
        assert "datasets" in content

    if contains_theme:
        assert '"background"' in content
        assert '"axis"' in content

    if contains_theme_colors:
        assert '"#333"' in content
        assert '"#fff"' in content
        assert '"#888"' in content

    if contains_exact_strings is not None:
        for s in contains_exact_strings:
            assert s in content, f"Expected string '{s}' not found in content"

    if not_contains_strings is not None:
        for s in not_contains_strings:
            assert s not in content, f"Unexpected string '{s}' found in content"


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


def assert_mimebundle_contains_spec(
    bundle: dict[str, Any],
    mime_type: str,
    expected_spec: dict[str, Any],
) -> None:
    """Assert that a mimebundle contains the expected spec.

    Parameters
    ----------
    bundle : dict[str, Any]
        The mimebundle dictionary.
    mime_type : str
        The MIME type to check (e.g., "application/json", "application/vnd.vegalite.v6+json").
    expected_spec : dict[str, Any]
        The expected specification.
    """
    assert mime_type in bundle
    assert bundle[mime_type] == expected_spec


def assert_vega_spec_has_schema(
    spec: dict[str, Any],
    version: str,
) -> None:
    """Assert that a Vega spec has the correct $schema field.

    Parameters
    ----------
    spec : dict[str, Any]
        The Vega specification.
    version : str
        The expected Vega version (e.g., "6").
    """
    expected_schema = f"https://vega.github.io/schema/vega/v{version}.json"
    assert spec["$schema"] == expected_schema


def compare_multiple_saved_files_equal(
    chart: Chart,
    filepaths: list[Path | str],
    format: str | None = None,
    save_kwargs_list: list[dict[str, Any]] | None = None,
) -> bool:
    """Save the same chart to multiple file paths and verify all contents are equal.

    Parameters
    ----------
    chart : Chart
        The chart to save.
    filepaths : list[Path | str]
        List of file paths to save to.
    format : str | None
        Format to use. If None, infer from file extension.
    save_kwargs_list : list[dict[str, Any]] | None
        List of keyword arguments for each save operation.
        If None, uses empty kwargs for all.

    Returns
    -------
    bool
        True if all contents are equal.
    """
    if save_kwargs_list is None:
        save_kwargs_list = [{} for _ in filepaths]

    if len(filepaths) != len(save_kwargs_list):
        raise ValueError("filepaths and save_kwargs_list must have the same length")

    contents = []
    for filepath, save_kwargs in zip(filepaths, save_kwargs_list):
        content = save_and_read_chart(chart, filepath, format=format, **save_kwargs)
        contents.append(content)

    first_content = contents[0]
    for content in contents[1:]:
        assert content == first_content

    return True
