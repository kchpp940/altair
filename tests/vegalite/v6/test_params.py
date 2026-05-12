"""Tests for variable parameters and selection parameters."""

import re
import warnings

import pandas as pd
import pytest

import altair.vegalite.v6 as alt
from altair.utils.deprecation import AltairDeprecationWarning


def test_variable_param():
    data = pd.DataFrame([{"a": "A", "b": 28}])

    rad_slider = alt.binding_range(min=0, max=20, step=1)
    rad_var = alt.param(bind=rad_slider, value=0, name="paramName")

    c = (
        alt.Chart(data)
        .mark_bar(cornerRadius=rad_var)
        .encode(
            x="a:N",
            y="b:Q",
        )
        .add_params(rad_var)
    )

    dct = c.to_dict()

    mark_dict = {"type": "bar", "cornerRadius": {"expr": "paramName"}}
    param_list = [
        {
            "name": "paramName",
            "bind": {"input": "range", "max": 20, "min": 0, "step": 1},
            "value": 0,
        }
    ]

    assert dct["mark"] == mark_dict
    assert dct["params"] == param_list


def test_param_expr():
    height_var = alt.param(name="height")
    inner_var = height_var / 2
    tick_var = (3 * height_var) / 4

    height_str = height_var._to_expr()
    inner_str = inner_var._to_expr()
    tick_str = tick_var._to_expr()

    assert height_str == "height"
    assert inner_str == "(height / 2)"
    assert tick_str == "((3 * height) / 4)"

    data = pd.DataFrame({"r1": [310, 0], "r2": [270, 0], "r3": [125, 225]})

    c1 = alt.Chart(data).mark_bar(size=height_var).encode(x="r1")

    c2 = alt.Chart(data).mark_bar(size=inner_var).encode(x="r2")

    c3 = alt.Chart(data).mark_tick(size=tick_var).encode(x="r3")

    c = (c1 + c2 + c3).add_params(height_var)

    dct = c.to_dict()
    expr_set = {d["mark"]["size"]["expr"] for d in dct["layer"]}

    assert "height" in expr_set
    assert "(height / 2)" in expr_set
    assert "((3 * height) / 4)" in expr_set


def test_selection_deprecation():
    # We use the `warnings.catch_warnings` context so pytest will also report deprecation warnings
    with warnings.catch_warnings():
        warnings.simplefilter("error")

        # new syntax
        alt.selection_point()
        alt.selection_interval()

        # this v4 syntax is deprecated
        with pytest.warns(AltairDeprecationWarning):
            alt.selection_single()
        with pytest.warns(AltairDeprecationWarning):
            alt.selection_multi()

        # new syntax
        brush = alt.selection_interval()
        c = alt.Chart().mark_point()
        c.add_params(brush)

        # this v4 syntax is deprecated
        brush = alt.selection_interval()
        c = alt.Chart().mark_point()
        with pytest.warns(AltairDeprecationWarning):
            c.add_selection(brush)


def test_parameter_naming():
    # test explicit naming
    prm = alt.param(name="some_name")
    assert prm.param.name == "some_name"

    # test automatic naming which now uses hash-based naming
    prm0, prm1, prm2 = (alt.param() for _ in range(3))

    # Check that all parameters have hash-based names (16 character hex)
    res = re.match(r"param_([0-9a-f]{16})", prm0.param.name)
    assert res, f"Expected hash-based name, got: {prm0.param.name}"

    # With hash-based naming, identical specifications get the same name
    assert prm0.param.name == prm1.param.name == prm2.param.name, (
        "Identical parameters should have same hash-based name"
    )


def test_selection_expression():
    from altair.expr.core import Expression

    data = pd.DataFrame([{"a": "A", "b": 28}])

    sel = alt.selection_point(fields=["b"])
    se = sel.b | 300

    assert isinstance(se, alt.SelectionExpression)
    assert isinstance(se.expr, Expression)

    c = (
        alt.Chart(data)
        .mark_point()
        .encode(
            x="a:N",
            y="b:Q",
            size=alt.value(se),
        )
        .add_params(sel)
    )

    dct = c.to_dict()
    expr_str = str(se.expr)

    assert dct["encoding"]["size"]["value"]["expr"] == expr_str


def test_selection_condition():
    sel = alt.selection_point(empty=False)

    c = (
        alt.Chart()
        .mark_point()
        .encode(size=alt.condition(sel, alt.value(100), alt.value(10)))
        .add_params(sel)
    )

    dct = c.to_dict()

    param_name = sel.param.name

    cond = dct["encoding"]["size"]["condition"]

    assert cond["value"] == 100
    assert cond["param"] == param_name

    # The else condition
    assert dct["encoding"]["size"]["value"] == 10


def test_selection_interval_value_typing() -> None:
    """Ensure each encoding restricts types independently."""
    import datetime as dt

    w_date = dt.date(2005, 1, 1), dt.date(2009, 1, 1)
    w_float = (0, 999)
    w_date_datetime = dt.date(2005, 1, 1), alt.DateTime(year=2009)
    w_str = ["0", "500"]

    a = alt.selection_interval(encodings=["x"], value={"x": w_date}).to_dict()
    b = alt.selection_interval(encodings=["y"], value={"y": w_float}).to_dict()
    c = alt.selection_interval(encodings=["x"], value={"x": w_date_datetime}).to_dict()
    d = alt.selection_interval(encodings=["text"], value={"text": w_str}).to_dict()

    a_b = alt.selection_interval(
        encodings=["x", "y"], value={"x": w_date, "y": w_float}
    ).to_dict()
    a_c = alt.selection_interval(
        encodings=["x", "y"], value={"x": w_date, "y": w_date_datetime}
    ).to_dict()
    b_c_d = alt.selection_interval(
        encodings=["x", "y", "text"],
        value={"x": w_date_datetime, "y": w_float, "text": w_str},
    ).to_dict()

    assert a
    assert b
    assert c
    assert d
    assert a_b
    assert a_c
    assert b_c_d


def test_creation_views_params_layered_repeat_chart():
    import altair as alt
    from altair.datasets import data

    source = alt.UrlData(data.flights_2k.url, format={"parse": {"date": "date"}})

    brush = alt.selection_interval(encodings=["x"])

    # Define the base chart, with the common parts of the
    # background and highlights
    base = (
        alt.Chart(width=160, height=130)
        .mark_bar()
        .encode(x=alt.X(alt.repeat("column")).bin(maxbins=20), y="count()")
    )

    # gray background with selection
    background = base.encode(color=alt.value("#ddd")).add_params(brush)

    # blue highlights on the transformed data
    highlight = base.transform_filter(brush)

    # layer the two charts & repeat
    c = (
        alt.layer(background, highlight, data=source)
        .transform_calculate("time", "hours(datum.date)")
        .repeat(column=["distance", "delay", "time"])
    )

    dct = c.to_dict()
    assert "child__column_distance_view_" in dct["params"][0]["views"][0]


def test_parameter_deduplication():
    """Test that hash-based parameters are deduplicated to avoid duplicate signal names."""
    # Test with hash-based naming - these should be deduplicated
    param1 = alt.param()  # Will get hash-based name
    param2 = alt.param()  # Will get same hash-based name

    chart = alt.Chart().mark_point().add_params(param1, param2)

    # Check that only one parameter was added
    assert len(chart.params) == 1
    assert param1.name == param2.name  # Should have same hash-based name
    assert chart.params[0].name == param1.name

    # Test that the spec doesn't have duplicate parameter names
    spec = chart.to_dict()
    param_names = [p["name"] for p in spec["params"]]
    assert len(param_names) == len(set(param_names)), (
        "Duplicate parameter names found in spec"
    )


def test_explicitly_named_parameters_error():
    """Test that explicitly named parameters with duplicate names raise an error."""
    # Create two parameters with explicit names - this should raise an error
    param1 = alt.param(name="my_param_1")
    param2 = alt.param(name="my_param_1")

    # Create a chart and add both parameters - should raise an error
    with pytest.raises(
        ValueError, match="Duplicate explicit parameter name: my_param_1"
    ):
        alt.Chart().mark_point().add_params(param1, param2)


def test_identical_hash_based_parameters_deduplication():
    """Test that identical parameters with hash-based names are deduplicated."""
    from altair.datasets import data

    cars = data.cars.url
    param_opacity = alt.param(value=1)
    param_size = alt.param(value=1)

    # Create chart with same parameter added twice
    chart = (
        alt.Chart(cars)
        .mark_circle(opacity=param_opacity, size=param_size)
        .encode(x="Horsepower:Q", y="Miles_per_Gallon:Q", color="Origin:N")
        .add_params(param_opacity, param_size)
    )

    # Check that only one parameter was added
    assert len(chart.params) == 1

    # Get the spec and verify it has only one parameter
    spec = chart.to_dict()
    assert len(spec["params"]) == 1

    # Verify the parameter name is hash-based
    param_name = spec["params"][0]["name"]
    assert param_name.startswith("param_")
    assert len(param_name) == 22  # "param_" + 16 hex chars

    # Verify both opacity and size reference the same parameter
    assert spec["mark"]["opacity"]["expr"] == param_name
    assert spec["mark"]["size"]["expr"] == param_name


def test_interactive_name_respected():
    import altair as alt
    from altair.datasets import data

    cars = data.cars.url

    chart = (
        alt.Chart(cars)
        .mark_point()
        .encode(x="Horsepower:Q", y="Miles_per_Gallon:Q")
        .interactive(name="MY_CHART")
    )

    # Suppress warning since this deduplication is intentional (same chart concatenated)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        spec = (chart & chart).to_dict()
    # There should be a single parameter with the name 'MY_CHART'
    param_names = [p["name"] for p in spec["params"]]
    assert param_names == ["MY_CHART"], f"Expected ['MY_CHART'], got {param_names}"

    # Check that the parameter has the correct view IDs
    # The view IDs should be deterministic and consistent across OS/chart types
    param = spec["params"][0]
    assert "views" in param, "Parameter should have 'views' field"
    view_ids = param["views"]
    assert len(view_ids) == 2, f"Expected 2 view IDs, got {len(view_ids)}"

    # The view IDs should follow the pattern: view_<hash>_<position>
    # where <hash> is the same for both charts (they're identical)
    # and <position> is 0 and 1 for the two concatenated charts
    assert view_ids[0].endswith("_0"), (
        f"First view ID should end with '_0', got {view_ids[0]}"
    )
    assert view_ids[1].endswith("_1"), (
        f"Second view ID should end with '_1', got {view_ids[1]}"
    )

    # Both view IDs should have the same base hash name
    base_name_0 = view_ids[0].rsplit("_", 1)[0]
    base_name_1 = view_ids[1].rsplit("_", 1)[0]
    assert base_name_0 == base_name_1, (
        f"View IDs should have same base name: {base_name_0} vs {base_name_1}"
    )

    # The base name should start with 'view_' and contain a hex hash
    assert base_name_0.startswith("view_"), (
        f"Base name should start with 'view_', got {base_name_0}"
    )
    hash_part = base_name_0[5:]  # Remove 'view_' prefix
    assert len(hash_part) == 16, (
        f"Hash part should be 16 characters, got {len(hash_part)}: {hash_part}"
    )
    assert all(c in "0123456789abcdef" for c in hash_part), (
        f"Hash part should be hex, got {hash_part}"
    )

    # For this specific chart configuration, we expect a consistent hash
    # This ensures the hash is deterministic across different runs/OS
    # Note: The hash includes the data URL, ensuring charts with different data sources
    # get different hashes (fix for issue #3981)
    expected_base_name = "view_8d6d510abc951f94"
    assert base_name_0 == expected_base_name, (
        f"Expected base name {expected_base_name}, got {base_name_0}"
    )


def test_vconcat_different_data_unique_names():
    # This tests that charts with the same spec but different data
    # get unique view names (issue #3981)
    df_peak = pd.DataFrame(
        {"site": [1, 2, 3, 4, 5], "escape": [0.1, 0.9, 0.1, 0.2, 0.1]}
    )
    df_valley = pd.DataFrame(
        {"site": [1, 2, 3, 4, 5], "escape": [0.9, 0.1, 0.9, 0.8, 0.9]}
    )

    selection = alt.selection_point(fields=["site"], on="mouseover", empty=False)

    def make_layered_chart(df, title):
        base = alt.Chart(df).encode(
            x="site:O",
            y=alt.Y("escape:Q", scale=alt.Scale(domain=[0, 1])),
        )
        lines = base.mark_line(size=1)
        points = base.encode(
            size=alt.condition(selection, alt.value(80), alt.value(30)),
        ).mark_circle(filled=True)
        return (lines + points).add_params(selection)

    chart = alt.vconcat(
        make_layered_chart(df_peak, "Peak at site 2"),
        make_layered_chart(df_valley, "Valley at site 2"),
    )

    spec = chart.to_dict()

    # Check that layers in different vconcat rows have different names
    vconcat_charts = spec["vconcat"]
    line_names = []
    for row in vconcat_charts:
        layers = row["layer"]
        line_layer = layers[0]
        if "name" in line_layer:
            line_names.append(line_layer["name"])

    if len(line_names) >= 2:
        assert line_names[0] != line_names[1], (
            f"Layers should have unique names when data differs, "
            f"but both got name: {line_names[0]}"
        )


def test_layerchart_in_concat_param_views():
    """Test that LayerCharts in vconcat/hconcat get correct param views."""
    data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
    selection = alt.selection_point(fields=["x"], name="my_sel")

    base = alt.Chart(data).encode(x="x", y="y")
    layer_a = (base.mark_point().add_params(selection)) + (base.mark_line())
    layer_b = (base.mark_bar(color="red").add_params(selection)) + (base.mark_area(color="blue"))

    # Test vconcat
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        vconcat_spec = (layer_a & layer_b).to_dict()

    param_views = vconcat_spec["params"][0]["views"]
    assert len(param_views) == 2, f"Expected 2 views, got {len(param_views)}: {param_views}"
    assert param_views[0].endswith("_0"), f"First view should end with _0, got {param_views[0]}"
    assert param_views[1].endswith("_1"), f"Second view should end with _1, got {param_views[1]}"
    assert len(set(param_views)) == 2, "All views should be unique"

    # Test hconcat
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        hconcat_spec = (layer_a | layer_b).to_dict()

    param_views = hconcat_spec["params"][0]["views"]
    assert len(param_views) == 2, f"Expected 2 views, got {len(param_views)}: {param_views}"
    assert len(set(param_views)) == 2, "All views should be unique"


def test_single_layerchart_one_view():
    """Test that a single LayerChart still only produces one view."""
    data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
    selection = alt.selection_point(fields=["x"], name="my_sel")

    base = alt.Chart(data).encode(x="x", y="y")
    layer1 = base.mark_point().add_params(selection)
    layer2 = base.mark_line().transform_filter(selection)
    layered = layer1 + layer2

    spec = layered.to_dict()
    param_views = spec["params"][0]["views"]
    assert len(param_views) == 1, f"Expected 1 view for single LayerChart, got {len(param_views)}"


def test_layerchart_explicit_name_not_overwritten():
    """Test that explicit layer names are not overwritten in concat (matching Chart behavior).
    
    This matches the behavior of regular Charts: if the user explicitly sets a name,
    Altair preserves it as-is without appending position suffixes. The user is responsible
    for ensuring names are unique if needed.
    """
    data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
    selection = alt.selection_point(fields=["x"], name="my_sel")

    base = alt.Chart(data).encode(x="x", y="y")
    # Explicit name should be set on the Chart, not on the mark
    layer1 = alt.Chart(data, name="my_explicit_layer").encode(x="x", y="y").mark_point().add_params(selection)
    layer2 = base.mark_line()
    layered = layer1 + layer2

    # In concat, explicit names should be preserved exactly (not modified)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        spec = (layered & layered).to_dict()

    # Check that explicit names are preserved exactly (not modified with suffix)
    vconcat_layers = spec["vconcat"]
    for row in vconcat_layers:
        first_layer_name = row["layer"][0].get("name", "")
        assert first_layer_name == "my_explicit_layer", (
            f"Explicit name should be preserved exactly, got: {first_layer_name}"
        )

    # Param views should only contain one entry (since both have the same explicit name)
    param_views = spec["params"][0]["views"]
    assert param_views == ["my_explicit_layer"], (
        f"Param views should be ['my_explicit_layer'], got: {param_views}"
    )


def test_layerchart_explicit_name_view_prefix_not_overwritten():
    """Test that explicit names starting with 'view_' are not mistakenly treated as auto-generated.
    
    The auto-generated name pattern is 'view_<16hex>_<num>', so explicit names like
    'view_custom' should not be overwritten. This test ensures the regex pattern is precise.
    """
    data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
    selection = alt.selection_point(fields=["x"], name="my_sel")

    base = alt.Chart(data).encode(x="x", y="y")
    # Explicit name starting with 'view_' but not matching the auto-generated pattern
    layer1 = alt.Chart(data, name="view_custom").encode(x="x", y="y").mark_point().add_params(selection)
    layer2 = base.mark_line()
    layered = layer1 + layer2

    # In concat, explicit names starting with 'view_' should still be preserved
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        spec = (layered & layered).to_dict()

    # Check that 'view_custom' is preserved exactly (not modified with suffix)
    vconcat_layers = spec["vconcat"]
    for row in vconcat_layers:
        first_layer_name = row["layer"][0].get("name", "")
        assert first_layer_name == "view_custom", (
            f"Explicit name 'view_custom' should be preserved exactly, got: {first_layer_name}"
        )

    # Param views should only contain one entry (since both have the same explicit name)
    param_views = spec["params"][0]["views"]
    assert param_views == ["view_custom"], (
        f"Param views should be ['view_custom'], got: {param_views}"
    )


def test_layerchart_explicit_name_matching_auto_pattern_not_overwritten():
    """Test that explicit names matching the auto-generated pattern are not overwritten.
    
    Even if a user explicitly sets a name like 'view_1234567890123456_0' (which matches
    the auto-generated pattern), it should NOT be overwritten because:
    1. The user explicitly set it
    2. The base name (without _0 suffix) won't match the current content hash
       (since the user couldn't have known the exact hash in advance)
    
    This proves the content-hash verification prevents false positives.
    """
    data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
    selection = alt.selection_point(fields=["x"], name="my_sel")

    base = alt.Chart(data).encode(x="x", y="y")
    # Explicit name that matches the auto-generated pattern but won't match the content hash
    # (user couldn't have known the exact hash in advance)
    explicit_pattern_name = "view_1234567890123456_0"
    layer1 = alt.Chart(
        data, name=explicit_pattern_name
    ).encode(x="x", y="y").mark_point().add_params(selection)
    layer2 = base.mark_line()
    layered = layer1 + layer2

    # In concat, explicit names matching the pattern should still be preserved
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        spec = (layered & layered).to_dict()

    # Check that the explicit name is preserved exactly (not modified with suffix)
    vconcat_layers = spec["vconcat"]
    for row in vconcat_layers:
        first_layer_name = row["layer"][0].get("name", "")
        assert first_layer_name == explicit_pattern_name, (
            f"Explicit name '{explicit_pattern_name}' should be preserved exactly, got: {first_layer_name}"
        )

    # Param views should only contain one entry (since both have the same explicit name)
    param_views = spec["params"][0]["views"]
    assert param_views == [explicit_pattern_name], (
        f"Param views should be ['{explicit_pattern_name}'], got: {param_views}"
    )


def test_layerchart_in_concat_views_deduplicated():
    """Test that param views are properly deduplicated when LayerCharts are in concat."""
    data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
    selection = alt.selection_point(fields=["x"], name="my_sel")

    base = alt.Chart(data).encode(x="x", y="y")
    layer_a = (base.mark_point().add_params(selection)) + (base.mark_line())
    layer_b = (base.mark_bar(color="red").add_params(selection)) + (base.mark_area(color="blue"))

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        spec = (layer_a & layer_b).to_dict()

    param_views = spec["params"][0]["views"]
    assert len(param_views) == len(set(param_views)), (
        f"No duplicate views allowed, got: {param_views}"
    )


def test_facetchart_still_works():
    """Test that FacetChart logic is not broken by LayerChart changes."""
    data = pd.DataFrame({
        "x": [1, 2, 3, 1, 2, 3],
        "y": [4, 5, 6, 7, 8, 9],
        "category": ["A", "A", "A", "B", "B", "B"]
    })
    selection = alt.selection_point(fields=["x"], name="my_sel")

    base = alt.Chart(data).encode(x="x", y="y")
    chart = base.mark_point().add_params(selection).facet(row="category")

    spec = chart.to_dict()
    assert "params" in spec, "FacetChart should have params lifted to top level"
    param_views = spec["params"][0]["views"]
    assert len(param_views) >= 1, "FacetChart should have at least one view"


def test_regular_concat_still_works():
    """Test that regular Chart concat (not LayerChart) still works correctly."""
    data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
    selection = alt.selection_point(fields=["x"], name="my_sel")

    chart1 = alt.Chart(data).mark_point().encode(x="x", y="y").add_params(selection)
    chart2 = alt.Chart(data).mark_bar(color="red").encode(x="x", y="y").add_params(selection)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        spec = (chart1 & chart2).to_dict()

    param_views = spec["params"][0]["views"]
    assert len(param_views) == 2, f"Expected 2 views for regular vconcat, got {len(param_views)}"
    assert len(set(param_views)) == 2, "All views should be unique"


def test_layerchart_in_concat_transform_filter():
    """Test that selection works with transform_filter across LayerCharts in concat."""
    data = pd.DataFrame({
        "category": ["A", "B", "A", "B"],
        "x": [1, 2, 3, 4],
        "y": [10, 20, 30, 40]
    })
    selection = alt.selection_point(fields=["category"], name="my_sel")

    base = alt.Chart(data).encode(x="x", y="y")

    background1 = base.mark_point().add_params(selection)
    highlight1 = base.mark_line(color="red").transform_filter(selection)
    layered1 = background1 + highlight1

    background2 = base.mark_point(color="blue").add_params(selection)
    highlight2 = base.mark_line(color="green").transform_filter(selection)
    layered2 = background2 + highlight2

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        spec = (layered1 & layered2).to_dict()

    param_views = spec["params"][0]["views"]
    assert len(param_views) == 2, f"Expected 2 views, got {len(param_views)}"

    # Check that transform_filter references the correct param name
    for vconcat_row in spec["vconcat"]:
        for layer in vconcat_row["layer"]:
            if "transform" in layer:
                for transform in layer["transform"]:
                    if "filter" in transform:
                        assert transform["filter"].get("param") == "my_sel", (
                            f"transform_filter should reference 'my_sel', got: {transform}"
                        )
