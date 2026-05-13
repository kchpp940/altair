from unittest import mock

import pytest

from altair.utils._importers import DEPENDENCY_REGISTRY
from altair.utils.html import spec_to_html


@pytest.fixture
def spec():
    return {
        "data": {"url": "data.json"},
        "mark": {"type": "point"},
        "encoding": {
            "x": {"field": "x", "type": "quantitative"},
            "y": {"field": "y", "type": "quantitative"},
        },
    }


@pytest.fixture
def spec_with_inline_data():
    return {
        "datasets": {
            "data-abc123": [
                {"x": 1, "y": 4},
                {"x": 2, "y": 5},
                {"x": 3, "y": 6},
            ]
        },
        "data": {"name": "data-abc123"},
        "mark": {"type": "point"},
        "encoding": {
            "x": {"field": "x", "type": "quantitative"},
            "y": {"field": "y", "type": "quantitative"},
        },
    }


@pytest.fixture
def spec_with_dark_theme():
    return {
        "config": {
            "background": "#333",
            "axis": {
                "domainColor": "#fff",
                "gridColor": "#888",
                "tickColor": "#fff",
            },
            "style": {
                "guide-label": {"fill": "#fff"},
                "guide-title": {"fill": "#fff"},
            },
            "view": {"continuousWidth": 300, "continuousHeight": 300},
        },
        "data": {"url": "data.json"},
        "mark": {"type": "point"},
        "encoding": {
            "x": {"field": "x", "type": "quantitative"},
            "y": {"field": "y", "type": "quantitative"},
        },
    }


@pytest.mark.parametrize("requirejs", [True, False])
@pytest.mark.parametrize("fullhtml", [True, False])
def test_spec_to_html(requirejs, fullhtml, spec):
    # We can't test that the html actually renders, but we'll test aspects of
    # it to make certain that the keywords are respected.
    vegaembed_version = "3.12"
    vegalite_version = "3.0"
    vega_version = "4.0"

    html = spec_to_html(
        spec,
        mode="vega-lite",
        requirejs=requirejs,
        fullhtml=fullhtml,
        vegalite_version=vegalite_version,
        vegaembed_version=vegaembed_version,
        vega_version=vega_version,
    )
    html = html.strip()

    if fullhtml:
        assert html.startswith("<!DOCTYPE html>")
        assert html.endswith("</html>")
    else:
        assert html.startswith("<style>")
        assert html.endswith("</script>")

    if requirejs:
        assert "require(" in html
    else:
        assert "require(" not in html

    assert f"vega-lite@{vegalite_version}" in html
    assert f"vega@{vega_version}" in html
    assert f"vega-embed@{vegaembed_version}" in html


def test_spec_to_html_contains_inline_data(spec_with_inline_data):
    """Test that inline datasets are included in the HTML output."""
    html = spec_to_html(
        spec_with_inline_data,
        mode="vega-lite",
        vega_version="6",
        vegaembed_version="7",
        vegalite_version="6",
        fullhtml=True,
    )
    assert "datasets" in html
    assert "data-abc123" in html
    assert '"x": 1' in html
    assert '"y": 4' in html


def test_spec_to_html_contains_theme_config(spec_with_dark_theme):
    """Test that theme configuration is embedded in the HTML output.

    This verifies that theme config (e.g., from Vega themes like 'dark') is
    directly embedded in the spec rather than referenced via embedOptions.theme,
    ensuring the theme works in offline scenarios.
    """
    html = spec_to_html(
        spec_with_dark_theme,
        mode="vega-lite",
        vega_version="6",
        vegaembed_version="7",
        vegalite_version="6",
        fullhtml=True,
    )
    assert '"#333"' in html
    assert '"#fff"' in html
    assert '"#888"' in html
    assert '"background"' in html
    assert '"axis"' in html


def test_inline_html_template_offline_compatibility(spec_with_inline_data, spec_with_dark_theme):
    """Test that INLINE_HTML_TEMPLATE produces offline-compatible HTML.

    This test directly uses the INLINE_HTML_TEMPLATE with a mock vegaembed_script
    to verify that:
    1. No CDN references are present in the output
    2. The JavaScript bundle is embedded inline
    3. Inline datasets are included in the spec
    4. Theme configuration is embedded in the spec

    This test does not require vl-convert-python because it directly tests the
    template rendering logic.
    """
    import json
    from altair.utils.html import INLINE_HTML_TEMPLATE

    mock_vegaembed_script = "// Mock vega-embed bundle with vega, vega-lite, vega-embed"
    
    spec = {
        "config": spec_with_dark_theme["config"],
        "datasets": spec_with_inline_data["datasets"],
        "data": spec_with_inline_data["data"],
        "mark": spec_with_inline_data["mark"],
        "encoding": spec_with_inline_data["encoding"],
    }

    html = INLINE_HTML_TEMPLATE.render(
        output_div="vis",
        vegaembed_script=mock_vegaembed_script,
        vegalite_version="6.4.1",
        spec=json.dumps(spec),
        embed_options=json.dumps({"mode": "vega-lite"}),
    )

    assert html.startswith("<!DOCTYPE html>")
    assert html.endswith("</html>")

    assert 'src="https://cdn.jsdelivr.net' not in html
    assert "cdn.jsdelivr.net" not in html

    assert mock_vegaembed_script in html
    assert '<script type="text/javascript">' in html

    assert "datasets" in html
    assert "data-abc123" in html
    assert '"x": 1' in html
    assert '"y": 4' in html

    assert '"#333"' in html
    assert '"#fff"' in html
    assert '"#888"' in html
    assert '"background"' in html
    assert '"axis"' in html

    assert '"theme"' not in html
    assert "embedOptions" not in html or '"theme"' not in html


def test_spec_to_html_template_inline_requires_vl_convert(spec):
    """Test that spec_to_html with template='inline' raises ImportError without vl-convert.

    This verifies that the proper error is raised when trying to use the inline
    template without the required vl-convert-python package.
    """
    from importlib.util import find_spec

    if find_spec("vl_convert") is not None:
        pytest.skip("vl_convert is installed, skipping this test")

    with pytest.raises(ImportError) as err:
        spec_to_html(
            spec,
            mode="vega-lite",
            vega_version="6",
            vegaembed_version="7",
            vegalite_version="6",
            template="inline",
        )
    assert "vl-convert-python" in str(err.value)


class TestUnifiedDependencyIntegration:
    def test_vl_convert_in_registry(self):
        assert "vl-convert" in DEPENDENCY_REGISTRY
        config = DEPENDENCY_REGISTRY["vl-convert"]
        assert config["import_name"] == "vl_convert"
        assert config["install_name"] == "vl-convert-python"

    def test_html_inline_vl_convert_missing_error_format(self, spec):
        """Test that the error message follows the unified format from DEPENDENCY_REGISTRY."""
        expected_error = ImportError(
            "The vl-convert Vega-Lite compiler and file export feature"
        )

        with mock.patch(
            "altair.utils.html.import_vl_convert",
            side_effect=expected_error,
        ):
            with pytest.raises(ImportError) as exc_info:
                spec_to_html(
                    spec=spec,
                    mode="vega-lite",
                    template="inline",
                    vega_version="6",
                    vegalite_version="6",
                    vegaembed_version="7",
                )

            err_msg = str(exc_info.value)
            assert "vl-convert" in err_msg
            assert "Vega-Lite" in err_msg or "pip install" in err_msg

    def test_html_inline_vl_convert_old_version(self, spec):
        """Test that old version error propagates correctly."""
        old_error = RuntimeError(
            "The vl-convert-python package must be version 1.6.0 or greater. Found version 0.0.1"
        )

        with mock.patch(
            "altair.utils.html.import_vl_convert",
            side_effect=old_error,
        ):
            with pytest.raises(RuntimeError) as exc_info:
                spec_to_html(
                    spec=spec,
                    mode="vega-lite",
                    template="inline",
                    vega_version="6",
                    vegalite_version="6",
                    vegaembed_version="7",
                )

            assert "version" in str(exc_info.value).lower()
            assert "0.0.1" in str(exc_info.value)
