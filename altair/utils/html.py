from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from typing import Any, Literal

import jinja2

from altair.utils._importers import import_vl_convert, vl_version_for_vl_convert

TemplateName = Literal["standard", "universal", "inline", "olli"]
RenderMode = Literal["vega", "vega-lite"]

HTML_TEMPLATE = jinja2.Template(
    """
{%- if fullhtml -%}
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
{%- endif %}
  <style>
    #{{ output_div }}.vega-embed {
      width: 100%;
      display: flex;
    }

    #{{ output_div }}.vega-embed details,
    #{{ output_div }}.vega-embed details summary {
      position: relative;
    }
  </style>
{%- if not requirejs %}
  <script type="text/javascript" src="{{ base_url }}/vega@{{ vega_version }}"></script>
  {%- if mode == 'vega-lite' %}
  <script type="text/javascript" src="{{ base_url }}/vega-lite@{{ vegalite_version }}"></script>
  {%- endif %}
  <script type="text/javascript" src="{{ base_url }}/vega-embed@{{ vegaembed_version }}"></script>
{%- endif %}
{%- if fullhtml %}
{%- if requirejs %}
<script type="text/javascript" src="https://cdnjs.cloudflare.com/ajax/libs/require.js/2.3.6/require.min.js"></script>
<script>
requirejs.config({
    "paths": {
        "vega": "{{ base_url }}/vega@{{ vega_version }}?noext",
        "vega-lib": "{{ base_url }}/vega-lib?noext",
        "vega-lite": "{{ base_url }}/vega-lite@{{ vegalite_version }}?noext",
        "vega-embed": "{{ base_url }}/vega-embed@{{ vegaembed_version }}?noext",
    }
});
</script>
{%- endif %}
</head>
<body>
{%- endif %}
  <div id="{{ output_div }}"></div>
  <script>
    {%- if requirejs and not fullhtml %}
    requirejs.config({
        "paths": {
            "vega": "{{ base_url }}/vega@{{ vega_version }}?noext",
            "vega-lib": "{{ base_url }}/vega-lib?noext",
            "vega-lite": "{{ base_url }}/vega-lite@{{ vegalite_version }}?noext",
            "vega-embed": "{{ base_url }}/vega-embed@{{ vegaembed_version }}?noext",
        }
    });
    {% endif %}
    {% if requirejs -%}
    require(['vega-embed'],
    {%- else -%}
    (
    {%- endif -%}
    function(vegaEmbed) {
      var spec = {{ spec }};
      var embedOpt = {{ embed_options }};

      function showError(el, error){
          el.innerHTML = ('<div style="color:red;">'
                          + '<p>JavaScript Error: ' + error.message + '</p>'
                          + "<p>This usually means there's a typo in your chart specification. "
                          + "See the javascript console for the full traceback.</p>"
                          + '</div>');
          throw error;
      }
      const el = document.getElementById('{{ output_div }}');
      vegaEmbed("#{{ output_div }}", spec, embedOpt)
        .catch(error => showError(el, error));
    }){% if not requirejs %}(vegaEmbed){% endif %};

  </script>
{%- if fullhtml %}
</body>
</html>
{%- endif %}
"""
)


HTML_TEMPLATE_UNIVERSAL = jinja2.Template(
    """
<style>
  #{{ output_div }}.vega-embed {
    width: 100%;
    display: flex;
  }

  #{{ output_div }}.vega-embed details,
  #{{ output_div }}.vega-embed details summary {
    position: relative;
  }
</style>
<div id="{{ output_div }}"></div>
<script type="text/javascript">
  var VEGA_DEBUG = (typeof VEGA_DEBUG == "undefined") ? {} : VEGA_DEBUG;
  (function(spec, embedOpt){
    let outputDiv = document.currentScript.previousElementSibling;
    if (outputDiv.id !== "{{ output_div }}") {
      outputDiv = document.getElementById("{{ output_div }}");
    }

    const paths = {
      "vega": "{{ base_url }}/vega@{{ vega_version }}?noext",
      "vega-lib": "{{ base_url }}/vega-lib?noext",
      "vega-lite": "{{ base_url }}/vega-lite@{{ vegalite_version }}?noext",
      "vega-embed": "{{ base_url }}/vega-embed@{{ vegaembed_version }}?noext",
    };

    function maybeLoadScript(lib, version) {
      var key = `${lib.replace("-", "")}_version`;
      return (VEGA_DEBUG[key] == version) ?
        Promise.resolve(paths[lib]) :
        new Promise(function(resolve, reject) {
          var s = document.createElement('script');
          document.getElementsByTagName("head")[0].appendChild(s);
          s.async = true;
          s.onload = () => {
            VEGA_DEBUG[key] = version;
            return resolve(paths[lib]);
          };
          s.onerror = () => reject(`Error loading script: ${paths[lib]}`);
          s.src = paths[lib];
        });
    }

    function showError(err) {
      outputDiv.innerHTML = `<div class="error" style="color:red;">${err}</div>`;
      throw err;
    }

    function displayChart(vegaEmbed) {
      vegaEmbed(outputDiv, spec, embedOpt)
        .catch(err => showError(`Javascript Error: ${err.message}<br>This usually means there's a typo in your chart specification. See the javascript console for the full traceback.`));
    }

    if(typeof define === "function" && define.amd) {
      requirejs.config({paths});
      let deps = ["vega-embed"];
      require(deps, displayChart, err => showError(`Error loading script: ${err.message}`));
    } else {
      maybeLoadScript("vega", "{{vega_version}}")
        .then(() => maybeLoadScript("vega-lite", "{{vegalite_version}}"))
        .then(() => maybeLoadScript("vega-embed", "{{vegaembed_version}}"))
        .catch(showError)
        .then(() => displayChart(vegaEmbed));
    }
  })({{ spec }}, {{ embed_options }});
</script>
"""
)


# This is like the HTML_TEMPLATE template, but includes vega javascript inline
# so that the resulting file is not dependent on external resources. This was
# ported over from altair_saver.
#
# implies requirejs=False and full_html=True
INLINE_HTML_TEMPLATE = jinja2.Template(
    """\
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    #{{ output_div }}.vega-embed {
      width: 100%;
      display: flex;
    }

    #{{ output_div }}.vega-embed details,
    #{{ output_div }}.vega-embed details summary {
      position: relative;
    }
  </style>
  <script type="text/javascript">
    // vega-embed.js bundle with Vega-Lite version v{{ vegalite_version }}
    {{ vegaembed_script }}
  </script>
</head>
<body>
<div class="vega-visualization" id="{{ output_div }}"></div>
<script type="text/javascript">
  const spec = {{ spec }};
  const embedOpt = {{ embed_options }};
  vegaEmbed('#{{ output_div }}', spec, embedOpt).catch(console.error);
</script>
</body>
</html>
"""
)


HTML_TEMPLATE_OLLI = jinja2.Template(
    """
<style>
  #{{ output_div }}.vega-embed {
    width: 100%;
    display: flex;
  }

  #{{ output_div }}.vega-embed details,
  #{{ output_div }}.vega-embed details summary {
    position: relative;
  }
</style>
<div id="{{ output_div }}"></div>
<script type="text/javascript">
  var VEGA_DEBUG = (typeof VEGA_DEBUG == "undefined") ? {} : VEGA_DEBUG;
  (function(spec, embedOpt){
    let outputDiv = document.currentScript.previousElementSibling;
    if (outputDiv.id !== "{{ output_div }}") {
      outputDiv = document.getElementById("{{ output_div }}");
    }
    const olliDiv = document.createElement("div");
    const vegaDiv = document.createElement("div");
    outputDiv.appendChild(vegaDiv);
    outputDiv.appendChild(olliDiv);
    outputDiv = vegaDiv;

    const paths = {
      "vega": "{{ base_url }}/vega@{{ vega_version }}?noext",
      "vega-lib": "{{ base_url }}/vega-lib?noext",
      "vega-lite": "{{ base_url }}/vega-lite@{{ vegalite_version }}?noext",
      "vega-embed": "{{ base_url }}/vega-embed@{{ vegaembed_version }}?noext",
      "olli": "{{ base_url }}/olli@{{ olli_version }}?noext",
      "olli-adapters": "{{ base_url }}/olli-adapters@{{ olli_adapters_version }}?noext",
    };

    function maybeLoadScript(lib, version) {
      var key = `${lib.replace("-", "")}_version`;
      return (VEGA_DEBUG[key] == version) ?
        Promise.resolve(paths[lib]) :
        new Promise(function(resolve, reject) {
          var s = document.createElement('script');
          document.getElementsByTagName("head")[0].appendChild(s);
          s.async = true;
          s.onload = () => {
            VEGA_DEBUG[key] = version;
            return resolve(paths[lib]);
          };
          s.onerror = () => reject(`Error loading script: ${paths[lib]}`);
          s.src = paths[lib];
        });
    }

    function showError(err) {
      outputDiv.innerHTML = `<div class="error" style="color:red;">${err}</div>`;
      throw err;
    }

    function displayChart(vegaEmbed, olli, olliAdapters) {
      vegaEmbed(outputDiv, spec, embedOpt)
        .catch(err => showError(`Javascript Error: ${err.message}<br>This usually means there's a typo in your chart specification. See the javascript console for the full traceback.`));
      olliAdapters.VegaLiteAdapter(spec).then(olliVisSpec => {
        const olliFunc = typeof olli === 'function' ? olli : olli.olli;
        const olliRender = olliFunc(olliVisSpec);
        olliDiv.append(olliRender);
      });
    }

    if(typeof define === "function" && define.amd) {
      requirejs.config({paths});
      let deps = ["vega-embed", "olli", "olli-adapters"];
      require(deps, displayChart, err => showError(`Error loading script: ${err.message}`));
    } else {
      maybeLoadScript("vega", "{{vega_version}}")
        .then(() => maybeLoadScript("vega-lite", "{{vegalite_version}}"))
        .then(() => maybeLoadScript("vega-embed", "{{vegaembed_version}}"))
        .then(() => maybeLoadScript("olli", "{{olli_version}}"))
        .then(() => maybeLoadScript("olli-adapters", "{{olli_adapters_version}}"))
        .catch(showError)
        .then(() => displayChart(vegaEmbed, olli, OlliAdapters));
    }
  })({{ spec }}, {{ embed_options }});
</script>
"""
)


TEMPLATES: dict[TemplateName, jinja2.Template] = {
    "standard": HTML_TEMPLATE,
    "universal": HTML_TEMPLATE_UNIVERSAL,
    "inline": INLINE_HTML_TEMPLATE,
    "olli": HTML_TEMPLATE_OLLI,
}


@dataclass
class ExportSummary:
    format: str
    file_size: int
    is_offline_safe: bool
    dependencies: list[str] = field(default_factory=list)
    data_embedding: str = "inline"
    data_embedded_count: int = 0
    data_url_count: int = 0
    theme_source: str = "default"
    warnings: list[str] = field(default_factory=list)

    def format_size(self) -> str:
        size = self.file_size
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": self.format,
            "file_size": self.file_size,
            "file_size_formatted": self.format_size(),
            "is_offline_safe": self.is_offline_safe,
            "dependencies": self.dependencies,
            "data_embedding": self.data_embedding,
            "data_embedded_count": self.data_embedded_count,
            "data_url_count": self.data_url_count,
            "theme_source": self.theme_source,
            "warnings": self.warnings,
        }


EXPORT_PREVIEW_TEMPLATE = jinja2.Template(
    """
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <title>Altair Export Preview</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      padding: 24px;
      background: #f5f7fa;
      color: #1a1a1a;
    }
    .container {
      max-width: 1000px;
      margin: 0 auto;
    }
    h1 {
      font-size: 24px;
      font-weight: 600;
      margin-bottom: 20px;
      color: #1a1a1a;
    }
    .summary-card {
      background: white;
      border-radius: 12px;
      padding: 24px;
      margin-bottom: 24px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    }
    .summary-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 20px;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border-radius: 20px;
      font-size: 14px;
      font-weight: 500;
    }
    .badge-safe { background: #e8f5e9; color: #2e7d32; }
    .badge-unsafe { background: #fff3e0; color: #e65100; }
    .badge-icon { font-size: 16px; }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 16px;
    }
    .info-box {
      background: #f8fafc;
      border-radius: 8px;
      padding: 16px;
    }
    .info-label {
      font-size: 12px;
      color: #64748b;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      margin-bottom: 6px;
    }
    .info-value {
      font-size: 16px;
      font-weight: 600;
      color: #1e293b;
    }
    .info-detail {
      font-size: 13px;
      color: #475569;
      margin-top: 4px;
    }
    .warnings-section {
      margin-top: 20px;
      padding-top: 20px;
      border-top: 1px solid #e2e8f0;
    }
    .warning-title {
      font-size: 14px;
      font-weight: 600;
      color: #92400e;
      margin-bottom: 10px;
    }
    .warning-item {
      background: #fef3c7;
      border-left: 3px solid #f59e0b;
      padding: 10px 14px;
      margin-bottom: 8px;
      border-radius: 0 6px 6px 0;
      font-size: 14px;
      color: #78350f;
    }
    .chart-preview {
      background: white;
      border-radius: 12px;
      padding: 24px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    }
    .chart-title {
      font-size: 16px;
      font-weight: 600;
      margin-bottom: 16px;
      color: #1a1a1a;
    }
    #altair-chart.vega-embed {
      width: 100%;
      display: flex;
      justify-content: center;
    }
  </style>
{%- if not requirejs %}
  <script type="text/javascript" src="{{ base_url }}/vega@{{ vega_version }}"></script>
  {%- if mode == 'vega-lite' %}
  <script type="text/javascript" src="{{ base_url }}/vega-lite@{{ vegalite_version }}"></script>
  {%- endif %}
  <script type="text/javascript" src="{{ base_url }}/vega-embed@{{ vegaembed_version }}"></script>
{%- endif %}
</head>
<body>
<div class="container">
  <h1>Altair 导出预览</h1>

  <div class="summary-card">
    <div class="summary-header">
      <div>
        <span style="font-size: 18px; font-weight: 600;">{{ summary.format.upper() }} 导出摘要</span>
      </div>
      {% if summary.is_offline_safe %}
      <span class="badge badge-safe">
        <span class="badge-icon">✓</span>
        离线可用
      </span>
      {% else %}
      <span class="badge badge-unsafe">
        <span class="badge-icon">⚠</span>
        需要网络连接
      </span>
      {% endif %}
    </div>

    <div class="grid">
      <div class="info-box">
        <div class="info-label">文件大小</div>
        <div class="info-value">{{ summary.file_size_formatted }}</div>
      </div>
      <div class="info-box">
        <div class="info-label">主题来源</div>
        <div class="info-value">{{ summary.theme_source }}</div>
      </div>
      <div class="info-box">
        <div class="info-label">数据内嵌</div>
        <div class="info-value">{{ summary.data_embedding }}</div>
        <div class="info-detail">内嵌: {{ summary.data_embedded_count }} | 引用URL: {{ summary.data_url_count }}</div>
      </div>
      <div class="info-box">
        <div class="info-label">依赖库</div>
        <div class="info-detail" style="font-weight: 600; color: #1e293b;">
          {% for dep in summary.dependencies %}
          <span style="display: inline-block; margin-right: 8px;">{{ dep }}</span>
          {% endfor %}
        </div>
      </div>
    </div>

    {% if summary.warnings %}
    <div class="warnings-section">
      <div class="warning-title">⚠ 注意事项</div>
      {% for warning in summary.warnings %}
      <div class="warning-item">{{ warning }}</div>
      {% endfor %}
    </div>
    {% endif %}
  </div>

  <div class="chart-preview">
    <div class="chart-title">图表预览</div>
    <div id="altair-chart"></div>
  </div>
</div>

<script>
  var spec = {{ spec }};
  var embedOpt = {{ embed_options }};
  vegaEmbed("#altair-chart", spec, embedOpt).catch(console.error);
</script>
</body>
</html>
"""
)


def _analyze_data_embedding(spec: dict[str, Any]) -> tuple[str, int, int]:
    """Analyze how data is embedded in the spec."""
    counts = {"embedded": 0, "url": 0}

    def is_inline_data(data: Any) -> bool:
        if isinstance(data, list):
            return True
        if isinstance(data, dict):
            return "values" in data
        return False

    def is_url_data(data: Any) -> bool:
        if isinstance(data, dict):
            return "url" in data
        return False

    def count_data(s: Any) -> None:
        if isinstance(s, dict):
            if "data" in s:
                data = s["data"]
                if is_inline_data(data):
                    counts["embedded"] += 1
                elif is_url_data(data):
                    counts["url"] += 1
            if "datasets" in s:
                datasets = s["datasets"]
                if isinstance(datasets, dict):
                    for data in datasets.values():
                        if is_inline_data(data):
                            counts["embedded"] += 1
                        elif is_url_data(data):
                            counts["url"] += 1
            for v in s.values():
                count_data(v)
        elif isinstance(s, list):
            for item in s:
                count_data(item)

    count_data(spec)

    embedded_count = counts["embedded"]
    url_count = counts["url"]

    if url_count > 0 and embedded_count > 0:
        embedding = "mixed"
    elif url_count > 0:
        embedding = "url_references"
    else:
        embedding = "inline"

    return embedding, embedded_count, url_count


def _analyze_theme(spec: dict[str, Any]) -> str:
    """Analyze the theme source from spec."""
    config = spec.get("config", {})
    usermeta = spec.get("usermeta", {})

    if usermeta and "embedOptions" in usermeta:
        theme = usermeta["embedOptions"].get("theme")
        if theme:
            return f"vega:{theme}"

    if config:
        has_custom = any(
            key in config
            for key in ["background", "title", "axis", "legend", "mark", "view"]
        )
        if has_custom:
            return "custom"

    return "default"


def _analyze_dependencies(
    template: TemplateName | jinja2.Template,
    mode: RenderMode,
    vega_version: str,
    vegalite_version: str | None,
    vegaembed_version: str,
) -> list[str]:
    """Analyze JavaScript dependencies."""
    if template == "inline":
        return ["vega (inline bundle)"]

    deps = [f"vega@{vega_version}", f"vega-embed@{vegaembed_version}"]
    if mode == "vega-lite" and vegalite_version:
        deps.append(f"vega-lite@{vegalite_version}")
    return deps


def _generate_warnings(
    summary: ExportSummary,
    template: TemplateName | jinja2.Template,
    format: str,
) -> list[str]:
    """Generate warnings based on summary."""
    warnings: list[str] = []

    if format == "html" and template != "inline" and not summary.is_offline_safe:
        warnings.append(
            "HTML 使用了外部 CDN 依赖，离线环境下图表将无法渲染。请使用 inline=True 参数将 JavaScript 内嵌。"
        )

    if summary.data_url_count > 0:
        warnings.append(
            f"检测到 {summary.data_url_count} 个外部数据 URL 引用。这些数据在离线环境下可能无法访问。"
        )

    if summary.format == "html" and summary.file_size > 5 * 1024 * 1024:
        warnings.append(
            "文件大小超过 5MB，可能导致网页加载缓慢。考虑使用数据压缩或外部数据引用。"
        )

    return warnings


def build_export_summary(
    spec: dict[str, Any],
    format: str,
    content: str | bytes,
    template: TemplateName | jinja2.Template = "standard",
    mode: RenderMode = "vega-lite",
    vega_version: str | None = None,
    vegalite_version: str | None = None,
    vegaembed_version: str | None = None,
) -> ExportSummary:
    """
    Build an export summary for a chart.

    Parameters
    ----------
    spec : dict
        The Vega-Lite spec.
    format : str
        The export format (html, png, svg, pdf, etc.).
    content : str or bytes
        The content that would be saved.
    template : TemplateName or jinja2.Template
        The template used for HTML export.
    mode : RenderMode
        The rendering mode.
    vega_version : str
        Vega version.
    vegalite_version : str
        Vega-Lite version.
    vegaembed_version : str
        Vega-Embed version.

    Returns
    -------
    ExportSummary
        A summary of the export.
    """
    file_size = len(content.encode("utf-8") if isinstance(content, str) else content)

    data_embedding, embedded_count, url_count = _analyze_data_embedding(spec)
    theme_source = _analyze_theme(spec)

    is_offline_safe = True
    if format == "html":
        is_offline_safe = template == "inline" and url_count == 0
    else:
        is_offline_safe = url_count == 0

    deps: list[str] = []
    if format == "html":
        if vega_version and vegaembed_version:
            deps = _analyze_dependencies(
                template,
                mode,
                vega_version,
                vegalite_version,
                vegaembed_version,
            )
    elif format in {"png", "svg", "pdf"}:
        deps = ["vl-convert (rendered locally)"]

    summary = ExportSummary(
        format=format,
        file_size=file_size,
        is_offline_safe=is_offline_safe,
        dependencies=deps,
        data_embedding=data_embedding,
        data_embedded_count=embedded_count,
        data_url_count=url_count,
        theme_source=theme_source,
    )

    summary.warnings = _generate_warnings(summary, template, format)

    return summary


def spec_to_export_preview_html(
    spec: dict[str, Any],
    summary: ExportSummary,
    mode: RenderMode,
    vega_version: str | None,
    vegaembed_version: str | None,
    vegalite_version: str | None = None,
    base_url: str = "https://cdn.jsdelivr.net/npm",
    embed_options: dict[str, Any] | None = None,
    json_kwds: dict[str, Any] | None = None,
) -> str:
    """
    Generate an HTML preview page with export summary.

    Parameters
    ----------
    spec : dict
        The Vega-Lite spec.
    summary : ExportSummary
        The export summary to display.
    mode : RenderMode
        The rendering mode.
    vega_version : str
        Vega version.
    vegaembed_version : str
        Vega-Embed version.
    vegalite_version : str
        Vega-Lite version.
    base_url : str
        Base URL for CDN.
    embed_options : dict
        Embed options.
    json_kwds : dict
        JSON serialization options.

    Returns
    -------
    str
        HTML string with summary and chart preview.
    """
    embed_options = embed_options or {}
    json_kwds = json_kwds or {}
    embed_options.setdefault("mode", mode)

    if vega_version is None:
        msg = "must specify vega_version"
        raise ValueError(msg)
    if vegaembed_version is None:
        msg = "must specify vegaembed_version"
        raise ValueError(msg)
    if mode == "vega-lite" and vegalite_version is None:
        msg = "must specify vega-lite version for mode='vega-lite'"
        raise ValueError(msg)

    return EXPORT_PREVIEW_TEMPLATE.render(
        spec=json.dumps(spec, **json_kwds),
        embed_options=json.dumps(embed_options),
        summary=summary,
        mode=mode,
        vega_version=vega_version,
        vegalite_version=vegalite_version,
        vegaembed_version=vegaembed_version,
        base_url=base_url,
        requirejs=False,
    )


def spec_to_html(
    spec: dict[str, Any],
    mode: RenderMode,
    vega_version: str | None,
    vegaembed_version: str | None,
    vegalite_version: str | None = None,
    base_url: str = "https://cdn.jsdelivr.net/npm",
    output_div: str = "vis",
    embed_options: dict[str, Any] | None = None,
    json_kwds: dict[str, Any] | None = None,
    fullhtml: bool = True,
    requirejs: bool = False,
    template: jinja2.Template | TemplateName = "standard",
) -> str:
    """
    Embed a Vega/Vega-Lite spec into an HTML page.

    Parameters
    ----------
    spec : dict
        a dictionary representing a vega-lite plot spec.
    mode : string {'vega' | 'vega-lite'}
        The rendering mode. This value is overridden by embed_options['mode'],
        if it is present.
    vega_version : string
        For html output, the version of vega.js to use.
    vegalite_version : string
        For html output, the version of vegalite.js to use.
    vegaembed_version : string
        For html output, the version of vegaembed.js to use.
    base_url : string (optional)
        The base url from which to load the javascript libraries.
    output_div : string (optional)
        The id of the div element where the plot will be shown.
    embed_options : dict (optional)
        Dictionary of options to pass to the vega-embed script. Default
        entry is {'mode': mode}.
    json_kwds : dict (optional)
        Dictionary of keywords to pass to json.dumps().
    fullhtml : boolean (optional)
        If True (default) then return a full html page. If False, then return
        an HTML snippet that can be embedded into an HTML page.
    requirejs : boolean (optional)
        If False (default) then load libraries from base_url using <script>
        tags. If True, then load libraries using requirejs
    template : jinja2.Template or string (optional)
        Specify the template to use (default = 'standard'). If template is a
        string, it must be one of {'universal', 'standard', 'inline'}. Otherwise, it
        can be a jinja2.Template object containing a custom template.

    Returns
    -------
    output : string
        an HTML string for rendering the chart.
    """
    embed_options = embed_options or {}
    json_kwds = json_kwds or {}

    mode = embed_options.setdefault("mode", mode)

    if mode not in {"vega", "vega-lite"}:
        msg = "mode must be either 'vega' or 'vega-lite'"
        raise ValueError(msg)

    if vega_version is None:
        msg = "must specify vega_version"
        raise ValueError(msg)

    if vegaembed_version is None:
        msg = "must specify vegaembed_version"
        raise ValueError(msg)

    if mode == "vega-lite" and vegalite_version is None:
        msg = "must specify vega-lite version for mode='vega-lite'"
        raise ValueError(msg)

    render_kwargs = {}
    if template == "inline":
        vlc = import_vl_convert()
        vl_version = vl_version_for_vl_convert()
        render_kwargs["vegaembed_script"] = vlc.javascript_bundle(vl_version=vl_version)
    elif template == "olli":
        OLLI_VERSION = "2"
        OLLI_ADAPTERS_VERSION = "2"
        render_kwargs["olli_version"] = OLLI_VERSION
        render_kwargs["olli_adapters_version"] = OLLI_ADAPTERS_VERSION

    jinja_template = TEMPLATES.get(template, template)  # type: ignore[arg-type]
    if not hasattr(jinja_template, "render"):
        msg = f"Invalid template: {jinja_template}"
        raise ValueError(msg)

    return jinja_template.render(
        spec=json.dumps(spec, **json_kwds),
        embed_options=json.dumps(embed_options),
        mode=mode,
        vega_version=vega_version,
        vegalite_version=vegalite_version,
        vegaembed_version=vegaembed_version,
        base_url=base_url,
        output_div=output_div,
        fullhtml=fullhtml,
        requirejs=requirejs,
        **render_kwargs,
    )
