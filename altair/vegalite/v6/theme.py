"""Tools for enabling and registering chart themes."""

from __future__ import annotations

import json
import warnings
import zipfile
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal, get_args
from uuid import uuid4

from altair.utils.deprecation import deprecated_static_only
from altair.utils.plugin_registry import Plugin, PluginRegistry
from altair.vegalite.v6.schema._config import ThemeConfig
from altair.vegalite.v6.schema._typing import VegaThemes

if TYPE_CHECKING:
    import sys
    from functools import partial
    from typing import TypeAlias

    if sys.version_info >= (3, 11):
        from typing import LiteralString
    else:
        from typing_extensions import LiteralString

    from altair.utils.plugin_registry import PluginEnabler


AltairThemes: TypeAlias = Literal["default", "opaque"]
VEGA_THEMES: list[LiteralString] = list(get_args(VegaThemes))

VEGA_THEMES_DATA: dict[str, Any] = {}


def _load_vega_themes() -> dict[str, Any]:
    """Load vega themes from vega-themes.json file."""
    global VEGA_THEMES_DATA
    if VEGA_THEMES_DATA:
        return VEGA_THEMES_DATA
    themes_file = Path(__file__).parent / "schema" / "vega-themes.json"
    if themes_file.exists():
        with themes_file.open() as f:
            VEGA_THEMES_DATA = json.load(f)
    return VEGA_THEMES_DATA


# HACK: See for `LiteralString` requirement in `name`
# https://github.com/vega/altair/pull/3526#discussion_r1743350127
class ThemeRegistry(PluginRegistry[Plugin[ThemeConfig], ThemeConfig]):
    def enable(
        self,
        name: LiteralString | AltairThemes | VegaThemes | None = None,
        **options: Any,
    ) -> PluginEnabler[Plugin[ThemeConfig], ThemeConfig]:
        """
        Enable a theme by name.

        This can be either called directly, or used as a context manager.

        Parameters
        ----------
        name : string (optional)
            The name of the theme to enable. If not specified, then use the
            current active name.
        **options :
            Any additional parameters will be passed to the theme as keyword
            arguments

        Returns
        -------
        PluginEnabler:
            An object that allows enable() to be used as a context manager

        Notes
        -----
        Default `vega` themes can be previewed at https://vega.github.io/vega-themes/
        """
        return super().enable(name, **options)

    def get(self) -> partial[ThemeConfig] | Plugin[ThemeConfig] | None:
        """Return the currently active theme."""
        return super().get()

    def names(self) -> list[str]:
        """Return the names of the registered and entry points themes."""
        return super().names()

    @deprecated_static_only(
        "Deprecated since `altair=5.5.0`. Use @altair.theme.register instead.",
        category=None,
    )
    def register(
        self, name: str, value: Plugin[ThemeConfig] | None
    ) -> Plugin[ThemeConfig] | None:
        return super().register(name, value)


class VegaTheme:
    """Implementation of a builtin vega theme.

    The theme configuration is loaded from vega-themes.json and embedded directly
    into the chart specification, ensuring the theme works correctly in offline
    scenarios (e.g., exported HTML files).
    """

    def __init__(self, theme: str) -> None:
        self.theme = theme

    def __call__(self) -> ThemeConfig:
        themes_data = _load_vega_themes()
        theme_config = themes_data.get(self.theme, {})
        result: ThemeConfig = {}
        if theme_config:
            for key, value in theme_config.items():
                result[key] = value
        else:
            result["usermeta"] = {"embedOptions": {"theme": self.theme}}
        if "view" not in result.get("config", {}):
            result.setdefault("config", {})["view"] = {
                "continuousWidth": 300,
                "continuousHeight": 300,
            }
        return result

    def __repr__(self) -> str:
        return f"VegaTheme({self.theme!r})"


# The entry point group that can be used by other packages to declare other
# themes that will be auto-detected. Explicit registration is also
# allowed by the PluginRegistry API.
ENTRY_POINT_GROUP: Final = "altair.vegalite.v6.theme"

# NOTE: `themes` def has an entry point group
themes = ThemeRegistry(entry_point_group=ENTRY_POINT_GROUP)

themes.register(
    "default",
    lambda: {"config": {"view": {"continuousWidth": 300, "continuousHeight": 300}}},
)
themes.register(
    "opaque",
    lambda: {
        "config": {
            "background": "white",
            "view": {"continuousWidth": 300, "continuousHeight": 300},
        }
    },
)
themes.register("none", ThemeConfig)

for theme in VEGA_THEMES:
    themes.register(theme, VegaTheme(theme))

themes.enable("default")


THEME_PACKAGE_VERSION: Final = "1.1"
THEME_BUNDLE_JS_FILENAME: Final = "vega-bundle.min.js"


def _get_vega_bundle() -> str | None:
    """
    Get the combined Vega, Vega-Lite, and Vega-Embed JavaScript bundle
    from vl-convert-python.

    Returns None if vl-convert is not available.
    """
    try:
        from altair.utils._importers import import_vl_convert, vl_version_for_vl_convert

        vlc = import_vl_convert()
        vl_version = vl_version_for_vl_convert()
        return vlc.javascript_bundle(vl_version=vl_version)
    except (ImportError, RuntimeError):
        return None


def _collect_data_resources(
    spec: dict[str, Any],
    base_dir: Path | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """
    Collect data resources from spec URLs.

    Returns:
        (modified_spec, resources)
    Where resources is a list of dicts with keys:
        - 'url': original URL/path
        - 'type': 'local' | 'remote' | 'inline'
        - 'local_path': relative path in package (e.g., 'data/abc123.csv')
        - 'content': bytes content (for local files that were read)
        - 'status': 'packed' | 'skipped_remote' | 'error'
        - 'error': error message if any
    """
    resources: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _process(obj: Any) -> Any:
        if isinstance(obj, dict):
            result = dict(obj)
            if "url" in result and isinstance(result["url"], str) and "values" not in result:
                url = result["url"]
                if url not in seen:
                    seen.add(url)
                    resource = _classify_and_resolve_url(url, base_dir)
                    resources.append(resource)
                    if resource["local_path"] is not None:
                        result["url"] = resource["local_path"]
            for key, val in result.items():
                result[key] = _process(val)
            return result
        elif isinstance(obj, list):
            return [_process(item) for item in obj]
        else:
            return obj

    modified_spec = _process(spec)  # type: ignore[assignment]
    return modified_spec, resources


def _classify_and_resolve_url(
    url: str,
    base_dir: Path | None,
) -> dict[str, Any]:
    """
    Classify a URL and attempt to resolve local file content.
    Returns a resource dict.
    """
    resource: dict[str, Any] = {
        "url": url,
        "type": None,
        "local_path": None,
        "content": None,
        "status": None,
        "error": None,
    }

    if url.startswith("data:"):
        resource["type"] = "inline"
        resource["status"] = "inline"
        return resource

    if url.startswith(("http://", "https://")):
        resource["type"] = "remote"
        resource["status"] = "skipped_remote"
        resource["error"] = (
            f"Remote URL not automatically downloaded: {url}. "
            "Offline viewing may fail. Use local data files for fully offline packages."
        )
        resource["local_path"] = url
        return resource

    url_path = Path(url)
    url_str_no_query = url.split("?")[0]
    ext = url_str_no_query.split(".")[-1].lower()
    if ext not in {"csv", "json", "tsv", "topojson"}:
        ext = "json"

    local_path = f"data/{uuid4().hex}.{ext}"
    resource["local_path"] = local_path
    resource["type"] = "local"

    candidate_paths = []
    if url_path.is_absolute():
        candidate_paths.append(url_path)
    else:
        if base_dir is not None:
            candidate_paths.append(base_dir / url_path)
        candidate_paths.append(Path.cwd() / url_path)

    content: bytes | None = None
    last_error: str | None = None

    for candidate in candidate_paths:
        if candidate.exists():
            try:
                content = candidate.read_bytes()
                resource["content"] = content
                resource["status"] = "packed"
                return resource
            except Exception as e:
                last_error = f"Failed to read {candidate}: {e}"
                continue

    resource["status"] = "error"
    resource["error"] = (
        last_error
        or f"Local file not found: {url} (tried: {[str(p) for p in candidate_paths]})"
    )
    return resource


def export_theme_package(
    output_path: str | Path,
    chart: Any | None = None,
    spec: dict[str, Any] | None = None,
    theme_name: str | None = None,
    theme_config: ThemeConfig | None = None,
    bundle_js: bool = True,
    base_dir: str | Path | None = None,
    warn_on_remote: bool = True,
    error_on_missing_local: bool = False,
) -> Path:
    """
    Export the current theme configuration, chart spec, and all dependencies
    as a fully self-contained offline package.

    The package requires NO external network connection to view.
    JavaScript dependencies are bundled from vl-convert-python.

    Package structure::

        my_theme.zip/
        ├── index.html            # Standalone offline viewer (uses relative paths)
        ├── manifest.json         # Package metadata
        ├── theme.json            # Theme configuration
        ├── spec.json             # Chart Vega-Lite spec (if chart provided)
        ├── assets/
        │   └── vega-bundle.min.js # Bundled Vega + Vega-Lite + Vega-Embed
        └── data/                 # External data files (if spec contains URLs)

    Parameters
    ----------
    output_path : str | Path
        Path where the zip file will be saved. Should end with .zip
    chart : Any, optional
        An Altair Chart object. If provided, its spec will be included.
    spec : dict[str, Any], optional
        A Vega-Lite spec dictionary. Alternative to chart.
    theme_name : str, optional
        Name of the theme to export. If not provided, uses the currently
        active theme.
    theme_config : ThemeConfig, optional
        Explicit theme configuration to export. Takes precedence over
        theme_name.
    bundle_js : bool, default True
        Whether to bundle Vega JavaScript dependencies into the package.
        If False, index.html will expect the JS file at
        ./assets/vega-bundle.min.js. Requires vl-convert-python.
    base_dir : str | Path, optional
        Base directory for resolving relative data file paths in the spec.
        If not provided, uses current working directory.
    warn_on_remote : bool, default True
        Whether to emit a warning when the spec contains remote URLs
        (http/https). Remote data will NOT be downloaded; offline viewing
        may fail.
    error_on_missing_local : bool, default True
        If True, raise ValueError when a local data file is not found.
        If False, emit a warning and continue (spec will still reference
        the path, but file won't be in package).

    Returns
    -------
    Path
        Path to the created zip file.

    Raises
    ------
    ValueError
        If bundle_js=True but vl-convert-python is not installed,
        or if error_on_missing_local=True and a local data file is not found.

    Examples
    --------
    Export chart with full offline bundle::

        import altair as alt
        chart = alt.Chart(data).mark_bar().encode(...)
        alt.theme.export_theme_package("chart_offline.zip", chart=chart)

    Export only the theme (no chart)::

        alt.theme.export_theme_package("just_theme.zip")
    """
    output_path = Path(output_path)
    if output_path.suffix.lower() != ".zip":
        output_path = output_path.with_suffix(".zip")

    if theme_config is None:
        if theme_name is not None:
            theme_plugin = themes._plugins.get(theme_name)
            if theme_plugin is None:
                msg = f"Theme '{theme_name}' not found in registry"
                raise ValueError(msg)
            theme_config = theme_plugin()
        else:
            active_theme = themes.get()
            if active_theme is None:
                msg = "No active theme found"
                raise ValueError(msg)
            theme_config = active_theme()

    chart_spec: dict[str, Any] | None = None
    data_resources: list[dict[str, Any]] = []
    base_dir_path = Path(base_dir) if base_dir is not None else None

    if chart is not None:
        chart_spec = chart.to_dict()
    elif spec is not None:
        chart_spec = spec.copy()

    if chart_spec is not None:
        chart_spec, data_resources = _collect_data_resources(chart_spec, base_dir_path)

    remote_urls = [r["url"] for r in data_resources if r["status"] == "skipped_remote"]
    missing_local = [r for r in data_resources if r["status"] == "error"]

    if warn_on_remote and remote_urls:
        warnings.warn(
            "Chart spec contains remote URLs that will NOT be downloaded. "
            f"Offline viewing may fail. Remote URLs: {remote_urls}",
            stacklevel=2,
        )

    if missing_local:
        errors = "\n  - ".join(r["error"] for r in missing_local)
        if error_on_missing_local:
            msg = (
                "Local data files not found. Use error_on_missing_local=False "
                f"to continue anyway. Errors:\n  - {errors}"
            )
            raise ValueError(msg)
        else:
            warnings.warn(
                "Local data files not found but continuing (error_on_missing_local=False). "
                f"Errors:\n  - {errors}",
                stacklevel=2,
            )

    js_bundle: str | None = None
    if bundle_js:
        js_bundle = _get_vega_bundle()
        if js_bundle is None:
            msg = (
                "bundle_js=True requires the vl-convert-python package. "
                "Install it with: pip install vl-convert-python"
            )
            raise ValueError(msg)

    from .display import VEGA_VERSION, VEGAEMBED_VERSION, VEGALITE_VERSION

    packed_resources = [
        {
            "original_url": r["url"],
            "packed_path": r["local_path"],
            "type": r["type"],
            "status": r["status"],
        }
        for r in data_resources
    ]

    has_packed_data = any(r["status"] == "packed" for r in data_resources)

    manifest: dict[str, Any] = {
        "version": THEME_PACKAGE_VERSION,
        "created_at": datetime.now().isoformat(),
        "theme_name": theme_name or themes.active,
        "has_chart": chart_spec is not None,
        "bundle_js": bundle_js,
        "structure": {
            "index_html": "index.html",
            "manifest": "manifest.json",
            "theme_config": "theme.json",
            "chart_spec": "spec.json" if chart_spec else None,
            "js_bundle": f"assets/{THEME_BUNDLE_JS_FILENAME}" if bundle_js else None,
            "data_dir": "data/" if has_packed_data else None,
        },
        "dependencies": {
            "vega": VEGA_VERSION,
            "vega-lite": VEGALITE_VERSION,
            "vega-embed": VEGAEMBED_VERSION,
            "source": "vl-convert-python bundle" if bundle_js else "external",
        },
        "data_resources": packed_resources,
        "remote_urls_skipped": remote_urls,
        "local_files_missing": [r["url"] for r in missing_local],
    }

    html_content = _build_offline_html(
        chart_spec=chart_spec,
        theme_config=theme_config,
        bundle_js=bundle_js,
    )

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("theme.json", json.dumps(theme_config, indent=2, ensure_ascii=False))

        if chart_spec is not None:
            zf.writestr("spec.json", json.dumps(chart_spec, indent=2, ensure_ascii=False))

        zf.writestr("index.html", html_content)
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))

        if js_bundle is not None:
            zf.writestr(f"assets/{THEME_BUNDLE_JS_FILENAME}", js_bundle)

        for resource in data_resources:
            if resource["status"] == "packed" and resource["content"] is not None:
                zf.writestr(resource["local_path"], resource["content"])

    return output_path


def _build_offline_html(
    chart_spec: dict[str, Any] | None,
    theme_config: ThemeConfig,
    bundle_js: bool,
) -> str:
    """Build the offline HTML viewer using ONLY local relative paths. No CDN references."""
    spec_json = json.dumps(chart_spec or {}, indent=2) if chart_spec else "null"
    theme_json = json.dumps(theme_config, indent=2)

    script_tag = (
        f'    <script src="./assets/{THEME_BUNDLE_JS_FILENAME}"></script>'
        if bundle_js
        else (
            "    <!-- JS bundle expected at ./assets/vega-bundle.min.js -->"
        )
    )

    if not bundle_js:
        fallback_error = (
            "<div id='js-error' style='color: red; padding: 20px; display: none;'>"
            "<strong>Error:</strong> JavaScript bundle not found. "
            "Ensure <code>assets/vega-bundle.min.js</code> exists, "
            "or re-export with <code>bundle_js=True</code>.</div>"
        )
    else:
        fallback_error = ""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Altair Theme Package</title>
    <style>
        html, body {{
            margin: 0;
            padding: 0;
            min-height: 100vh;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto,
                         'Helvetica Neue', Arial, sans-serif;
            background-color: #f5f5f5;
        }}
        .package-container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }}
        .package-header {{
            margin-bottom: 20px;
            padding: 16px 20px;
            background: #ffffff;
            border-radius: 8px;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
        }}
        .package-header h1 {{
            margin: 0 0 8px 0;
            font-size: 18px;
            font-weight: 600;
            color: #1a1a1a;
        }}
        .package-header .meta {{
            margin: 4px 0;
            font-size: 13px;
            color: #666;
        }}
        .package-header .badge {{
            display: inline-block;
            padding: 2px 8px;
            margin-right: 8px;
            background: #e8f4fd;
            color: #1976d2;
            border-radius: 4px;
            font-size: 12px;
            font-weight: 500;
        }}
        .vis-wrapper {{
            background: #ffffff;
            border-radius: 8px;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
            padding: 24px;
        }}
        #vis {{
            width: 100%;
            min-height: 300px;
        }}
        #vis.vega-embed {{
            display: flex;
            justify-content: center;
        }}
        #vis.vega-embed details {{
            position: relative;
        }}
        .placeholder {{
            text-align: center;
            padding: 60px 20px;
            color: #999;
            line-height: 1.6;
        }}
        .placeholder strong {{
            color: #666;
            display: block;
            margin-bottom: 4px;
        }}
    </style>
</head>
<body>
    <div class="package-container">
        <div class="package-header">
            <h1>Altair Theme Package</h1>
            <p class="meta">
                <span class="badge">Offline</span>
                Self-contained visualization with embedded theme.
                No network connection required.
            </p>
            <p class="meta">
                Bundle: {"Included" if bundle_js else "External"}
            </p>
        </div>
        {fallback_error}
        <div class="vis-wrapper">
            <div id="vis"></div>
        </div>
    </div>

{script_tag}
    <script>
        (function() {{
            const themeConfig = {theme_json};
            const chartSpec = {spec_json};
            const jsError = document.getElementById('js-error');

            function applyThemeToSpec(spec, theme) {{
                if (!theme || typeof theme !== 'object') return spec;
                const result = JSON.parse(JSON.stringify(spec));
                for (const [key, value] of Object.entries(theme)) {{
                    if (key === 'config') {{
                        result.config = {{ ...(theme.config || {{}}), ...(spec.config || {{}}) }};
                    }} else if (!(key in result) && key !== 'usermeta') {{
                        result[key] = value;
                    }}
                }}
                return result;
            }}

            function showPlaceholder(el, title, subtitle) {{
                el.innerHTML = '<div class="placeholder">' +
                    '<strong>' + title + '</strong>' +
                    '<span>' + subtitle + '</span>' +
                    '</div>';
            }}

            const visEl = document.getElementById('vis');

            if (typeof vegaEmbed === 'undefined') {{
                if (jsError) jsError.style.display = 'block';
                showPlaceholder(visEl,
                    'JavaScript bundle not available',
                    'This package was exported without bundled dependencies.');
                return;
            }}

            if (!chartSpec || Object.keys(chartSpec).length === 0) {{
                showPlaceholder(visEl,
                    'No chart included',
                    'This theme package contains only theme configuration.');
                return;
            }}

            try {{
                const finalSpec = applyThemeToSpec(chartSpec, themeConfig);
                vegaEmbed('#vis', finalSpec, {{
                    renderer: 'canvas',
                    actions: {{ export: true, source: true, compiled: true, editor: false }},
                    i18n: {{
                        COMPILED_ACTION: 'View Compiled Vega',
                        EDITOR_ACTION: 'Open in Vega Editor',
                        PNG_ACTION: 'Save as PNG',
                        SOURCE_ACTION: 'View Source',
                        SVG_ACTION: 'Save as SVG'
                    }}
                }}).catch(function(error) {{
                    console.error('Chart render error:', error);
                    visEl.innerHTML = '<p style="color: #d32f2f; padding: 20px;">' +
                        '<strong>Render error:</strong> ' + error.message + '</p>';
                }});
            }} catch (error) {{
                console.error('Init error:', error);
                visEl.innerHTML = '<p style="color: #d32f2f; padding: 20px;">' +
                    '<strong>Initialization error:</strong> ' + error.message + '</p>';
            }}
        }})();
    </script>
</body>
</html>
"""
    return html


def import_theme_package(
    package_path: str | Path,
    register_name: str | None = None,
    enable: bool = True,
    extract_to: str | Path | None = None,
) -> dict[str, Any]:
    """
    Import a theme package previously exported with export_theme_package.

    Parameters
    ----------
    package_path : str | Path
        Path to the zip file containing the theme package.
    register_name : str, optional
        Name under which to register the theme. If not provided, uses
        the name from the package manifest.
    enable : bool, default True
        Whether to enable the imported theme immediately.
    extract_to : str | Path, optional
        If provided, extracts the entire package contents to this directory
        in addition to registering the theme. Useful for manual inspection
        or hosting the offline HTML.

    Returns
    -------
    dict[str, Any]
        Dictionary containing:
        - 'theme_config': The loaded ThemeConfig
        - 'theme_name': The registered theme name
        - 'spec': The chart spec, if included in the package
        - 'manifest': The package manifest
        - 'js_bundle': The bundled JavaScript, if present
        - 'extracted_to': Path where package was extracted (if extract_to provided)

    Examples
    --------
    Import and register a theme package::

        import altair as alt
        result = alt.theme.import_theme_package("my_theme_package.zip")
        print(f"Theme registered as: {{result['theme_name']}}")

    Import and extract to a directory::

        result = alt.theme.import_theme_package(
            "chart.zip",
            register_name="my_theme",
            extract_to="./offline_chart"
        )
        # Now you can open ./offline_chart/index.html directly in a browser
    """
    package_path = Path(package_path)
    if not package_path.exists():
        msg = f"Theme package not found: {package_path}"
        raise FileNotFoundError(msg)

    extracted_path: Path | None = None
    if extract_to is not None:
        extracted_path = Path(extract_to)
        extracted_path.mkdir(parents=True, exist_ok=True)

    js_bundle: str | None = None

    with zipfile.ZipFile(package_path, "r") as zf:
        if "manifest.json" not in zf.namelist():
            msg = "Invalid theme package: manifest.json not found"
            raise ValueError(msg)
        if "theme.json" not in zf.namelist():
            msg = "Invalid theme package: theme.json not found"
            raise ValueError(msg)

        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        theme_config = json.loads(zf.read("theme.json").decode("utf-8"))

        chart_spec: dict[str, Any] | None = None
        if "spec.json" in zf.namelist():
            chart_spec = json.loads(zf.read("spec.json").decode("utf-8"))

        bundle_path = f"assets/{THEME_BUNDLE_JS_FILENAME}"
        if bundle_path in zf.namelist():
            js_bundle = zf.read(bundle_path).decode("utf-8")

        if extracted_path is not None:
            zf.extractall(extracted_path)

    theme_name = register_name or manifest.get("theme_name", "imported_theme")

    def _imported_theme() -> ThemeConfig:
        return theme_config  # type: ignore[return-value]

    _imported_theme.__doc__ = f"Imported theme from {package_path.name}"

    themes.register(theme_name, _imported_theme)

    if enable:
        themes.enable(theme_name)

    result: dict[str, Any] = {
        "theme_config": theme_config,
        "theme_name": theme_name,
        "spec": chart_spec,
        "manifest": manifest,
        "js_bundle": js_bundle,
    }
    if extracted_path is not None:
        result["extracted_to"] = extracted_path

    return result
