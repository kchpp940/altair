"""Tools for enabling and registering chart themes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal, get_args

from altair.utils.deprecation import deprecated_static_only
from altair.utils.plugin_registry import (
    Plugin,
    PluginRegistry,
    importlib_metadata_get,
)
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
    DEFAULT_THEME: Final = "default"

    entrypoint_err_messages: dict[str, str] = {
        "none": "The 'none' theme is not registered.",
    }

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
        if name is None:
            name = self.active
        return super().enable(name, **options)

    def get(self) -> partial[ThemeConfig] | Plugin[ThemeConfig] | None:
        """Return the currently active theme."""
        return super().get()

    def names(self) -> list[str]:
        """Return the names of the registered and entry points themes."""
        return super().names()

    def _validate_theme_name(self, name: str) -> None:
        """Validate that a theme name is registered or can be loaded."""
        if name not in self._plugins:
            available = importlib_metadata_get(self.entry_point_group)
            entry_point_names = [ep.name for ep in available]
            if name not in entry_point_names:
                all_names = sorted(set(self._plugins.keys()).union(entry_point_names))
                msg = (
                    f"Unknown theme {name!r}.\n"
                    f"Available themes: {all_names!r}\n"
                    f"Use @alt.theme.register to register a new theme."
                )
                raise ValueError(msg)

    def _enable(self, name: str, **options) -> None:
        self._validate_theme_name(name)
        super()._enable(name, **options)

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
