import altair as alt
from tools import update_init_file


def test_completeness_of__all__():
    relevant_attributes = update_init_file.relevant_attributes(alt.__dict__)

    assert alt.__all__ == relevant_attributes


_INTERNAL_APIS = {
    "altair.utils.save": [
        "_write_file_or_filename",
        "_set_inspect_format_argument",
        "_set_inspect_mode_argument",
        "_save_mimebundle_format",
    ],
    "altair.utils.core": [
        "_merge_theme_and_chart_spec",
    ],
}

_OLD_PUBLIC_NAMES = [
    "write_file_or_filename",
    "set_inspect_format_argument",
    "set_inspect_mode_argument",
    "save_mimebundle_format",
    "merge_theme_and_chart_spec",
]

_NON_EXISTENT_MODULES = [
    "_data_prep",
    "_chart_traversal",
]

_MODULE_PREFIXES = [
    "altair",
    "altair.utils",
    "altair.vegalite.v6",
]


def test_internal_functions_not_in_toplevel_namespace():
    for name in _OLD_PUBLIC_NAMES:
        assert not hasattr(alt, name), (
            f"Internal function {name!r} should not be exposed in altair top-level namespace"
        )
        assert name not in alt.__all__, (
            f"Internal function {name!r} should not be in altair.__all__"
        )


def test_internal_functions_not_in_utils_namespace():
    public_utils_attrs = {a for a in dir(alt.utils) if not a.startswith("_")}

    for name in _OLD_PUBLIC_NAMES:
        assert name not in public_utils_attrs, (
            f"Internal function {name!r} should not be exposed in altair.utils namespace"
        )
        if hasattr(alt.utils, "__all__"):
            assert name not in alt.utils.__all__, (
                f"Internal function {name!r} should not be in altair.utils.__all__"
            )


def test_internal_apis_follow_naming_convention():
    import importlib

    for module_path, func_names in _INTERNAL_APIS.items():
        mod = importlib.import_module(module_path)
        for func_name in func_names:
            assert func_name.startswith("_"), (
                f"Internal API {func_name!r} in {module_path} should start with underscore"
            )
            assert hasattr(mod, func_name), (
                f"Internal API {func_name!r} should exist in {module_path}"
            )


def test_no_underscore_prefixed_in_toplevel_all():
    for name in alt.__all__:
        assert not name.startswith("_"), (
            f"Internal name {name!r} should not be in altair.__all__"
        )


def test_save_module_internal_functions_not_exported():
    from altair.utils import save

    public_save_attrs = {a for a in dir(save) if not a.startswith("_")}

    internal_funcs = [
        "write_file_or_filename",
        "set_inspect_format_argument",
        "set_inspect_mode_argument",
        "save_mimebundle_format",
    ]
    for func in internal_funcs:
        assert func not in public_save_attrs, (
            f"Internal function {func!r} should not be accessible via altair.utils.save"
        )


def test_core_module_internal_functions_not_exported():
    from altair.utils import core

    public_core_attrs = {a for a in dir(core) if not a.startswith("_")}

    internal_funcs = [
        "merge_theme_and_chart_spec",
    ]
    for func in internal_funcs:
        assert func not in public_core_attrs, (
            f"Internal function {func!r} should not be accessible via altair.utils.core"
        )


def test_non_existent_modules_cannot_be_imported():
    import importlib

    for prefix in _MODULE_PREFIXES:
        for mod_name in _NON_EXISTENT_MODULES:
            full_path = f"{prefix}.{mod_name}"
            try:
                importlib.import_module(full_path)
                assert False, f"Non-existent module {full_path!r} should not be importable"
            except ModuleNotFoundError:
                pass
