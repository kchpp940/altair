"""Diagnostic information for Altair environment."""

from __future__ import annotations

import platform
import sys
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as importlib_version
from typing import Any

from packaging.version import Version

from altair.utils.schemapi import VERSIONS

OPTIONAL_DEPS = {
    "vl-convert-python": "用于 PNG/SVG/PDF/Vega 导出",
    "vegafusion": "用于大数据集处理和 server-side 渲染",
    "pandas": "常用数据源",
    "numpy": "数据处理",
    "pyarrow": "数据转换和交换协议",
}


def _get_python_version() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


def _get_altair_version() -> str:
    try:
        return importlib_version("altair")
    except PackageNotFoundError:
        return "unknown (development version)"


def _get_dependency_version(dep_name: str) -> tuple[str, bool]:
    try:
        return importlib_version(dep_name), True
    except PackageNotFoundError:
        return "not installed", False


def _check_vl_convert() -> dict[str, Any]:
    from altair.utils._importers import import_vl_convert

    try:
        import_vl_convert()
        version = importlib_version("vl-convert-python")
        return {
            "available": True,
            "version": version,
            "meets_minimum": True,
        }
    except ImportError:
        return {
            "available": False,
            "version": "not installed",
            "meets_minimum": False,
        }
    except RuntimeError as e:
        return {
            "available": False,
            "version": "unknown",
            "meets_minimum": False,
            "error": str(e),
        }


def _check_vegafusion() -> dict[str, Any]:
    from altair.utils._importers import import_vegafusion

    try:
        import_vegafusion()
        version = importlib_version("vegafusion")
        return {
            "available": True,
            "version": version,
            "meets_minimum": True,
        }
    except ImportError:
        return {
            "available": False,
            "version": "not installed",
            "meets_minimum": False,
        }
    except RuntimeError as e:
        return {
            "available": False,
            "version": "unknown",
            "meets_minimum": False,
            "error": str(e),
        }


def _check_export_abilities(vl_convert_available: bool) -> dict[str, bool]:
    return {
        "json": True,
        "html": True,
        "png": vl_convert_available,
        "svg": vl_convert_available,
        "pdf": vl_convert_available,
        "vega": vl_convert_available,
    }


def diagnostic_info() -> dict[str, Any]:
    """
    Gather diagnostic information about the current Altair environment.

    Returns
    -------
    dict
        A dictionary containing:
        - Python version
        - Altair version
        - Key dependency versions (with minimum requirements)
        - Active renderer, data transformer, and theme
        - vl-convert availability and version
        - vegafusion availability and version
        - Supported export formats
        - System information
    """
    from altair import data_transformers, renderers, theme
    from altair.vegalite.v6.display import (
        VEGA_VERSION,
        VEGAEMBED_VERSION,
        VEGALITE_VERSION,
    )

    python_version = _get_python_version()
    altair_version = _get_altair_version()

    dependencies: dict[str, dict[str, Any]] = {}

    for name, description in OPTIONAL_DEPS.items():
        installed_version, is_installed = _get_dependency_version(name)
        min_version = VERSIONS.get(name, "N/A")
        dependencies[name] = {
            "installed_version": installed_version,
            "minimum_required": min_version,
            "is_installed": is_installed,
            "description": description,
        }

    vl_convert = _check_vl_convert()
    vegafusion = _check_vegafusion()

    export_abilities = _check_export_abilities(vl_convert["available"])

    info: dict[str, Any] = {
        "system": {
            "python_version": python_version,
            "platform": platform.platform(),
            "platform_system": platform.system(),
        },
        "altair": {
            "version": altair_version,
            "vega_version": VEGA_VERSION,
            "vegalite_version": VEGALITE_VERSION,
            "vegaembed_version": VEGAEMBED_VERSION,
        },
        "plugins": {
            "active_renderer": renderers.active,
            "active_data_transformer": data_transformers.active,
            "active_theme": theme.active,
        },
        "dependencies": dependencies,
        "vl_convert": vl_convert,
        "vegafusion": vegafusion,
        "export_abilities": export_abilities,
    }

    return info


def _format_dict(d: dict[str, Any], indent: int = 0) -> str:
    lines: list[str] = []
    indent_str = "  " * indent

    for key, value in d.items():
        if isinstance(value, dict):
            lines.append(f"{indent_str}{key}:")
            lines.append(_format_dict(value, indent + 1))
        elif isinstance(value, bool):
            lines.append(f"{indent_str}{key}: {'✓' if value else '✗'}")
        else:
            lines.append(f"{indent_str}{key}: {value}")

    return "\n".join(lines)


def _format_dependency_status(dep_name: str, dep_info: dict[str, Any]) -> str:
    if dep_info["is_installed"]:
        min_ver = dep_info["minimum_required"]
        if min_ver != "N/A":
            try:
                meets = Version(dep_info["installed_version"]) >= Version(
                    min_ver.lstrip("v")
                )
                status_text = (
                    f"✓ 满足最低版本要求 (>= {min_ver})"
                    if meets
                    else f"! 版本过低 (需要 >= {min_ver})"
                )
            except Exception:
                status_text = (
                    f"版本: {dep_info['installed_version']}, 最低要求: {min_ver}"
                )
        else:
            status_text = f"版本: {dep_info['installed_version']}"
    else:
        status_text = "未安装"

    return f"  {dep_name}: {status_text} ({dep_info['description']})"


def format_diagnostic_info(info: dict[str, Any]) -> str:
    """
    Format diagnostic information into a human-readable string.

    Parameters
    ----------
    info : dict
        Dictionary returned by diagnostic_info()

    Returns
    -------
    str
        Formatted diagnostic information
    """
    lines: list[str] = []

    lines.append("=" * 70)
    lines.append("Altair 环境诊断信息")
    lines.append("=" * 70)
    lines.append("")

    lines.append("系统信息:")
    lines.append("-" * 70)
    lines.append(_format_dict(info["system"]))
    lines.append("")

    lines.append("Altair 版本信息:")
    lines.append("-" * 70)
    lines.append(_format_dict(info["altair"]))
    lines.append("")

    lines.append("当前启用的插件:")
    lines.append("-" * 70)
    lines.append(_format_dict(info["plugins"]))
    lines.append("")

    lines.append("可选依赖状态:")
    lines.append("-" * 70)
    for name, dep_info in info["dependencies"].items():
        lines.append(_format_dependency_status(name, dep_info))
    lines.append("")

    lines.append("导出功能可用性:")
    lines.append("-" * 70)
    for fmt, available in info["export_abilities"].items():
        status = "✓ 可用" if available else "✗ 不可用"
        note = "" if available else " (需要 vl-convert-python)"
        lines.append(f"  {fmt}: {status}{note}")
    lines.append("")

    lines.append("vl-convert 状态:")
    lines.append("-" * 70)
    vlc = info["vl_convert"]
    status = "✓ 可用" if vlc["available"] else "✗ 不可用"
    lines.append(f"  状态: {status}")
    lines.append(f"  安装版本: {vlc['version']}")
    if "error" in vlc:
        lines.append(f"  问题: {vlc['error']}")
    lines.append("")

    lines.append("vegafusion 状态:")
    lines.append("-" * 70)
    vf = info["vegafusion"]
    status = "✓ 可用" if vf["available"] else "✗ 不可用"
    lines.append(f"  状态: {status}")
    lines.append(f"  安装版本: {vf['version']}")
    if "error" in vf:
        lines.append(f"  问题: {vf['error']}")
    lines.append("")

    lines.append("=" * 70)

    return "\n".join(lines)


def print_diagnostic_info() -> None:
    """
    Print diagnostic information about the current Altair environment.

    This includes:
    - Python version
    - Altair, Vega, Vega-Lite, and Vega-Embed versions
    - Active plugins (renderer, data transformer, theme)
    - Optional dependencies with version info
    - vl-convert and vegafusion availability
    - Supported export formats
    """
    info = diagnostic_info()
    print(format_diagnostic_info(info))
