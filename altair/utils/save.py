from __future__ import annotations

import json
import pathlib
import warnings
from typing import IO, TYPE_CHECKING, Any, Literal

from altair.utils._vegafusion_data import using_vegafusion
from altair.utils.deprecation import deprecated_warn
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


def _resolve_format(
    format: str | None, fp: str | Path | IO[Any], inline: bool
) -> str:
    """Resolve the format argument, inferring from file extension if not provided."""
    if format is None:
        if isinstance(fp, (str, pathlib.Path)):
            format = pathlib.Path(fp).suffix.lstrip(".")
        else:
            raise ValueError(
                "must specify file format: ['png', 'svg', 'pdf', 'html', 'json', 'vega']"
            )

    if format != "html" and inline:
        warnings.warn("inline argument ignored for non HTML formats.", stacklevel=1)

    return format


def _validate_mode(
    mode: Literal["vega-lite"] | None,
    embed_options: dict[str, Any],
    spec: dict[str, Any],
    vegalite_version: str | None,
) -> Literal["vega-lite"]:
    """Validate and resolve the mode argument."""
    if mode is None:
        if "mode" in embed_options:
            mode = embed_options["mode"]
        elif "$schema" in spec:
            mode = spec["$schema"].split("/")[-2]
        else:
            mode = "vega-lite"

    if mode != "vega-lite":
        raise ValueError(f"mode must be 'vega-lite', not '{mode}'")

    if mode == "vega-lite" and vegalite_version is None:
        raise ValueError("must specify vega-lite version")

    return mode


def _get_output_mode(format: str) -> Literal["text", "binary"]:
    """Determine whether the output format requires text or binary mode."""
    if format in {"png", "pdf"}:
        return "binary"
    return "text"


def _handle_json_format(
    spec: dict[str, Any],
    fp: str | Path | IO[Any],
    json_kwds: dict[str, Any],
    encoding: str,
) -> None:
    """Save chart as JSON (Vega-Lite spec)."""
    json_spec = json.dumps(spec, **json_kwds)
    write_file_or_filename(fp, json_spec, mode="w", encoding=encoding)


def _handle_html_format(
    spec: dict[str, Any],
    fp: str | Path | IO[Any],
    inner_mode: Literal["vega-lite"],
    vega_version: str | None,
    vegalite_version: str | None,
    vegaembed_version: str | None,
    embed_options: dict[str, Any] | None,
    json_kwds: dict[str, Any],
    encoding: str,
    inline: bool,
    **kwargs: Any,
) -> None:
    """Save chart as HTML with inline or CDN JavaScript libraries."""
    if inline:
        kwargs["template"] = "inline"
    
    mb_result = spec_to_mimebundle(
        spec=spec,
        format="html",
        mode=inner_mode,
        vega_version=vega_version,
        vegalite_version=vegalite_version,
        vegaembed_version=vegaembed_version,
        embed_options=embed_options,
        json_kwds=json_kwds,
        **kwargs,
    )
    write_file_or_filename(fp, mb_result["text/html"], mode="w", encoding=encoding)


def _handle_image_format(
    spec: dict[str, Any],
    format: Literal["png", "svg", "pdf", "vega"],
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
    **kwargs: Any,
) -> None:
    """Save chart as PNG, SVG, PDF, or compiled Vega spec using vl-convert."""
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

    if format == "png":
        # PNG returns a tuple of (data, metadata)
        write_file_or_filename(fp, mb_result[0]["image/png"], mode="wb")
    elif format == "svg":
        write_file_or_filename(
            fp, mb_result["image/svg+xml"], mode="w", encoding=encoding
        )
    elif format == "pdf":
        write_file_or_filename(fp, mb_result["application/pdf"], mode="wb")
    elif format == "vega":
        json_spec = json.dumps(
            mb_result["application/vnd.vega.v6+json"], **json_kwds
        )
        write_file_or_filename(fp, json_spec, mode="w", encoding=encoding)


def _validate_and_resolve_kwargs(
    kwargs: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Validate and preprocess kwargs passed to save(), handling deprecations."""
    if _ := kwargs.pop("webdriver", None):
        deprecated_warn(
            "The webdriver argument is not relevant for the new vl-convert engine which replaced altair_saver. "
            "The argument will be removed in a future release.",
            version="5.0.0",
        )
    
    encoding = kwargs.get("encoding", "utf-8")
    return encoding, kwargs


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
    encoding, kwargs = _validate_and_resolve_kwargs(kwargs)
    json_kwds = json_kwds or {}
    format = _resolve_format(format, fp, inline)

    def perform_save() -> None:
        spec = chart.to_dict(context={"pre_transform": False})

        inner_mode = _validate_mode(
            mode, embed_options or {}, spec, vegalite_version
        )

        if format == "json":
            _handle_json_format(spec, fp, json_kwds, encoding)
        elif format == "html":
            _handle_html_format(
                spec=spec,
                fp=fp,
                inner_mode=inner_mode,
                vega_version=vega_version,
                vegalite_version=vegalite_version,
                vegaembed_version=vegaembed_version,
                embed_options=embed_options,
                json_kwds=json_kwds,
                encoding=encoding,
                inline=inline,
                **kwargs,
            )
        elif format in {"png", "svg", "pdf", "vega"}:
            _handle_image_format(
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
                **kwargs,
            )
        else:
            raise ValueError(f"Unsupported format: '{format}'")

    if using_vegafusion():
        with data_transformers.disable_max_rows():
            perform_save()
    else:
        with data_transformers.enable("default"), data_transformers.disable_max_rows():
            perform_save()
