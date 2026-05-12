"""Unit tests for the save module.
"""
from __future__ import annotations

import io
import json
import operator
import os
import pathlib
import tempfile
import warnings
from typing import Any

import pandas as pd
import pytest

import altair as alt
from altair.utils.save import (
    _get_output_mode,
    _handle_html_format,
    _handle_image_format,
    _handle_json_format,
    _resolve_format,
    _validate_and_resolve_kwargs,
    _validate_mode,
    write_file_or_filename,
)
from tests import skip_requires_vl_convert


@pytest.fixture
def basic_chart() -> alt.Chart:
    """Fixture for a basic bar chart."""
    data = pd.DataFrame({"a": ["A", "B", "C"], "b": [28, 55, 43]})
    return alt.Chart(data).mark_bar().encode(x="a", y="b")


@pytest.fixture
def vegalite_spec(basic_chart: alt.Chart) -> dict[str, Any]:
    """Fixture for a Vega-Lite spec."""
    return basic_chart.to_dict(context={"pre_transform": False})


class TestWriteFileOrFilename:
    """Tests for the write_file_or_filename function."""

    def test_write_to_string_path(self) -> None:
        content = "test content"
        fd, path = tempfile.mkstemp()
        os.close(fd)
        try:
            write_file_or_filename(path, content)
            with open(path, "r") as f:
                assert f.read() == content
        finally:
            os.unlink(path)

    def test_write_to_pathlib_path(self) -> None:
        content = "test content"
        fd, path = tempfile.mkstemp()
        os.close(fd)
        try:
            write_file_or_filename(pathlib.Path(path), content)
            with open(path, "r") as f:
                assert f.read() == content
        finally:
            os.unlink(path)

    def test_write_to_file_like_object(self) -> None:
        content = "test content"
        f = io.StringIO()
        write_file_or_filename(f, content)
        f.seek(0)
        assert f.read() == content

    def test_write_binary_to_file_like_object(self) -> None:
        content = b"binary content"
        f = io.BytesIO()
        write_file_or_filename(f, content, mode="wb")
        f.seek(0)
        assert f.read() == content


class TestResolveFormat:
    """Tests for the _resolve_format function."""

    def test_explicit_format(self) -> None:
        assert _resolve_format("json", io.StringIO(), False) == "json"
        assert _resolve_format("html", io.StringIO(), False) == "html"
        assert _resolve_format("png", io.StringIO(), False) == "png"

    def test_infer_format_from_string_path(self) -> None:
        assert _resolve_format(None, "/path/to/chart.json", False) == "json"
        assert _resolve_format(None, "/path/to/chart.html", False) == "html"
        assert _resolve_format(None, "/path/to/chart.svg", False) == "svg"
        assert _resolve_format(None, "/path/to/chart.png", False) == "png"
        assert _resolve_format(None, "/path/to/chart.pdf", False) == "pdf"
        assert _resolve_format(None, "/path/to/chart.vega", False) == "vega"

    def test_infer_format_from_pathlib_path(self) -> None:
        assert _resolve_format(None, pathlib.Path("/path/to/chart.json"), False) == "json"
        assert _resolve_format(None, pathlib.Path("/path/to/chart.html"), False) == "html"

    def test_no_format_and_file_like_object_raises(self) -> None:
        with pytest.raises(ValueError, match="must specify file format"):
            _resolve_format(None, io.StringIO(), False)

    def test_inline_warning_for_non_html_format(self) -> None:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            result = _resolve_format("json", io.StringIO(), inline=True)
            assert result == "json"
            assert len(w) == 1
            assert "inline argument ignored" in str(w[0].message)

    def test_inline_no_warning_for_html_format(self) -> None:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            result = _resolve_format("html", io.StringIO(), inline=True)
            assert result == "html"
            assert len(w) == 0


class TestValidateMode:
    """Tests for the _validate_mode function."""

    def test_explicit_vegalite_mode(self) -> None:
        result = _validate_mode("vega-lite", {}, {"$schema": "test"}, "6.0.0")
        assert result == "vega-lite"

    def test_infer_mode_from_embed_options(self) -> None:
        result = _validate_mode(None, {"mode": "vega-lite"}, {"$schema": "test"}, "6.0.0")
        assert result == "vega-lite"

    def test_infer_mode_from_schema(self) -> None:
        spec = {"$schema": "https://vega.github.io/schema/vega-lite/v6.json"}
        result = _validate_mode(None, {}, spec, "6.0.0")
        assert result == "vega-lite"

    def test_default_mode(self) -> None:
        result = _validate_mode(None, {}, {}, "6.0.0")
        assert result == "vega-lite"

    def test_invalid_mode_raises(self) -> None:
        with pytest.raises(ValueError, match="mode must be 'vega-lite'"):
            _validate_mode("invalid", {}, {}, "6.0.0")

    def test_missing_vegalite_version_raises(self) -> None:
        with pytest.raises(ValueError, match="must specify vega-lite version"):
            _validate_mode("vega-lite", {}, {}, None)


class TestGetOutputMode:
    """Tests for the _get_output_mode function."""

    def test_binary_formats(self) -> None:
        assert _get_output_mode("png") == "binary"
        assert _get_output_mode("pdf") == "binary"

    def test_text_formats(self) -> None:
        assert _get_output_mode("json") == "text"
        assert _get_output_mode("html") == "text"
        assert _get_output_mode("svg") == "text"
        assert _get_output_mode("vega") == "text"


class TestValidateAndResolveKwargs:
    """Tests for the _validate_and_resolve_kwargs function."""

    def test_default_encoding(self) -> None:
        encoding, remaining = _validate_and_resolve_kwargs({})
        assert encoding == "utf-8"
        assert remaining == {}

    def test_custom_encoding(self) -> None:
        encoding, remaining = _validate_and_resolve_kwargs({"encoding": "latin-1"})
        assert encoding == "latin-1"
        assert remaining == {"encoding": "latin-1"}

    def test_webdriver_deprecation_warning(self) -> None:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            encoding, remaining = _validate_and_resolve_kwargs({"webdriver": "chrome"})
            assert encoding == "utf-8"
            assert "webdriver" not in remaining
            assert len(w) == 1
            assert "webdriver argument is not relevant" in str(w[0].message)


class TestHandleJsonFormat:
    """Tests for the _handle_json_format function."""

    def test_basic_json_save(self, vegalite_spec: dict[str, Any]) -> None:
        out = io.StringIO()
        _handle_json_format(vegalite_spec, out, {}, "utf-8")
        out.seek(0)
        content = out.read()
        loaded_spec = json.loads(content)
        assert loaded_spec == vegalite_spec

    def test_json_with_custom_kwds(self, vegalite_spec: dict[str, Any]) -> None:
        out = io.StringIO()
        _handle_json_format(vegalite_spec, out, {"indent": 2, "sort_keys": True}, "utf-8")
        out.seek(0)
        content = out.read()
        loaded_spec = json.loads(content)
        assert loaded_spec == vegalite_spec


class TestHandleHtmlFormat:
    """Tests for the _handle_html_format function."""

    def test_html_cdn_mode(self, vegalite_spec: dict[str, Any]) -> None:
        out = io.StringIO()
        _handle_html_format(
            spec=vegalite_spec,
            fp=out,
            inner_mode="vega-lite",
            vega_version=alt.VEGA_VERSION,
            vegalite_version=alt.VEGALITE_VERSION,
            vegaembed_version=alt.VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            encoding="utf-8",
            inline=False,
        )
        out.seek(0)
        content = out.read()
        assert content.startswith("<!DOCTYPE html>")
        assert 'src="https://cdn.jsdelivr.net' in content

    @skip_requires_vl_convert
    def test_html_inline_mode(self, vegalite_spec: dict[str, Any]) -> None:
        out = io.StringIO()
        _handle_html_format(
            spec=vegalite_spec,
            fp=out,
            inner_mode="vega-lite",
            vega_version=alt.VEGA_VERSION,
            vegalite_version=alt.VEGALITE_VERSION,
            vegaembed_version=alt.VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            encoding="utf-8",
            inline=True,
        )
        out.seek(0)
        content = out.read()
        assert content.startswith("<!DOCTYPE html>")
        assert 'src="https://cdn.jsdelivr.net' not in content
        assert "vega" in content.lower()
        assert "vega-lite" in content.lower()


class TestHandleImageFormat:
    """Tests for the _handle_image_format function."""

    @skip_requires_vl_convert
    def test_svg_format(self, vegalite_spec: dict[str, Any]) -> None:
        out = io.StringIO()
        _handle_image_format(
            spec=vegalite_spec,
            format="svg",
            fp=out,
            inner_mode="vega-lite",
            vega_version=alt.VEGA_VERSION,
            vegalite_version=alt.VEGALITE_VERSION,
            vegaembed_version=alt.VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            encoding="utf-8",
            scale_factor=1,
            engine="vl-convert",
        )
        out.seek(0)
        content = out.read()
        assert content.startswith("<svg")

    @skip_requires_vl_convert
    def test_png_format(self, vegalite_spec: dict[str, Any]) -> None:
        out = io.BytesIO()
        _handle_image_format(
            spec=vegalite_spec,
            format="png",
            fp=out,
            inner_mode="vega-lite",
            vega_version=alt.VEGA_VERSION,
            vegalite_version=alt.VEGALITE_VERSION,
            vegaembed_version=alt.VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            encoding="utf-8",
            scale_factor=1,
            engine="vl-convert",
        )
        out.seek(0)
        content = out.read()
        assert content.startswith(b"\x89PNG")

    @skip_requires_vl_convert
    def test_pdf_format(self, vegalite_spec: dict[str, Any]) -> None:
        out = io.BytesIO()
        _handle_image_format(
            spec=vegalite_spec,
            format="pdf",
            fp=out,
            inner_mode="vega-lite",
            vega_version=alt.VEGA_VERSION,
            vegalite_version=alt.VEGALITE_VERSION,
            vegaembed_version=alt.VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            encoding="utf-8",
            scale_factor=1,
            engine="vl-convert",
        )
        out.seek(0)
        content = out.read()
        assert content.startswith(b"%PDF-")

    @skip_requires_vl_convert
    def test_vega_format(self, vegalite_spec: dict[str, Any]) -> None:
        out = io.StringIO()
        _handle_image_format(
            spec=vegalite_spec,
            format="vega",
            fp=out,
            inner_mode="vega-lite",
            vega_version=alt.VEGA_VERSION,
            vegalite_version=alt.VEGALITE_VERSION,
            vegaembed_version=alt.VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            encoding="utf-8",
            scale_factor=1,
            engine="vl-convert",
        )
        out.seek(0)
        content = out.read()
        vega_spec = json.loads(content)
        assert "$schema" in vega_spec
        assert "marks" in vega_spec
        assert "scales" in vega_spec


class TestChartSaveApi:
    """Integration tests for the Chart.save() API to ensure backward compatibility."""

    def test_save_json(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        basic_chart.save(out, format="json")
        out.seek(0)
        content = out.read()
        spec = json.loads(content)
        assert "$schema" in spec

    def test_save_html(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        basic_chart.save(out, format="html")
        out.seek(0)
        content = out.read()
        assert content.startswith("<!DOCTYPE html>")
        assert 'src="https://cdn.jsdelivr.net' in content

    @skip_requires_vl_convert
    def test_save_vega(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        basic_chart.save(out, format="vega")
        out.seek(0)
        content = out.read()
        vega_spec = json.loads(content)
        assert "$schema" in vega_spec
        assert "marks" in vega_spec
        assert "scales" in vega_spec

    @skip_requires_vl_convert
    def test_save_svg(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        basic_chart.save(out, format="svg")
        out.seek(0)
        content = out.read()
        assert content.startswith("<svg")

    @skip_requires_vl_convert
    def test_save_png(self, basic_chart: alt.Chart) -> None:
        out = io.BytesIO()
        basic_chart.save(out, format="png")
        out.seek(0)
        content = out.read()
        assert content.startswith(b"\x89PNG")

    @skip_requires_vl_convert
    def test_save_pdf(self, basic_chart: alt.Chart) -> None:
        out = io.BytesIO()
        basic_chart.save(out, format="pdf")
        out.seek(0)
        content = out.read()
        assert content.startswith(b"%PDF-")

    def test_format_inference_from_filename(self, basic_chart: alt.Chart) -> None:
        fd, json_path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        try:
            basic_chart.save(json_path)
            with open(json_path, "r") as f:
                content = f.read()
            spec = json.loads(content)
            assert "$schema" in spec
        finally:
            os.unlink(json_path)

        fd, html_path = tempfile.mkstemp(suffix=".html")
        os.close(fd)
        try:
            basic_chart.save(html_path)
            with open(html_path, "r") as f:
                content = f.read()
            assert content.startswith("<!DOCTYPE html>")
        finally:
            os.unlink(html_path)

    def test_unsupported_format_raises(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        with pytest.raises(ValueError, match="Unsupported format"):
            basic_chart.save(out, format="bogus")

    def test_inline_warning_for_non_html(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            basic_chart.save(out, format="json", inline=True)
            assert len(w) == 1
            assert "inline argument ignored" in str(w[0].message)

    def test_save_with_pathlib(self, basic_chart: alt.Chart) -> None:
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        try:
            basic_chart.save(pathlib.Path(path))
            with open(path, "r") as f:
                content = f.read()
            spec = json.loads(content)
            assert "$schema" in spec
        finally:
            os.unlink(path)

    def test_save_with_json_kwds(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        basic_chart.save(out, format="json", json_kwds={"indent": 2, "sort_keys": True})
        out.seek(0)
        content = out.read()
        spec = json.loads(content)
        assert "$schema" in spec

    def test_save_with_embed_options(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        basic_chart.save(
            out,
            format="html",
            embed_options={"actions": False, "theme": "dark"},
        )
        out.seek(0)
        content = out.read()
        assert content.startswith("<!DOCTYPE html>")

    def test_save_with_scale_factor(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        basic_chart.save(out, format="html", scale_factor=2.0)
        out.seek(0)
        content = out.read()
        assert content.startswith("<!DOCTYPE html>")

    def test_check_data_quality_returns_report(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        report = basic_chart.save(
            out,
            format="json",
            check_data_quality=True,
            data_quality_kwargs={"check_missing": True},
        )
        from altair.utils.data_quality import DataQualityReport

        assert isinstance(report, DataQualityReport)

    @skip_requires_vl_convert
    def test_save_html_inline(self, basic_chart: alt.Chart) -> None:
        out = io.StringIO()
        basic_chart.save(out, format="html", inline=True)
        out.seek(0)
        content = out.read()
        assert content.startswith("<!DOCTYPE html>")
        assert 'src="https://cdn.jsdelivr.net' not in content
        assert "vega" in content.lower()
        assert "vega-lite" in content.lower()


class TestCompositeChartSave:
    """Tests for saving composite charts (layered, concatenated, faceted)."""

    def _make_chart_type(self, chart_type: str) -> alt.Chart:
        data = pd.DataFrame(
            {
                "x": [28, 55, 43, 91],
                "y": [43, 91, 81, 53],
                "color": list("AABB"),
            }
        )
        base = (
            alt.Chart(data)
            .mark_point()
            .encode(
                x="x",
                y="y",
                color="color",
            )
        )

        op_dict = {
            "layer": operator.add,
            "hconcat": operator.or_,
            "vconcat": operator.and_,
        }

        if chart_type in {"layer", "hconcat", "vconcat"}:
            func = getattr(alt, chart_type)
            return func(base.mark_square(), base.mark_circle())
        elif chart_type == "facet":
            return base.facet("color")
        elif chart_type == "chart":
            return base
        else:
            raise ValueError(f"chart_type='{chart_type}' is not recognized")

    @pytest.mark.parametrize("chart_type", ["chart", "layer", "hconcat", "vconcat", "facet"])
    def test_composite_chart_save_json(self, chart_type: str) -> None:
        chart = self._make_chart_type(chart_type)
        out = io.StringIO()
        chart.save(out, format="json")
        out.seek(0)
        content = out.read()
        spec = json.loads(content)
        assert "$schema" in spec

    @pytest.mark.parametrize("chart_type", ["chart", "layer", "hconcat", "vconcat", "facet"])
    def test_composite_chart_save_html(self, chart_type: str) -> None:
        chart = self._make_chart_type(chart_type)
        out = io.StringIO()
        chart.save(out, format="html")
        out.seek(0)
        content = out.read()
        assert content.startswith("<!DOCTYPE html>")

    @pytest.mark.parametrize("chart_type", ["chart", "layer", "hconcat", "vconcat", "facet"])
    @skip_requires_vl_convert
    def test_composite_chart_save_vega(self, chart_type: str) -> None:
        chart = self._make_chart_type(chart_type)
        out = io.StringIO()
        chart.save(out, format="vega")
        out.seek(0)
        content = out.read()
        vega_spec = json.loads(content)
        assert "$schema" in vega_spec
