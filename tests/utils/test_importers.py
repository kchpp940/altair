from __future__ import annotations

import sys
from collections.abc import Generator
from unittest import mock

import pytest

from altair.utils._importers import (
    DEPENDENCY_REGISTRY,
    DependencyConfig,
    dependency_missing_error,
    format_install_hint,
    import_pandas,
    import_polars,
    import_pyarrow_interchange,
    import_vegafusion,
    import_vl_convert,
    is_available,
    is_available_all,
    module_not_found_error,
    pandas_available,
    polars_available,
    pyarrow_available,
    vegafusion_available,
    vl_convert_available,
    vl_convert_missing_error,
)


class TestDependencyRegistry:
    def test_dependency_registry_contains_all_required_packages(self):
        assert "pandas" in DEPENDENCY_REGISTRY
        assert "polars" in DEPENDENCY_REGISTRY
        assert "pyarrow" in DEPENDENCY_REGISTRY
        assert "vegafusion" in DEPENDENCY_REGISTRY
        assert "vl-convert" in DEPENDENCY_REGISTRY

    def test_dependency_config_from_registry(self):
        config = DependencyConfig.from_registry("pandas")
        assert config.import_name == "pandas"
        assert config.install_name == "pandas"

        config_vl = DependencyConfig.from_registry("vl-convert")
        assert config_vl.import_name == "vl_convert"
        assert config_vl.install_name == "vl-convert-python"

        config_unknown = DependencyConfig.from_registry("unknown_package")
        assert config_unknown.import_name == "unknown_package"
        assert config_unknown.install_name == "unknown_package"


class TestIsAvailable:
    def test_is_available_existing_package(self):
        assert is_available("json") is True

    def test_is_available_non_existing_package(self):
        assert is_available("non_existent_package_xyz") is False

    def test_is_available_single_package(self):
        assert is_available("json") is True

    def test_is_available_multiple_packages_via_args(self):
        assert is_available("json", "os", "sys") is True

    def test_is_available_multiple_packages_require_all_false(self):
        assert (
            is_available("json", "non_existent_package_xyz", require_all=False)
            is True
        )

    def test_is_available_multiple_packages_require_all_true(self):
        assert (
            is_available("json", "non_existent_package_xyz", require_all=True)
            is False
        )

    def test_is_available_with_list(self):
        assert is_available(["json", "os"]) is True

    def test_is_available_with_tuple(self):
        assert is_available(("json", "os")) is True

    def test_is_available_with_mixed_args_and_iterable(self):
        assert is_available(["json", "os"], "sys") is True


class TestIsAvailableAll:
    def test_is_available_all_is_alias(self):
        assert is_available_all("json") == is_available("json")
        assert is_available_all(["json", "os"]) == is_available(["json", "os"])


class TestFormatInstallHint:
    def test_format_install_hint_without_version(self):
        result = format_install_hint("pandas")
        assert "pip install pandas" in result
        assert "conda install -c conda-forge pandas" in result

    def test_format_install_hint_with_version(self):
        result = format_install_hint("pyarrow", "11.0.0")
        assert "pip install pyarrow%3E%3D11.0.0" in result
        assert "conda install -c conda-forge pyarrow" in result


class TestUnifiedErrorGeneration:
    def test_dependency_missing_error_basic(self):
        err = dependency_missing_error("pandas")
        assert isinstance(err, ImportError)
        assert "This feature requires the 'pandas' package." in str(err)
        assert "pip install pandas" in str(err)
        assert "conda install -c conda-forge pandas" in str(err)

    def test_dependency_missing_error_with_feature_name(self):
        err = dependency_missing_error(
            "pandas", "pandas is required to convert a dict to a CSV string"
        )
        assert isinstance(err, ImportError)
        assert "pandas is required to convert a dict to a CSV string" in str(err)
        assert "pip install pandas" in str(err)

    def test_dependency_missing_error_with_min_version(self):
        err = dependency_missing_error("pyarrow")
        assert isinstance(err, ImportError)
        assert "version 11.0.0" in str(err)
        assert "pip install pyarrow%3E%3D11.0.0" in str(err)
        assert "conda install -c conda-forge pyarrow" in str(err)

    def test_dependency_missing_error_vl_convert(self):
        err = dependency_missing_error("vl-convert")
        assert isinstance(err, ImportError)
        assert "vl-convert Vega-Lite compiler" in str(err)
        assert "pip install vl-convert-python" in str(err)
        assert "conda install -c conda-forge vl-convert-python" in str(err)

    def test_vl_convert_missing_error_engine_context(self):
        err = vl_convert_missing_error("engine")
        assert isinstance(err, ValueError)
        assert "'vl-convert' conversion engine" in str(err)
        assert "pip install vl-convert-python" in str(err)
        assert "conda install -c conda-forge vl-convert-python" in str(err)

    def test_vl_convert_missing_error_format_context(self):
        err = vl_convert_missing_error("format", "png")
        assert isinstance(err, ValueError)
        assert "png" in str(err)
        assert "pip install vl-convert-python" in str(err)
        assert "conda install -c conda-forge vl-convert-python" in str(err)

    def test_error_messages_are_stable(self):
        msgs1 = [str(dependency_missing_error("pandas")) for _ in range(3)]
        assert all(msg == msgs1[0] for msg in msgs1)

        msgs2 = [str(vl_convert_missing_error("engine")) for _ in range(3)]
        assert all(msg == msgs2[0] for msg in msgs2)


class TestModuleNotFoundError:
    def test_module_not_found_error_single_package(self):
        err = module_not_found_error("polars", ["polars"], "polars")
        assert isinstance(err, ModuleNotFoundError)
        assert "Backend 'polars' requires the 'polars' package" in str(err)
        assert "'polars' could not be found" in str(err)
        assert "pip install polars" in str(err)
        assert "conda install -c conda-forge polars" in str(err)
        assert err.name == "polars"

    def test_module_not_found_error_multiple_packages(self):
        err = module_not_found_error(
            "pandas[pyarrow]", ["pandas", "pyarrow"], "pyarrow"
        )
        assert isinstance(err, ModuleNotFoundError)
        assert "'pandas', 'pyarrow' packages" in str(err)
        assert "'pyarrow' could not be found" in str(err)
        assert "pip install pyarrow" in str(err)


class TestAvailabilityCheckers:
    def test_availability_checkers_return_bool(self):
        assert isinstance(pandas_available(), bool)
        assert isinstance(polars_available(), bool)
        assert isinstance(pyarrow_available(), bool)
        assert isinstance(vegafusion_available(), bool)
        assert isinstance(vl_convert_available(), bool)


class TestImportFunctionsMissingDependencies:
    @pytest.fixture
    def mock_import_module_missing(self) -> Generator[mock.MagicMock, None, None]:
        def side_effect(name: str):
            raise ImportError(f"No module named '{name}'")

        with mock.patch(
            "importlib.import_module", side_effect=side_effect
        ) as mock_import:
            yield mock_import

    @pytest.fixture
    def mock_import_lib_version_missing(self) -> Generator[mock.MagicMock, None, None]:
        def side_effect(pkg: str):
            from importlib.metadata import PackageNotFoundError
            raise PackageNotFoundError(f"No package metadata found for {pkg}")

        with mock.patch(
            "altair.utils._importers.importlib_version", side_effect=side_effect
        ) as mock_version:
            yield mock_version

    def test_import_pandas_missing_error_message_structure(
        self, mock_import_module_missing
    ):
        with pytest.raises(ImportError) as exc_info:
            import_pandas()

        err_msg = str(exc_info.value)
        assert "This feature requires the 'pandas' package." in err_msg
        assert "pip install pandas" in err_msg
        assert "conda install -c conda-forge pandas" in err_msg
        assert "ImportError:" in err_msg

    def test_import_polars_missing_error_message_structure(
        self, mock_import_module_missing
    ):
        with pytest.raises(ImportError) as exc_info:
            import_polars()

        err_msg = str(exc_info.value)
        assert "This feature requires the 'polars' package." in err_msg
        assert "pip install polars" in err_msg
        assert "conda install -c conda-forge polars" in err_msg
        assert "ImportError:" in err_msg

    def test_import_pyarrow_interchange_missing_raises_import_error_with_stable_message(
        self, mock_import_lib_version_missing
    ):
        with pytest.raises(ImportError) as exc_info:
            import_pyarrow_interchange()

        err_msg = str(exc_info.value)
        assert "DataFrame Interchange Protocol" in err_msg
        assert "version 11.0.0" in err_msg
        assert "pyarrow" in err_msg
        assert "pip install pyarrow%3E%3D11.0.0" in err_msg

    def test_import_vl_convert_missing_raises_import_error_with_stable_message(
        self, mock_import_lib_version_missing
    ):
        with pytest.raises(ImportError) as exc_info:
            import_vl_convert()

        err_msg = str(exc_info.value)
        assert "vl-convert Vega-Lite compiler" in err_msg
        assert "vl-convert-python" in err_msg
        assert "pip install vl-convert-python" in err_msg
        assert "conda install -c conda-forge vl-convert-python" in err_msg

    def test_import_vegafusion_missing_raises_import_error_with_stable_message(
        self, mock_import_lib_version_missing
    ):
        with pytest.raises(ImportError) as exc_info:
            import_vegafusion()

        err_msg = str(exc_info.value)
        assert "vegafusion" in err_msg
        assert "data transformer" in err_msg
        assert "pip install vegafusion" in err_msg
        assert "conda install -c conda-forge vegafusion" in err_msg

    def test_error_messages_consistent_format(self):
        msg1 = (
            "This feature requires the 'pandas' package.\n"
            f"{format_install_hint('pandas')}\n\n"
            "ImportError: No module named 'pandas'"
        )
        msg2 = (
            "This feature requires the 'pandas' package.\n"
            f"{format_install_hint('pandas')}\n\n"
            "ImportError: No module named 'pandas'"
        )
        msg3 = (
            "This feature requires the 'pandas' package.\n"
            f"{format_install_hint('pandas')}\n\n"
            "ImportError: No module named 'pandas'"
        )

        assert msg1 == msg2 == msg3


class TestVersionTooOld:
    @pytest.fixture
    def mock_old_version(self) -> Generator[mock.MagicMock, None, None]:
        def side_effect(pkg: str):
            return "0.0.1"

        with mock.patch(
            "altair.utils._importers.importlib_version", side_effect=side_effect
        ) as mock_version:
            yield mock_version

    def test_import_vl_convert_old_version_raises_runtime_error(
        self, mock_old_version
    ):
        with pytest.raises(RuntimeError) as exc_info:
            import_vl_convert()

        assert "version" in str(exc_info.value).lower()
        assert "0.0.1" in str(exc_info.value)

    def test_import_pyarrow_interchange_old_version_raises_runtime_error(
        self, mock_old_version
    ):
        with pytest.raises(RuntimeError) as exc_info:
            import_pyarrow_interchange()

        assert "version" in str(exc_info.value).lower()
        assert "0.0.1" in str(exc_info.value)


class TestIntegrationWithDatasetsModule:
    def test_module_not_found_from_exceptions_matches_importers(self):
        from altair.datasets._exceptions import (
            module_not_found as datasets_module_not_found,
        )

        err1 = module_not_found_error("polars", ["polars"], "polars")
        err2 = datasets_module_not_found("polars", ["polars"], "polars")

        assert type(err1) is type(err2)
        assert err1.name == err2.name
        assert str(err1) == str(err2)

    def test_is_available_from_readimpl_matches_importers(self):
        from altair.datasets._readimpl import is_available as readimpl_is_available

        assert readimpl_is_available("json") is True
        assert readimpl_is_available("non_existent_package_xyz") is False

        assert readimpl_is_available("json") == is_available("json")
        assert readimpl_is_available("non_existent_package_xyz") == is_available(
            "non_existent_package_xyz"
        )

    def test_is_available_with_tuple_works_like_original(self):
        from altair.datasets._readimpl import is_available as readimpl_is_available

        assert readimpl_is_available(("pandas", "polars"), require_all=False) == is_available(
            ("pandas", "polars"), require_all=False
        )
        assert readimpl_is_available(["json", "os"]) == is_available(["json", "os"])


class TestIntegrationWithMimebundleSaveHtml:
    def test_validate_normalize_engine_vl_convert_missing_engine(self):
        from altair.utils.mimebundle import _validate_normalize_engine

        with mock.patch(
            "altair.utils.mimebundle.import_vl_convert",
            side_effect=ImportError("No module named 'vl_convert'"),
        ):
            with pytest.raises(ValueError) as exc_info:
                _validate_normalize_engine("vl-convert", "png")

            err_msg = str(exc_info.value)
            assert "vl-convert-python" in err_msg
            assert "pip install vl-convert-python" in err_msg
            assert "conda install -c conda-forge vl-convert-python" in err_msg

    def test_validate_normalize_engine_vl_convert_missing_format(self):
        from altair.utils.mimebundle import _validate_normalize_engine

        with mock.patch(
            "altair.utils.mimebundle.import_vl_convert",
            side_effect=ImportError("No module named 'vl_convert'"),
        ):
            with pytest.raises(ValueError) as exc_info:
                _validate_normalize_engine(None, "png")

            err_msg = str(exc_info.value)
            assert "png" in err_msg
            assert "vl-convert-python" in err_msg
            assert "pip install vl-convert-python" in err_msg

    def test_html_inline_vl_convert_missing(self):
        from altair.utils.html import spec_to_html

        vegalite_spec = {
            "$schema": "https://vega.github.io/schema/vega-lite/v6.json",
            "data": {"values": [{"a": "A", "b": 28}]},
            "mark": "bar",
            "encoding": {"x": {"field": "a"}, "y": {"field": "b"}},
        }

        expected_error = dependency_missing_error("vl-convert")

        with mock.patch(
            "altair.utils.html.import_vl_convert",
            side_effect=expected_error,
        ):
            with pytest.raises(ImportError) as exc_info:
                spec_to_html(
                    spec=vegalite_spec,
                    mode="vega-lite",
                    template="inline",
                    vega_version="6",
                    vegalite_version="6",
                    vegaembed_version="7",
                )

            err_msg = str(exc_info.value)
            assert "vl-convert" in err_msg
            assert "pip install" in err_msg
            assert "conda install" in err_msg


class TestIntegrationWithDataModule:
    def test_to_csv_dict_pandas_missing_error_structure(self):
        err = dependency_missing_error(
            "pandas", "pandas is required to convert a dict to a CSV string"
        )

        assert isinstance(err, ImportError)
        assert "pandas is required to convert a dict to a CSV string" in str(err)
        assert "pip install pandas" in str(err)
        assert "conda install -c conda-forge pandas" in str(err)


class TestVersionTooOldInMimebundleContext:
    def test_vl_convert_old_version_in_validate_normalize_engine(self):
        from altair.utils.mimebundle import _validate_normalize_engine

        old_error = RuntimeError("The vl-convert-python package must be version 1.6.0 or greater. Found version 0.0.1")

        with mock.patch(
            "altair.utils.mimebundle.import_vl_convert",
            side_effect=old_error,
        ):
            with pytest.raises(RuntimeError) as exc_info:
                _validate_normalize_engine("vl-convert", "png")

            assert "version" in str(exc_info.value).lower()
            assert "0.0.1" in str(exc_info.value)
