from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version as importlib_version
from importlib.util import find_spec
from typing import TYPE_CHECKING, TypedDict
from urllib.parse import quote_plus

from packaging.version import Version

from altair.utils.schemapi import VERSIONS

if TYPE_CHECKING:
    from types import ModuleType


class DependencyInfo(TypedDict, total=False):
    import_name: str
    install_name: str
    min_version: str | None
    description: str
    import_attr: str | None


DEPENDENCY_REGISTRY: dict[str, DependencyInfo] = {
    "pandas": {
        "import_name": "pandas",
        "install_name": "pandas",
        "min_version": None,
        "description": "This feature requires the 'pandas' package.",
    },
    "polars": {
        "import_name": "polars",
        "install_name": "polars",
        "min_version": None,
        "description": "This feature requires the 'polars' package.",
    },
    "pyarrow": {
        "import_name": "pyarrow",
        "install_name": "pyarrow",
        "min_version": "11.0.0",
        "description": "Usage of the DataFrame Interchange Protocol",
        "import_attr": "interchange",
    },
    "vegafusion": {
        "import_name": "vegafusion",
        "install_name": "vegafusion",
        "min_version": VERSIONS["vegafusion"],
        "description": 'The "vegafusion" data transformer and chart.transformed_data feature',
    },
    "vl-convert": {
        "import_name": "vl_convert",
        "install_name": "vl-convert-python",
        "min_version": VERSIONS["vl-convert-python"],
        "description": "The vl-convert Vega-Lite compiler and file export feature",
    },
}


@dataclass(frozen=True)
class DependencyConfig:
    import_name: str
    install_name: str
    min_version: str | None = None
    description: str = ""
    import_attr: str | None = None

    @classmethod
    def from_registry(cls, key: str, /) -> "DependencyConfig":
        if key not in DEPENDENCY_REGISTRY:
            return cls(import_name=key, install_name=key)
        info = DEPENDENCY_REGISTRY[key]
        return cls(
            import_name=info.get("import_name", key),
            install_name=info.get("install_name", key),
            min_version=info.get("min_version"),
            description=info.get("description", ""),
            import_attr=info.get("import_attr"),
        )


def is_available(
    packages: str | Iterable[str],
    *more_packages: str,
    require_all: bool = True,
) -> bool:
    """
    Check if one or more packages are available for import.

    Parameters
    ----------
    packages : str or Iterable[str]
        One or more package names to check. Can be a single string, or an
        iterable like a tuple or list.
    *more_packages : str
        Additional package names.
    require_all : bool, default True
        If True, all packages must be available.
        If False, at least one package must be available.

    Returns
    -------
    bool
        True if the availability condition is met, False otherwise.

    Examples
    --------
    >>> is_available("pandas")
    True
    >>> is_available("pandas", "polars")
    True
    >>> is_available(("pandas", "polars"))
    True
    >>> is_available(["pandas", "polars"])
    True
    >>> is_available("pandas", "non_existent", require_all=False)
    True
    >>> is_available("pandas", "non_existent", require_all=True)
    False
    """
    if not more_packages and isinstance(packages, str):
        return find_spec(packages) is not None

    pkgs_names = packages if not isinstance(packages, str) else (packages,)
    names = list(pkgs_names) + list(more_packages)
    fn = all if require_all else any
    return fn(find_spec(name) is not None for name in names)


def is_available_all(
    packages: str | Iterable[str],
    *more_packages: str,
    require_all: bool = True,
) -> bool:
    """
    Check if one or more packages are available for import.

    Alias of :func:`is_available` for backward compatibility.
    """
    return is_available(packages, *more_packages, require_all=require_all)


def format_install_hint(install_name: str, min_version: str | None = None) -> str:
    """
    Format installation hints for a package.

    Parameters
    ----------
    install_name : str
        The package name used for pip/conda install.
    min_version : str, optional
        Minimum version requirement.

    Returns
    -------
    str
        Formatted installation instructions.
    """
    version_spec = f">={min_version}" if min_version else ""
    package_spec = f"{install_name}{version_spec}"
    return (
        f"This can be installed with pip using:\n"
        f"    pip install {quote_plus(package_spec)}\n"
        f"or conda using:\n"
        f"    conda install -c conda-forge {install_name}"
    )


def _format_feature_error_msg(
    description: str,
    install_name: str,
    min_version: str | None,
    original_err: Exception,
) -> str:
    """Format a consistent error message for missing feature dependencies."""
    parts = [description]
    if min_version:
        parts.append(f"Requires version {min_version} or greater of the '{install_name}' package.")
    parts.append(format_install_hint(install_name, min_version))
    parts.append(f"\nImportError: {original_err.args[0]}")
    return "\n".join(parts)


def _format_backend_error_msg(
    backend_name: str,
    required_packages: Sequence[str],
    missing_package: str,
) -> str:
    """Format a consistent error message for missing backend dependencies."""
    if len(required_packages) == 1:
        depends = f"{required_packages[0]!r} package"
    else:
        depends = ", ".join(f"{req!r}" for req in required_packages) + " packages"

    return (
        f"Backend {backend_name!r} requires the {depends}, "
        f"but {missing_package!r} could not be found.\n"
        f"{format_install_hint(missing_package)}"
    )


def dependency_missing_error(
    dependency_key: str,
    feature_name: str | None = None,
    /,
) -> ImportError:
    """
    Create a consistent ImportError for missing feature dependencies.

    Parameters
    ----------
    dependency_key : str
        Key in DEPENDENCY_REGISTRY (e.g., "pandas", "vl-convert").
    feature_name : str, optional
        Optional feature name for more descriptive error message.

    Returns
    -------
    ImportError
        A properly formatted ImportError with installation hints.
    """
    config = DependencyConfig.from_registry(dependency_key)
    parts = [feature_name or config.description or f"This feature requires the '{config.import_name}' package."]
    if config.min_version:
        parts.append(f"Requires version {config.min_version} or greater of the '{config.install_name}' package.")
    parts.append(format_install_hint(config.install_name, config.min_version))
    msg = "\n".join(parts)
    return ImportError(msg)


def vl_convert_missing_error(
    context: Literal["engine", "format"] = "engine",
    format_name: str | None = None,
    /,
) -> ValueError:
    """
    Create a consistent ValueError for missing vl-convert in save/mimebundle context.

    Parameters
    ----------
    context : Literal["engine", "format"], default "engine"
        The context where vl-convert is needed.
    format_name : str, optional
        The format being used (for format context).

    Returns
    -------
    ValueError
        A properly formatted ValueError.
    """
    config = DependencyConfig.from_registry("vl-convert")
    if context == "engine":
        msg = (
            f"The 'vl-convert' conversion engine requires the {config.install_name} package.\n"
            f"{format_install_hint(config.install_name, config.min_version)}"
        )
    else:
        msg = (
            f"Saving charts in {format_name!r} format requires the {config.install_name} package.\n"
            f"{format_install_hint(config.install_name, config.min_version)}"
        )
    return ValueError(msg)


def module_not_found_error(
    backend_name: str,
    required_packages: Sequence[str],
    missing_package: str,
    /,
) -> ModuleNotFoundError:
    """
    Create a consistent ModuleNotFoundError for missing dependencies.

    Parameters
    ----------
    backend_name : str
        Name of the backend or feature that requires these packages.
    required_packages : Sequence[str]
        All packages required by this backend.
    missing_package : str
        The specific package that is missing.

    Returns
    -------
    ModuleNotFoundError
        A properly formatted exception with installation hints.
    """
    msg = _format_backend_error_msg(backend_name, required_packages, missing_package)
    return ModuleNotFoundError(msg, name=missing_package)


def _check_version_and_import(
    config: DependencyConfig,
    /,
) -> ModuleType:
    """
    Check version and import a package with consistent error messages.

    Parameters
    ----------
    config : DependencyConfig
        The dependency configuration.

    Returns
    -------
    ModuleType
        The imported module.

    Raises
    ------
    ImportError
        If the package is not installed.
    RuntimeError
        If the package version is too old.
    """
    import importlib

    try:
        if config.min_version:
            try:
                version = importlib_version(config.install_name)
                if Version(version) < Version(config.min_version):
                    msg = (
                        f"The {config.install_name} package must be version {config.min_version} or greater. "
                        f"Found version {version}"
                    )
                    raise RuntimeError(msg)
            except PackageNotFoundError as err:
                msg = _format_feature_error_msg(
                    config.description,
                    config.install_name,
                    config.min_version,
                    err,
                )
                raise ImportError(msg) from err

        if config.import_attr:
            module = importlib.import_module(f"{config.import_name}.{config.import_attr}")
        else:
            module = importlib.import_module(config.import_name)

        return module
    except ImportError as err:
        msg = _format_feature_error_msg(
            config.description,
            config.install_name,
            config.min_version,
            err,
        )
        raise ImportError(msg) from err


def import_vegafusion() -> ModuleType:
    """
    Import vegafusion with version checking and helpful error messages.

    Returns
    -------
    ModuleType
        The imported vegafusion module.

    Raises
    ------
    ImportError
        If vegafusion is not installed.
    RuntimeError
        If the installed version is too old.
    """
    return _check_version_and_import(DependencyConfig.from_registry("vegafusion"))


def vegafusion_available() -> bool:
    """
    Check if vegafusion is available with the required minimum version.

    Returns
    -------
    bool
        True if vegafusion is available and meets version requirements.
    """
    try:
        import_vegafusion()
        return True
    except (ImportError, RuntimeError):
        return False


def import_vl_convert() -> ModuleType:
    """
    Import vl-convert with version checking and helpful error messages.

    Returns
    -------
    ModuleType
        The imported vl_convert module.

    Raises
    ------
    ImportError
        If vl-convert-python is not installed.
    RuntimeError
        If the installed version is too old.
    """
    return _check_version_and_import(DependencyConfig.from_registry("vl-convert"))


def vl_convert_available() -> bool:
    """
    Check if vl-convert is available with the required minimum version.

    Returns
    -------
    bool
        True if vl-convert is available and meets version requirements.
    """
    try:
        import_vl_convert()
        return True
    except (ImportError, RuntimeError):
        return False


def vl_version_for_vl_convert() -> str:
    """
    Compute VlConvert's vl_version string.

    Converts from SCHEMA_VERSION format 'v5.2.0' to 'v5_2'.

    Returns
    -------
    str
        The formatted version string for vl-convert.
    """
    from altair.vegalite import SCHEMA_VERSION

    return "_".join(SCHEMA_VERSION.split(".")[:2])


def import_pyarrow_interchange() -> ModuleType:
    """
    Import pyarrow.interchange with version checking and helpful error messages.

    Returns
    -------
    ModuleType
        The imported pyarrow.interchange module.

    Raises
    ------
    ImportError
        If pyarrow is not installed.
    RuntimeError
        If the installed version is too old.
    """
    return _check_version_and_import(DependencyConfig.from_registry("pyarrow"))


def pyarrow_available() -> bool:
    """
    Check if pyarrow is available with the required minimum version.

    Returns
    -------
    bool
        True if pyarrow is available and meets version requirements.
    """
    try:
        import_pyarrow_interchange()
        return True
    except (ImportError, RuntimeError):
        return False


def import_pandas() -> ModuleType:
    """
    Import pandas with helpful error messages.

    Returns
    -------
    ModuleType
        The imported pandas module.

    Raises
    ------
    ImportError
        If pandas is not installed.
    """
    return _check_version_and_import(DependencyConfig.from_registry("pandas"))


def pandas_available() -> bool:
    """
    Check if pandas is available.

    Returns
    -------
    bool
        True if pandas is available.
    """
    return is_available("pandas")


def import_polars() -> ModuleType:
    """
    Import polars with helpful error messages.

    Returns
    -------
    ModuleType
        The imported polars module.

    Raises
    ------
    ImportError
        If polars is not installed.
    """
    return _check_version_and_import(DependencyConfig.from_registry("polars"))


def polars_available() -> bool:
    """
    Check if polars is available.

    Returns
    -------
    bool
        True if polars is available.
    """
    return is_available("polars")
