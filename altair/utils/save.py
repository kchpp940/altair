from __future__ import annotations

import json
import pathlib
import tempfile
import warnings
import webbrowser
from typing import IO, TYPE_CHECKING, Any, Literal

from altair.utils._vegafusion_data import using_vegafusion
from altair.utils.deprecation import deprecated_warn
from altair.utils.html import (
    ExportSummary,
    build_export_summary,
    spec_to_export_preview_html,
)
from altair.vegalite.v6.data import data_transformers

from .mimebundle import spec_to_mimebundle

if TYPE_CHECKING:
    from pathlib import Path


def write_file_or_filename(
    fp: str | Path | IO[Any],
    content: str | bytes,
    mode: str = "w",
    encoding: str | None = None,
) -> None:
    """Write content to fp, whether fp is a string, a pathlib Path or a file-like object."""
    if isinstance(fp, (str, pathlib.Path)):
        with pathlib.Path(fp).open(mode=mode, encoding=encoding) as f:
            f.write(content)
    else:
        fp.write(content)


def set_inspect_format_argument(
    format: str | None, fp: str | Path | IO[Any], inline: bool
) -> str:
    """Inspect the format argument in the save function."""
    if format is None:
        if isinstance(fp, (str, pathlib.Path)):
            format = pathlib.Path(fp).suffix.lstrip(".")
        else:
            msg = (
                "must specify file format: "
                "['png', 'svg', 'pdf', 'html', 'json', 'vega']"
            )
            raise ValueError(msg)

    if format != "html" and inline:
        warnings.warn("inline argument ignored for non HTML formats.", stacklevel=1)

    return format


def set_inspect_mode_argument(
    mode: Literal["vega-lite"] | None,
    embed_options: dict[str, Any],
    spec: dict[str, Any],
    vegalite_version: str | None,
) -> Literal["vega-lite"]:
    """Inspect the mode argument in the save function."""
    if mode is None:
        if "mode" in embed_options:
            mode = embed_options["mode"]
        elif "$schema" in spec:
            mode = spec["$schema"].split("/")[-2]
        else:
            mode = "vega-lite"

    if mode != "vega-lite":
        msg = f"mode must be 'vega-lite', not '{mode}'"
        raise ValueError(msg)

    if mode == "vega-lite" and vegalite_version is None:
        msg = "must specify vega-lite version"
        raise ValueError(msg)

    return mode


def _generate_content_and_summary(
    spec: dict[str, Any],
    format: Literal["html", "png", "svg", "pdf", "vega", "json"],
    inner_mode: Literal["vega-lite"],
    vega_version: str | None,
    vegalite_version: str | None,
    vegaembed_version: str | None,
    embed_options: dict[str, Any] | None,
    json_kwds: dict[str, Any],
    scale_factor: float,
    engine: Literal["vl-convert"] | None,
    inline: bool,
    **kwargs: Any,
) -> tuple[str | bytes, ExportSummary]:
    """Generate content and export summary without writing to file."""
    template = kwargs.get("template", "inline" if inline else "standard")

    if format == "html":
        if inline:
            kwargs["template"] = "inline"
        mb_result: dict[str, str] = spec_to_mimebundle(
            spec=spec,
            format=format,
            mode=inner_mode,
            vega_version=vega_version,
            vegalite_version=vegalite_version,
            vegaembed_version=vegaembed_version,
            embed_options=embed_options,
            json_kwds=json_kwds,
            **kwargs,
        )
        content = mb_result["text/html"]
    elif format == "png":
        mb_result_png: tuple[dict[str, Any], dict[str, Any]] = spec_to_mimebundle(
            spec=spec,
            format=format,
            mode=inner_mode,
            vega_version=vega_version,
            vegalite_version=vegalite_version,
            vegaembed_version=vegaembed_version,
            embed_options=embed_options,
            scale_factor=scale_factor,
            engine=engine,
            **kwargs,
        )
        content = mb_result_png[0]["image/png"]
    elif format == "svg":
        mb_result = spec_to_mimebundle(
            spec=spec,
            format=format,
            mode=inner_mode,
            vega_version=vega_version,
            vegalite_version=vegalite_version,
            vegaembed_version=vegaembed_version,
            embed_options=embed_options,
            scale_factor=scale_factor,
            engine=engine,
            **kwargs,
        )
        content = mb_result["image/svg+xml"]
    elif format == "pdf":
        mb_result = spec_to_mimebundle(
            spec=spec,
            format=format,
            mode=inner_mode,
            vega_version=vega_version,
            vegalite_version=vegalite_version,
            vegaembed_version=vegaembed_version,
            embed_options=embed_options,
            scale_factor=scale_factor,
            engine=engine,
            **kwargs,
        )
        content = mb_result["application/pdf"]
    elif format == "vega":
        mb_result = spec_to_mimebundle(
            spec=spec,
            format=format,
            mode=inner_mode,
            vega_version=vega_version,
            vegalite_version=vegalite_version,
            vegaembed_version=vegaembed_version,
            embed_options=embed_options,
            scale_factor=scale_factor,
            engine=engine,
            **kwargs,
        )
        content = json.dumps(mb_result["application/vnd.vega.v6+json"], **json_kwds)
    elif format == "json":
        content = json.dumps(spec, **json_kwds)
    else:
        msg = f"Unsupported format: '{format}'"
        raise ValueError(msg)

    summary = build_export_summary(
        spec=spec,
        format=format,
        content=content,
        template=template,
        mode=inner_mode,
        vega_version=vega_version,
        vegalite_version=vegalite_version,
        vegaembed_version=vegaembed_version,
    )

    return content, summary


def _save_mimebundle_format(
    spec: dict[str, Any],
    format: Literal["html", "png", "svg", "pdf", "vega"],
    fp: str | Path | IO[Any],
    inner_mode: Literal["vega-lite"],
    vega_version: str | None,
    vegalite_version: str | None,
    vegaembed_version: str | None,
    embed_options: dict[str, Any] | None,
    json_kwds: dict[str, Any],
    encoding: str,
    scale_factor: float,
    engine: Literal["vl-convert"] | None,
    inline: bool,
    **kwargs: Any,
) -> None:
    """Save chart using spec_to_mimebundle for formats that require it."""
    content, _ = _generate_content_and_summary(
        spec=spec,
        format=format,
        inner_mode=inner_mode,
        vega_version=vega_version,
        vegalite_version=vegalite_version,
        vegaembed_version=vegaembed_version,
        embed_options=embed_options,
        json_kwds=json_kwds,
        scale_factor=scale_factor,
        engine=engine,
        inline=inline,
        **kwargs,
    )

    if format == "html":
        write_file_or_filename(fp, content, mode="w", encoding=encoding)
    elif format == "png":
        write_file_or_filename(fp, content, mode="wb")
    elif format == "svg":
        write_file_or_filename(fp, content, mode="w", encoding=encoding)
    elif format == "pdf":
        write_file_or_filename(fp, content, mode="wb")
    else:  # vega
        write_file_or_filename(fp, content, mode="w", encoding=encoding)


def preview_export(
    chart,
    format: Literal["json", "html", "png", "svg", "pdf", "vega"],
    vega_version: str | None,
    vegaembed_version: str | None,
    mode: Literal["vega-lite"] | None = None,
    vegalite_version: str | None = None,
    embed_options: dict[str, Any] | None = None,
    json_kwds: dict[str, Any] | None = None,
    scale_factor: float = 1,
    engine: Literal["vl-convert"] | None = None,
    inline: bool = False,
    open_browser: bool = True,
    **kwargs,
) -> tuple[str, ExportSummary]:
    """
    Generate an export preview with summary information.

    This function creates an HTML preview page showing:
    - The export summary (dependencies, data embedding, theme, file size)
    - Whether the export is offline-safe
    - A live preview of the chart
    - Any warnings about potential issues

    Parameters
    ----------
    chart : alt.Chart
        the chart instance to preview
    format : string
        the format to preview: one of ['json', 'html', 'png', 'svg', 'pdf', 'vega']
    vega_version : string (optional)
        For html output, the version of vega.js to use
    vegaembed_version : string (optional)
        For html output, the version of vegaembed.js to use
    mode : string (optional)
        Must be 'vega-lite'. If not specified, then infer the mode from
        the '$schema' property of the spec, or the ``opt`` dictionary.
        If it's not specified in either of those places, then use 'vega-lite'.
    vegalite_version : string (optional)
        For html output, the version of vegalite.js to use
    embed_options : dict (optional)
        The vegaEmbed options dictionary. Default is {}
        (See https://github.com/vega/vega-embed for details)
    json_kwds : dict (optional)
        Additional keyword arguments are passed to the output method
        associated with the specified format.
    scale_factor : float (optional)
        scale_factor to use to change size/resolution of png or svg output
    engine: string {'vl-convert'}
        the conversion engine to use for 'png', 'svg', 'pdf', and 'vega' formats
    inline: bool (optional)
        If False (default), the required JavaScript libraries are loaded
        from a CDN location in the resulting html file.
        If True, the required JavaScript libraries are inlined into the resulting
        html file so that it will work without an internet connection.
        The vl-convert-python package is required if True.
    open_browser : bool (optional)
        If True (default), open the preview in the default web browser.
    **kwargs :
        additional kwargs passed to spec_to_mimebundle.

    Returns
    -------
    tuple[str, ExportSummary]
        A tuple containing (preview_html_path, export_summary).
        The summary contains detailed information about the export.
    """
    if _ := kwargs.pop("webdriver", None):
        deprecated_warn(
            "The webdriver argument is not relevant for the new vl-convert engine which replaced altair_saver. "
            "The argument will be removed in a future release.",
            version="5.0.0",
        )

    json_kwds = json_kwds or {}
    encoding = kwargs.get("encoding", "utf-8")

    def generate_preview() -> tuple[str, ExportSummary]:
        spec = chart.to_dict(context={"pre_transform": False})

        inner_mode = set_inspect_mode_argument(
            mode, embed_options or {}, spec, vegalite_version
        )

        _, summary = _generate_content_and_summary(
            spec=spec,
            format=format,
            inner_mode=inner_mode,
            vega_version=vega_version,
            vegalite_version=vegalite_version,
            vegaembed_version=vegaembed_version,
            embed_options=embed_options,
            json_kwds=json_kwds,
            scale_factor=scale_factor,
            engine=engine,
            inline=inline,
            **kwargs,
        )

        preview_html = spec_to_export_preview_html(
            spec=spec,
            summary=summary,
            mode=inner_mode,
            vega_version=vega_version,
            vegalite_version=vegalite_version,
            vegaembed_version=vegaembed_version,
            embed_options=embed_options,
            json_kwds=json_kwds,
        )

        return preview_html, summary

    if using_vegafusion():
        with data_transformers.disable_max_rows():
            preview_html, summary = generate_preview()
    else:
        with data_transformers.enable("default"), data_transformers.disable_max_rows():
            preview_html, summary = generate_preview()

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".html", delete=False, encoding=encoding
    ) as f:
        f.write(preview_html)
        preview_path = f.name

    if open_browser:
        webbrowser.open(f"file://{preview_path}")

    return preview_path, summary


def save(
    chart,
    fp: str | Path | IO[Any],
    vega_version: str | None,
    vegaembed_version: str | None,
    format: Literal["json", "html", "png", "svg", "pdf", "vega"] | None = None,
    mode: Literal["vega-lite"] | None = None,
    vegalite_version: str | None = None,
    embed_options: dict[str, Any] | None = None,
    json_kwds: dict[str, Any] | None = None,
    scale_factor: float = 1,
    engine: Literal["vl-convert"] | None = None,
    inline: bool = False,
    **kwargs,
) -> None:
    """
    Save a chart to file in a variety of formats.

    Supported formats are [json, html, png, svg, pdf, vega]

    Parameters
    ----------
    chart : alt.Chart
        the chart instance to save
    fp : string filename, pathlib.Path or file-like object
        file to which to write the chart.
    format : string (optional)
        the format to write: one of ['json', 'html', 'png', 'svg', 'pdf', 'vega'].
        If not specified, the format will be determined from the filename.
    mode : string (optional)
        Must be 'vega-lite'. If not specified, then infer the mode from
        the '$schema' property of the spec, or the ``opt`` dictionary.
        If it's not specified in either of those places, then use 'vega-lite'.
    vega_version : string (optional)
        For html output, the version of vega.js to use
    vegalite_version : string (optional)
        For html output, the version of vegalite.js to use
    vegaembed_version : string (optional)
        For html output, the version of vegaembed.js to use
    embed_options : dict (optional)
        The vegaEmbed options dictionary. Default is {}
        (See https://github.com/vega/vega-embed for details)
    json_kwds : dict (optional)
        Additional keyword arguments are passed to the output method
        associated with the specified format.
    scale_factor : float (optional)
        scale_factor to use to change size/resolution of png or svg output
    engine: string {'vl-convert'}
        the conversion engine to use for 'png', 'svg', 'pdf', and 'vega' formats
    inline: bool (optional)
        If False (default), the required JavaScript libraries are loaded
        from a CDN location in the resulting html file.
        If True, the required JavaScript libraries are inlined into the resulting
        html file so that it will work without an internet connection.
        The vl-convert-python package is required if True.
    **kwargs :
        additional kwargs passed to spec_to_mimebundle.
    """
    if _ := kwargs.pop("webdriver", None):
        deprecated_warn(
            "The webdriver argument is not relevant for the new vl-convert engine which replaced altair_saver. "
            "The argument will be removed in a future release.",
            version="5.0.0",
        )

    json_kwds = json_kwds or {}
    encoding = kwargs.get("encoding", "utf-8")
    format = set_inspect_format_argument(format, fp, inline)  # type: ignore

    def perform_save() -> None:
        spec = chart.to_dict(context={"pre_transform": False})

        inner_mode = set_inspect_mode_argument(
            mode, embed_options or {}, spec, vegalite_version
        )

        if format == "json":
            json_spec = json.dumps(spec, **json_kwds)
            write_file_or_filename(fp, json_spec, mode="w", encoding=encoding)
        elif format in {"html", "png", "svg", "pdf", "vega"}:
            _save_mimebundle_format(
                spec=spec,
                format=format,
                fp=fp,
                inner_mode=inner_mode,
                vega_version=vega_version,
                vegalite_version=vegalite_version,
                vegaembed_version=vegaembed_version,
                embed_options=embed_options,
                json_kwds=json_kwds,
                encoding=encoding,
                scale_factor=scale_factor,
                engine=engine,
                inline=inline,
                **kwargs,
            )
        else:
            msg = f"Unsupported format: '{format}'"
            raise ValueError(msg)

    if using_vegafusion():
        with data_transformers.disable_max_rows():
            perform_save()
    else:
        with data_transformers.enable("default"), data_transformers.disable_max_rows():
            perform_save()
