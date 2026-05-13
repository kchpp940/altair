import io
import sys
from unittest.mock import MagicMock, patch

import pytest

from altair.utils._diagnostic import (
    OPTIONAL_DEPS,
    _check_export_abilities,
    _check_vegafusion,
    _check_vl_convert,
    _format_dependency_status,
    _format_dict,
    _get_altair_version,
    _get_dependency_version,
    _get_python_version,
    diagnostic_info,
    format_diagnostic_info,
    print_diagnostic_info,
)
from tests import skip_requires_vl_convert


class TestGetPythonVersion:
    def test_returns_valid_version_string(self) -> None:
        version = _get_python_version()
        assert isinstance(version, str)
        assert len(version.split(".")) == 3
        major, minor, micro = version.split(".")
        assert major.isdigit()
        assert minor.isdigit()
        assert micro.isdigit()


class TestGetAltairVersion:
    @patch("altair.utils._diagnostic.importlib_version")
    def test_returns_version_when_installed(
        self, mock_importlib_version: MagicMock
    ) -> None:
        mock_importlib_version.return_value = "6.0.0"
        version = _get_altair_version()
        assert version == "6.0.0"

    @patch("altair.utils._diagnostic.importlib_version")
    def test_returns_development_version_when_not_installed(
        self, mock_importlib_version: MagicMock
    ) -> None:
        from importlib.metadata import PackageNotFoundError

        mock_importlib_version.side_effect = PackageNotFoundError
        version = _get_altair_version()
        assert version == "unknown (development version)"


class TestGetDependencyVersion:
    @patch("altair.utils._diagnostic.importlib_version")
    def test_returns_version_and_true_when_installed(
        self, mock_importlib_version: MagicMock
    ) -> None:
        mock_importlib_version.return_value = "2.0.0"
        version, installed = _get_dependency_version("some-package")
        assert version == "2.0.0"
        assert installed is True

    @patch("altair.utils._diagnostic.importlib_version")
    def test_returns_not_installed_and_false_when_not_installed(
        self, mock_importlib_version: MagicMock
    ) -> None:
        from importlib.metadata import PackageNotFoundError

        mock_importlib_version.side_effect = PackageNotFoundError
        version, installed = _get_dependency_version("non-existent-package")
        assert version == "not installed"
        assert installed is False


class TestCheckExportAbilities:
    def test_vl_convert_available(self) -> None:
        abilities = _check_export_abilities(True)
        assert abilities["json"] is True
        assert abilities["html"] is True
        assert abilities["png"] is True
        assert abilities["svg"] is True
        assert abilities["pdf"] is True
        assert abilities["vega"] is True

    def test_vl_convert_unavailable(self) -> None:
        abilities = _check_export_abilities(False)
        assert abilities["json"] is True
        assert abilities["html"] is True
        assert abilities["png"] is False
        assert abilities["svg"] is False
        assert abilities["pdf"] is False
        assert abilities["vega"] is False


class TestCheckVlConvert:
    @patch("altair.utils._diagnostic.importlib_version")
    @patch("altair.utils._importers.import_vl_convert")
    def test_available(
        self, mock_import_vl_convert: MagicMock, mock_importlib_version: MagicMock
    ) -> None:
        mock_importlib_version.return_value = "1.9.0"
        result = _check_vl_convert()
        assert result["available"] is True
        assert result["version"] == "1.9.0"
        assert result["meets_minimum"] is True
        assert "error" not in result

    @patch("altair.utils._diagnostic.importlib_version")
    @patch("altair.utils._importers.import_vl_convert")
    def test_unavailable_import_error(
        self, mock_import_vl_convert: MagicMock, mock_importlib_version: MagicMock
    ) -> None:
        mock_import_vl_convert.side_effect = ImportError
        result = _check_vl_convert()
        assert result["available"] is False
        assert result["version"] == "not installed"
        assert result["meets_minimum"] is False
        assert "error" not in result

    @patch("altair.utils._diagnostic.importlib_version")
    @patch("altair.utils._importers.import_vl_convert")
    def test_unavailable_runtime_error(
        self, mock_import_vl_convert: MagicMock, mock_importlib_version: MagicMock
    ) -> None:
        mock_import_vl_convert.side_effect = RuntimeError("version too old")
        result = _check_vl_convert()
        assert result["available"] is False
        assert result["version"] == "unknown"
        assert result["meets_minimum"] is False
        assert result["error"] == "version too old"


class TestCheckVegafusion:
    @patch("altair.utils._diagnostic.importlib_version")
    @patch("altair.utils._importers.import_vegafusion")
    def test_available(
        self, mock_import_vegafusion: MagicMock, mock_importlib_version: MagicMock
    ) -> None:
        mock_importlib_version.return_value = "2.0.3"
        result = _check_vegafusion()
        assert result["available"] is True
        assert result["version"] == "2.0.3"
        assert result["meets_minimum"] is True
        assert "error" not in result

    @patch("altair.utils._diagnostic.importlib_version")
    @patch("altair.utils._importers.import_vegafusion")
    def test_unavailable_import_error(
        self, mock_import_vegafusion: MagicMock, mock_importlib_version: MagicMock
    ) -> None:
        mock_import_vegafusion.side_effect = ImportError
        result = _check_vegafusion()
        assert result["available"] is False
        assert result["version"] == "not installed"
        assert result["meets_minimum"] is False
        assert "error" not in result

    @patch("altair.utils._diagnostic.importlib_version")
    @patch("altair.utils._importers.import_vegafusion")
    def test_unavailable_runtime_error(
        self, mock_import_vegafusion: MagicMock, mock_importlib_version: MagicMock
    ) -> None:
        mock_import_vegafusion.side_effect = RuntimeError("version too old")
        result = _check_vegafusion()
        assert result["available"] is False
        assert result["version"] == "unknown"
        assert result["meets_minimum"] is False
        assert result["error"] == "version too old"


class TestFormatDict:
    def test_simple_dict(self) -> None:
        d = {"key1": "value1", "key2": 123}
        result = _format_dict(d)
        assert "key1: value1" in result
        assert "key2: 123" in result

    def test_nested_dict(self) -> None:
        d = {"outer": {"inner": "value"}}
        result = _format_dict(d)
        assert "outer:" in result
        assert "  inner: value" in result

    def test_boolean_values(self) -> None:
        d = {"yes": True, "no": False}
        result = _format_dict(d)
        assert "yes: ✓" in result
        assert "no: ✗" in result


class TestFormatDependencyStatus:
    def test_installed_with_min_version(self) -> None:
        dep_info = {
            "is_installed": True,
            "installed_version": "2.0.0",
            "minimum_required": "v1.0.0",
            "description": "test dep",
        }
        result = _format_dependency_status("test", dep_info)
        assert "✓ 满足最低版本要求" in result
        assert "test dep" in result

    def test_installed_version_too_old(self) -> None:
        dep_info = {
            "is_installed": True,
            "installed_version": "0.5.0",
            "minimum_required": "v1.0.0",
            "description": "test dep",
        }
        result = _format_dependency_status("test", dep_info)
        assert "! 版本过低" in result

    def test_installed_without_min_version(self) -> None:
        dep_info = {
            "is_installed": True,
            "installed_version": "2.0.0",
            "minimum_required": "N/A",
            "description": "test dep",
        }
        result = _format_dependency_status("test", dep_info)
        assert "版本: 2.0.0" in result

    def test_not_installed(self) -> None:
        dep_info = {
            "is_installed": False,
            "installed_version": "not installed",
            "minimum_required": "v1.0.0",
            "description": "test dep",
        }
        result = _format_dependency_status("test", dep_info)
        assert "未安装" in result


class TestDiagnosticInfo:
    def test_returns_dict_with_expected_structure(self) -> None:
        info = diagnostic_info()

        assert isinstance(info, dict)
        assert "system" in info
        assert "altair" in info
        assert "plugins" in info
        assert "dependencies" in info
        assert "vl_convert" in info
        assert "vegafusion" in info
        assert "export_abilities" in info

    def test_system_information(self) -> None:
        info = diagnostic_info()
        system = info["system"]

        assert "python_version" in system
        assert "platform" in system
        assert "platform_system" in system
        assert isinstance(system["python_version"], str)
        assert isinstance(system["platform"], str)
        assert isinstance(system["platform_system"], str)

    def test_altair_information(self) -> None:
        info = diagnostic_info()
        altair_info = info["altair"]

        assert "version" in altair_info
        assert "vega_version" in altair_info
        assert "vegalite_version" in altair_info
        assert "vegaembed_version" in altair_info
        assert isinstance(altair_info["version"], str)
        assert isinstance(altair_info["vega_version"], str)
        assert isinstance(altair_info["vegalite_version"], str)
        assert isinstance(altair_info["vegaembed_version"], str)

    def test_plugins_information(self) -> None:
        info = diagnostic_info()
        plugins = info["plugins"]

        assert "active_renderer" in plugins
        assert "active_data_transformer" in plugins
        assert "active_theme" in plugins
        assert isinstance(plugins["active_renderer"], str)
        assert isinstance(plugins["active_data_transformer"], str)
        assert isinstance(plugins["active_theme"], str)

    def test_optional_dependencies_present(self) -> None:
        info = diagnostic_info()
        deps = info["dependencies"]

        for dep_name in OPTIONAL_DEPS:
            assert dep_name in deps
            assert "installed_version" in deps[dep_name]
            assert "minimum_required" in deps[dep_name]
            assert "is_installed" in deps[dep_name]
            assert "description" in deps[dep_name]

    def test_export_abilities_structure(self) -> None:
        info = diagnostic_info()
        abilities = info["export_abilities"]

        assert set(abilities.keys()) == {"json", "html", "png", "svg", "pdf", "vega"}
        for fmt in abilities:
            assert isinstance(abilities[fmt], bool)

    @skip_requires_vl_convert
    def test_vl_convert_available_when_installed(self) -> None:
        info = diagnostic_info()
        assert info["vl_convert"]["available"] is True
        assert info["export_abilities"]["png"] is True
        assert info["export_abilities"]["svg"] is True
        assert info["export_abilities"]["pdf"] is True


class TestFormatDiagnosticInfo:
    def test_returns_string(self) -> None:
        info = diagnostic_info()
        formatted = format_diagnostic_info(info)
        assert isinstance(formatted, str)

    def test_contains_all_sections(self) -> None:
        info = diagnostic_info()
        formatted = format_diagnostic_info(info)

        assert "Altair 环境诊断信息" in formatted
        assert "系统信息:" in formatted
        assert "Altair 版本信息:" in formatted
        assert "当前启用的插件:" in formatted
        assert "可选依赖状态:" in formatted
        assert "导出功能可用性:" in formatted
        assert "vl-convert 状态:" in formatted
        assert "vegafusion 状态:" in formatted

    def test_contains_python_version(self) -> None:
        info = diagnostic_info()
        formatted = format_diagnostic_info(info)
        assert f"python_version: {info['system']['python_version']}" in formatted

    def test_contains_plugin_information(self) -> None:
        info = diagnostic_info()
        formatted = format_diagnostic_info(info)

        assert info["plugins"]["active_renderer"] in formatted
        assert info["plugins"]["active_data_transformer"] in formatted
        assert info["plugins"]["active_theme"] in formatted

    def test_shows_export_status_correctly(self) -> None:
        info = diagnostic_info()
        formatted = format_diagnostic_info(info)

        for fmt, available in info["export_abilities"].items():
            if available:
                assert f"{fmt}: ✓ 可用" in formatted
            else:
                assert f"{fmt}: ✗ 不可用" in formatted
                assert "(需要 vl-convert-python)" in formatted


class TestPrintDiagnosticInfo:
    def test_prints_to_stdout(self) -> None:
        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            print_diagnostic_info()
        finally:
            sys.stdout = original_stdout

        output = captured_output.getvalue()
        assert "Altair 环境诊断信息" in output
        assert "系统信息:" in output
        assert "Altair 版本信息:" in output


class TestVlConvertIntegration:
    @pytest.fixture
    def mock_vl_convert_available(self) -> MagicMock:
        with patch("altair.utils._diagnostic._check_vl_convert") as mock:
            mock.return_value = {
                "available": True,
                "version": "1.9.0",
                "meets_minimum": True,
            }
            yield mock

    @pytest.fixture
    def mock_vl_convert_unavailable(self) -> MagicMock:
        with patch("altair.utils._diagnostic._check_vl_convert") as mock:
            mock.return_value = {
                "available": False,
                "version": "not installed",
                "meets_minimum": False,
            }
            yield mock

    def test_export_abilities_when_vl_convert_available(
        self, mock_vl_convert_available: MagicMock
    ) -> None:
        info = diagnostic_info()
        abilities = info["export_abilities"]

        assert abilities["json"] is True
        assert abilities["html"] is True
        assert abilities["png"] is True
        assert abilities["svg"] is True
        assert abilities["pdf"] is True
        assert abilities["vega"] is True

    def test_export_abilities_when_vl_convert_unavailable(
        self, mock_vl_convert_unavailable: MagicMock
    ) -> None:
        info = diagnostic_info()
        abilities = info["export_abilities"]

        assert abilities["json"] is True
        assert abilities["html"] is True
        assert abilities["png"] is False
        assert abilities["svg"] is False
        assert abilities["pdf"] is False
        assert abilities["vega"] is False

    def test_formatted_output_shows_export_unavailable(
        self, mock_vl_convert_unavailable: MagicMock
    ) -> None:
        info = diagnostic_info()
        formatted = format_diagnostic_info(info)

        assert "png: ✗ 不可用" in formatted
        assert "svg: ✗ 不可用" in formatted
        assert "pdf: ✗ 不可用" in formatted
        assert "vega: ✗ 不可用" in formatted
        assert "(需要 vl-convert-python)" in formatted


class TestOptionalDeps:
    def test_all_deps_are_tracked(self) -> None:
        expected_deps = {
            "vl-convert-python",
            "vegafusion",
            "pandas",
            "numpy",
            "pyarrow",
        }
        assert set(OPTIONAL_DEPS.keys()) == expected_deps

    def test_each_dep_has_description(self) -> None:
        for _dep_name, description in OPTIONAL_DEPS.items():
            assert isinstance(description, str)
            assert len(description) > 0


class TestDiagnosticCLI:
    def test_main_returns_zero(self) -> None:
        from altair.utils.diagnostic.__main__ import main

        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            exit_code = main()
        finally:
            sys.stdout = original_stdout

        assert exit_code == 0

    def test_main_output_contains_key_sections(self) -> None:
        from altair.utils.diagnostic.__main__ import main

        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            main()
        finally:
            sys.stdout = original_stdout

        output = captured_output.getvalue()

        assert "Altair 环境诊断信息" in output
        assert "系统信息:" in output
        assert "python_version" in output
        assert "Altair 版本信息:" in output
        assert "当前启用的插件:" in output
        assert "active_renderer" in output
        assert "active_data_transformer" in output
        assert "active_theme" in output
        assert "vl-convert 状态:" in output
        assert "导出功能可用性:" in output

    def test_main_output_contains_renderer(self) -> None:
        from altair import renderers
        from altair.utils.diagnostic.__main__ import main

        current_renderer = renderers.active

        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            main()
        finally:
            sys.stdout = original_stdout

        output = captured_output.getvalue()
        assert current_renderer in output

    def test_main_output_contains_data_transformer(self) -> None:
        from altair import data_transformers
        from altair.utils.diagnostic.__main__ import main

        current_transformer = data_transformers.active

        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            main()
        finally:
            sys.stdout = original_stdout

        output = captured_output.getvalue()
        assert current_transformer in output

    def test_main_output_contains_theme(self) -> None:
        from altair import theme
        from altair.utils.diagnostic.__main__ import main

        current_theme = theme.active

        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            main()
        finally:
            sys.stdout = original_stdout

        output = captured_output.getvalue()
        assert current_theme in output

    def test_main_output_contains_export_capabilities(self) -> None:
        from altair.utils.diagnostic.__main__ import main

        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            main()
        finally:
            sys.stdout = original_stdout

        output = captured_output.getvalue()

        assert "json:" in output
        assert "html:" in output
        assert "png:" in output
        assert "svg:" in output
        assert "pdf:" in output
        assert "vega:" in output

    def test_main_output_contains_python_version(self) -> None:
        from altair.utils.diagnostic.__main__ import main

        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            main()
        finally:
            sys.stdout = original_stdout

        output = captured_output.getvalue()

        import sys as _sys

        python_version = f"{_sys.version_info.major}.{_sys.version_info.minor}.{_sys.version_info.micro}"
        assert python_version in output

    def test_main_output_contains_altair_version(self) -> None:
        from altair.utils.diagnostic.__main__ import main

        captured_output = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = captured_output
        try:
            main()
        finally:
            sys.stdout = original_stdout

        output = captured_output.getvalue()

        info = diagnostic_info()
        assert info["altair"]["version"] in output
