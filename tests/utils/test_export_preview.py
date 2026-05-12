from __future__ import annotations

import json
import os
import tempfile

import pandas as pd
import pytest

import altair as alt
from altair.utils.html import (
    ExportSummary,
    _analyze_data_embedding,
    _analyze_theme,
    _generate_warnings,
    build_export_summary,
    spec_to_export_preview_html,
)
from altair.utils.save import _generate_content_and_summary, preview_export
from altair.vegalite.v6.display import (
    VEGAEMBED_VERSION,
    VEGALITE_VERSION,
    VEGA_VERSION,
)


@pytest.fixture
def simple_chart():
    df = pd.DataFrame({"x": [1, 2, 3], "y": [10, 20, 30]})
    return alt.Chart(df).mark_point().encode(x="x", y="y")


class TestExportSummary:
    def test_export_summary_format_size(self):
        summary = ExportSummary(
            format="html",
            file_size=1024,
            is_offline_safe=True,
        )
        assert summary.format_size() == "1.0 KB"

    def test_export_summary_format_size_bytes(self):
        summary = ExportSummary(
            format="html",
            file_size=500,
            is_offline_safe=True,
        )
        assert summary.format_size() == "500.0 B"

    def test_export_summary_to_dict(self):
        summary = ExportSummary(
            format="html",
            file_size=100,
            is_offline_safe=True,
            dependencies=["vega@5"],
            data_embedding="inline",
            data_embedded_count=1,
            data_url_count=0,
            theme_source="default",
            warnings=["test warning"],
        )
        d = summary.to_dict()
        assert d["format"] == "html"
        assert d["file_size"] == 100
        assert d["is_offline_safe"] is True
        assert "file_size_formatted" in d
        assert d["dependencies"] == ["vega@5"]
        assert d["warnings"] == ["test warning"]


class TestDataEmbeddingAnalysis:
    def test_analyze_data_embedding_inline(self):
        spec = {
            "data": {"values": [{"x": 1}, {"x": 2}]},
            "mark": "point",
        }
        embedding, embedded, urls = _analyze_data_embedding(spec)
        assert embedding == "inline"
        assert embedded == 1
        assert urls == 0

    def test_analyze_data_embedding_datasets(self):
        spec = {
            "datasets": {
                "data1": [{"x": 1}, {"x": 2}],
                "data2": {"values": [{"x": 3}]},
            },
            "mark": "point",
        }
        embedding, embedded, urls = _analyze_data_embedding(spec)
        assert embedding == "inline"
        assert embedded == 2
        assert urls == 0

    def test_analyze_data_embedding_url(self):
        spec = {
            "data": {"url": "https://example.com/data.csv"},
            "mark": "point",
        }
        embedding, embedded, urls = _analyze_data_embedding(spec)
        assert embedding == "url_references"
        assert embedded == 0
        assert urls == 1

    def test_analyze_data_embedding_mixed(self):
        spec = {
            "data": {"values": [{"x": 1}]},
            "layer": [
                {"data": {"url": "https://example.com/data.csv"}},
            ],
            "mark": "point",
        }
        embedding, embedded, urls = _analyze_data_embedding(spec)
        assert embedding == "mixed"
        assert embedded == 1
        assert urls == 1

    def test_analyze_data_embedding_list_data(self):
        spec = {
            "data": [{"x": 1}, {"x": 2}],
            "mark": "point",
        }
        embedding, embedded, urls = _analyze_data_embedding(spec)
        assert embedding == "inline"
        assert embedded == 1


class TestThemeAnalysis:
    def test_analyze_theme_default(self):
        spec = {
            "data": {"values": [{"x": 1}]},
            "mark": "point",
        }
        assert _analyze_theme(spec) == "default"

    def test_analyze_theme_custom(self):
        spec = {
            "data": {"values": [{"x": 1}]},
            "mark": "point",
            "config": {"background": "white"},
        }
        assert _analyze_theme(spec) == "custom"

    def test_analyze_theme_vega(self):
        spec = {
            "data": {"values": [{"x": 1}]},
            "mark": "point",
            "usermeta": {"embedOptions": {"theme": "fivethirtyeight"}},
        }
        assert _analyze_theme(spec) == "vega:fivethirtyeight"


class TestWarnings:
    def test_generate_warnings_cdn_dependencies(self):
        summary = ExportSummary(
            format="html",
            file_size=100,
            is_offline_safe=False,
            data_url_count=0,
        )
        warnings = _generate_warnings(summary, "standard", "html")
        assert len(warnings) == 1
        assert "CDN" in warnings[0]

    def test_generate_warnings_url_data(self):
        summary = ExportSummary(
            format="png",
            file_size=100,
            is_offline_safe=False,
            data_url_count=2,
        )
        warnings = _generate_warnings(summary, "standard", "png")
        assert len(warnings) == 1
        assert "2" in warnings[0]

    def test_generate_warnings_large_file(self):
        summary = ExportSummary(
            format="html",
            file_size=6 * 1024 * 1024,
            is_offline_safe=True,
            data_url_count=0,
        )
        warnings = _generate_warnings(summary, "inline", "html")
        assert len(warnings) == 1
        assert "5MB" in warnings[0] or "5MB" in warnings[0]

    def test_generate_warnings_no_warnings(self):
        summary = ExportSummary(
            format="html",
            file_size=100,
            is_offline_safe=True,
            data_url_count=0,
        )
        warnings = _generate_warnings(summary, "inline", "html")
        assert len(warnings) == 0


class TestBuildExportSummary:
    def test_build_export_summary_html_cdn(self, simple_chart):
        spec = simple_chart.to_dict()
        html_content = "<html></html>"

        summary = build_export_summary(
            spec=spec,
            format="html",
            content=html_content,
            template="standard",
            mode="vega-lite",
            vega_version=VEGA_VERSION,
            vegalite_version=VEGALITE_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
        )

        assert summary.format == "html"
        assert summary.file_size == len(html_content)
        assert summary.is_offline_safe is False
        assert len(summary.dependencies) == 3
        assert summary.data_embedding == "inline"
        assert len(summary.warnings) >= 1

    def test_build_export_summary_json(self, simple_chart):
        spec = simple_chart.to_dict()
        json_content = json.dumps(spec)

        summary = build_export_summary(
            spec=spec,
            format="json",
            content=json_content,
            template="standard",
            mode="vega-lite",
        )

        assert summary.format == "json"
        assert summary.is_offline_safe is True
        assert summary.data_embedding == "inline"
        assert len(summary.warnings) == 0

    def test_build_export_summary_png(self, simple_chart):
        spec = simple_chart.to_dict()
        png_content = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100

        summary = build_export_summary(
            spec=spec,
            format="png",
            content=png_content,
            template="standard",
            mode="vega-lite",
        )

        assert summary.format == "png"
        assert summary.file_size == len(png_content)
        assert "vl-convert" in summary.dependencies[0]


class TestGenerateContentAndSummary:
    def test_generate_content_html(self, simple_chart):
        spec = simple_chart.to_dict()

        content, summary = _generate_content_and_summary(
            spec=spec,
            format="html",
            inner_mode="vega-lite",
            vega_version=VEGA_VERSION,
            vegalite_version=VEGALITE_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            scale_factor=1,
            engine=None,
            inline=False,
        )

        assert isinstance(content, str)
        assert "<html" in content.lower() or "<!DOCTYPE" in content
        assert summary.format == "html"
        assert summary.is_offline_safe is False

    def test_generate_content_json(self, simple_chart):
        spec = simple_chart.to_dict()

        content, summary = _generate_content_and_summary(
            spec=spec,
            format="json",
            inner_mode="vega-lite",
            vega_version=VEGA_VERSION,
            vegalite_version=VEGALITE_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            scale_factor=1,
            engine=None,
            inline=False,
        )

        assert isinstance(content, str)
        parsed = json.loads(content)
        assert "mark" in parsed
        assert summary.format == "json"
        assert summary.is_offline_safe is True


class TestSpecToExportPreviewHtml:
    def test_spec_to_export_preview_html_basic(self, simple_chart):
        spec = simple_chart.to_dict()
        summary = ExportSummary(
            format="html",
            file_size=1000,
            is_offline_safe=False,
            dependencies=["vega@5", "vega-lite@5", "vega-embed@6"],
            data_embedding="inline",
            data_embedded_count=1,
            data_url_count=0,
            theme_source="default",
            warnings=["Test warning"],
        )

        html = spec_to_export_preview_html(
            spec=spec,
            summary=summary,
            mode="vega-lite",
            vega_version=VEGA_VERSION,
            vegalite_version=VEGALITE_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
        )

        assert "Altair 导出预览" in html
        assert "离线可用" in html or "需要网络连接" in html
        assert "Test warning" in html
        assert "vegaEmbed" in html

    def test_spec_to_export_preview_html_offline_safe(self, simple_chart):
        spec = simple_chart.to_dict()
        summary = ExportSummary(
            format="html",
            file_size=1000,
            is_offline_safe=True,
        )

        html = spec_to_export_preview_html(
            spec=spec,
            summary=summary,
            mode="vega-lite",
            vega_version=VEGA_VERSION,
            vegalite_version=VEGALITE_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
        )

        assert "离线可用" in html


class TestPreviewExport:
    def test_preview_export_no_browser(self, simple_chart):
        preview_path, summary = preview_export(
            chart=simple_chart,
            format="html",
            vega_version=VEGA_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
            vegalite_version=VEGALITE_VERSION,
            open_browser=False,
        )

        assert os.path.exists(preview_path)
        assert preview_path.endswith(".html")
        assert summary.format == "html"
        assert isinstance(summary, ExportSummary)

        with open(preview_path) as f:
            content = f.read()
            assert "Altair 导出预览" in content

        os.unlink(preview_path)

    def test_preview_export_json_format(self, simple_chart):
        preview_path, summary = preview_export(
            chart=simple_chart,
            format="json",
            vega_version=VEGA_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
            vegalite_version=VEGALITE_VERSION,
            open_browser=False,
        )

        assert summary.format == "json"
        assert summary.is_offline_safe is True

        os.unlink(preview_path)


class TestSaveBackwardCompatibility:
    def test_save_returns_none(self, simple_chart):
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = os.path.join(tmpdir, "chart.html")
            result = simple_chart.save(html_path)
            assert result is None
            assert os.path.exists(html_path)

    def test_save_json_format(self, simple_chart):
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, "chart.json")
            result = simple_chart.save(json_path)
            assert result is None
            assert os.path.exists(json_path)

            with open(json_path) as f:
                spec = json.load(f)
                assert "mark" in spec

    def test_save_html_content_correct(self, simple_chart):
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = os.path.join(tmpdir, "chart.html")
            simple_chart.save(html_path)

            with open(html_path) as f:
                content = f.read()
                assert "vega-embed" in content.lower()
                assert "mark" in content


class TestOfflineSafety:
    def test_html_standard_template_not_offline_safe(self, simple_chart):
        spec = simple_chart.to_dict()
        content, summary = _generate_content_and_summary(
            spec=spec,
            format="html",
            inner_mode="vega-lite",
            vega_version=VEGA_VERSION,
            vegalite_version=VEGALITE_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            scale_factor=1,
            engine=None,
            inline=False,
        )
        assert summary.is_offline_safe is False
        assert any("CDN" in w for w in summary.warnings)

    def test_json_always_offline_safe(self, simple_chart):
        spec = simple_chart.to_dict()
        content, summary = _generate_content_and_summary(
            spec=spec,
            format="json",
            inner_mode="vega-lite",
            vega_version=VEGA_VERSION,
            vegalite_version=VEGALITE_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
            embed_options=None,
            json_kwds={},
            scale_factor=1,
            engine=None,
            inline=False,
        )
        assert summary.is_offline_safe is True


class TestUrlDataWarnings:
    def test_url_data_generates_warning(self):
        spec = {
            "data": {"url": "https://example.com/data.csv"},
            "mark": "point",
        }
        content = json.dumps(spec)

        summary = build_export_summary(
            spec=spec,
            format="json",
            content=content,
        )

        assert summary.data_url_count == 1
        assert summary.is_offline_safe is False
        assert any("URL" in w for w in summary.warnings)

    def test_multiple_url_data_warning(self):
        spec = {
            "layer": [
                {"data": {"url": "https://example.com/data1.csv"}},
                {"data": {"url": "https://example.com/data2.csv"}},
            ]
        }
        content = json.dumps(spec)

        summary = build_export_summary(
            spec=spec,
            format="json",
            content=content,
        )

        assert summary.data_url_count == 2
        assert "2" in summary.warnings[0]


class TestSvgExportSummary:
    def test_build_export_summary_svg(self, simple_chart):
        spec = simple_chart.to_dict()
        svg_content = """
<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300">
  <rect width="400" height="300" fill="white"/>
</svg>
"""

        summary = build_export_summary(
            spec=spec,
            format="svg",
            content=svg_content,
            template="standard",
            mode="vega-lite",
        )

        assert summary.format == "svg"
        assert summary.file_size == len(svg_content.encode("utf-8"))
        assert "vl-convert" in summary.dependencies[0]

    def test_svg_offline_safety_with_inline_data(self, simple_chart):
        spec = simple_chart.to_dict()
        svg_content = "<svg></svg>"

        summary = build_export_summary(
            spec=spec,
            format="svg",
            content=svg_content,
        )

        assert summary.is_offline_safe is True
        assert summary.data_embedding == "inline"
        assert len(summary.warnings) == 0

    def test_svg_offline_safety_with_url_data(self):
        spec = {
            "data": {"url": "https://example.com/data.csv"},
            "mark": "point",
        }
        svg_content = "<svg></svg>"

        summary = build_export_summary(
            spec=spec,
            format="svg",
            content=svg_content,
        )

        assert summary.is_offline_safe is False
        assert summary.data_url_count == 1
        assert any("URL" in w for w in summary.warnings)

    def test_preview_export_svg_format(self, simple_chart):
        preview_path, summary = preview_export(
            chart=simple_chart,
            format="svg",
            vega_version=VEGA_VERSION,
            vegaembed_version=VEGAEMBED_VERSION,
            vegalite_version=VEGALITE_VERSION,
            open_browser=False,
        )

        assert os.path.exists(preview_path)
        assert summary.format == "svg"
        assert "vl-convert" in summary.dependencies[0]

        with open(preview_path) as f:
            content = f.read()
            assert "Altair 导出预览" in content
            assert "SVG 导出摘要" in content

        os.unlink(preview_path)
