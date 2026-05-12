import pandas as pd
import polars as pl
import pytest

import altair as alt
from altair.vegalite.v6._data_prep import (
    consolidate_data,
    dataset_name,
    prepare_data,
)


class TestDatasetName:
    def test_empty_values(self):
        assert dataset_name([{}]) == "empty"

    def test_list_values(self):
        values = [{"x": 1, "y": 2}]
        name = dataset_name(values)
        assert name.startswith("data-")
        assert len(name) == 37

    def test_inline_dataset(self):
        inline_data = alt.InlineData(values=[{"x": 1}])
        name1 = dataset_name([{"x": 1}])
        name2 = dataset_name(inline_data.to_dict()["values"])
        assert name1 == name2


class TestConsolidateData:
    def test_inline_data_without_name(self):
        data = alt.InlineData(values=[{"x": 1}])
        context = {}
        result = consolidate_data(data, context)
        assert isinstance(result, alt.NamedData)
        assert "datasets" in context
        assert result.name in context["datasets"]

    def test_inline_data_with_name_skipped(self):
        data = alt.InlineData(values=[{"x": 1}], name="custom_name")
        context = {}
        result = consolidate_data(data, context)
        assert isinstance(result, alt.InlineData)
        assert "datasets" not in context or "custom_name" not in context.get("datasets", {})

    def test_dict_with_values(self):
        data = {"values": [{"x": 1}]}
        context = {}
        result = consolidate_data(data, context)
        assert isinstance(result, alt.NamedData)
        assert "datasets" in context
        assert result.name in context["datasets"]

    def test_dict_with_name_skipped(self):
        data = {"name": "my_data", "values": [{"x": 1}]}
        context = {}
        result = consolidate_data(data, context)
        assert result == data

    def test_dict_without_values_unchanged(self):
        data = {"url": "data.csv"}
        context = {}
        result = consolidate_data(data, context)
        assert result == data
        assert "datasets" not in context


class TestPrepareData:
    def test_undefined_passthrough(self):
        result = prepare_data(alt.Undefined)
        assert result is alt.Undefined

    def test_url_string(self):
        result = prepare_data("https://example.com/data.csv")
        assert isinstance(result, alt.UrlData)
        assert result.url == "https://example.com/data.csv"

    def test_named_data_passthrough(self):
        data = alt.NamedData(name="my_dataset")
        result = prepare_data(data)
        assert result == data

    def test_url_data_passthrough(self):
        data = alt.UrlData("data.csv")
        result = prepare_data(data)
        assert result == data

    def test_consolidate_disabled(self):
        data = {"values": [{"x": 1}]}
        context = {}
        with alt.data_transformers.enable(consolidate_datasets=False):
            result = prepare_data(data, context)
        assert "datasets" not in context

    def test_consolidate_enabled(self):
        data = {"values": [{"x": 1}]}
        context = {}
        with alt.data_transformers.enable(consolidate_datasets=True):
            result = prepare_data(data, context)
        assert isinstance(result, alt.NamedData)
        assert "datasets" in context


class TestDataInputTypes:
    @pytest.fixture
    def base_chart_spec(self):
        return alt.Chart().mark_point().encode(x="x:Q", y="y:Q")

    def test_pandas_dataframe(self):
        df = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(df).mark_point().encode(x="x", y="y")
        spec = chart.to_dict()
        assert "data" in spec
        assert "values" in spec.get("data") or "name" in spec.get("data")
        if "name" in spec.get("data"):
            assert "datasets" in spec

    def test_polars_dataframe(self):
        df = pl.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(df).mark_point().encode(x="x", y="y")
        spec = chart.to_dict()
        assert "data" in spec
        assert "values" in spec.get("data") or "name" in spec.get("data")

    def test_dict_inline_values(self):
        data = {"values": [{"x": 1, "y": 2}]}
        chart = alt.Chart(data).mark_point().encode(x="x:Q", y="y:Q")
        with alt.data_transformers.enable(consolidate_datasets=False):
            spec = chart.to_dict()
        assert spec["data"] == data

    def test_url_data(self):
        chart = alt.Chart("https://example.com/data.csv").mark_point().encode(x="x:Q", y="y:Q")
        spec = chart.to_dict()
        assert spec["data"] == {"url": "https://example.com/data.csv"}

    def test_inline_data(self):
        inline = alt.InlineData(values=[{"x": 1}])
        chart = alt.Chart(inline).mark_point().encode(x="x:Q")
        with alt.data_transformers.enable(consolidate_datasets=False):
            spec = chart.to_dict()
        assert spec["data"]["values"] == [{"x": 1}]

    def test_named_data(self):
        named = alt.NamedData(name="my_dataset")
        chart = alt.Chart(named).mark_point().encode(x="x:Q", y="y:Q")
        spec = chart.to_dict()
        assert spec["data"] == {"name": "my_dataset"}

    def test_consolidate_datasets_on(self):
        data = {"values": [{"x": 1, "y": 2}]}
        chart = alt.Chart(data).mark_point().encode(x="x:Q", y="y:Q")
        with alt.data_transformers.enable(consolidate_datasets=True):
            spec = chart.to_dict()
        assert "name" in spec["data"]
        assert "datasets" in spec
        data_name = spec["data"]["name"]
        assert data_name in spec["datasets"]
        assert spec["datasets"][data_name] == data["values"]

    def test_consolidate_datasets_off(self):
        data = {"values": [{"x": 1, "y": 2}]}
        chart = alt.Chart(data).mark_point().encode(x="x:Q", y="y:Q")
        with alt.data_transformers.enable(consolidate_datasets=False):
            spec = chart.to_dict()
        assert spec["data"] == data
        assert "datasets" not in spec
