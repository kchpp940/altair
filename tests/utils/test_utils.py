import io
import json

import narwhals.stable.v1 as nw
import numpy as np
import pandas as pd
import pytest

from altair.utils import (
    infer_vegalite_type_for_pandas,
    sanitize_narwhals_dataframe,
    sanitize_pandas_dataframe,
)
from tests import skip_requires_polars, skip_requires_pyarrow


def test_infer_vegalite_type():
    def _check(arr, typ):
        assert infer_vegalite_type_for_pandas(arr) == typ

    _check(np.arange(5, dtype=float), "quantitative")
    _check(np.arange(5, dtype=int), "quantitative")
    _check(np.zeros(5, dtype=bool), "nominal")
    _check(pd.date_range("2012", "2013"), "temporal")
    _check(pd.timedelta_range(365, periods=12), "temporal")

    rng = np.random.default_rng()
    nulled = pd.Series(rng.integers(10, size=10))
    nulled[0] = None
    _check(nulled, "quantitative")
    _check(["a", "b", "c"], "nominal")

    with pytest.warns(UserWarning, match=r"infer vegalite type"):
        _check([], "nominal")


def test_infer_vegalite_type_with_nan():
    def _check(arr, typ):
        assert infer_vegalite_type_for_pandas(arr) == typ

    _check(pd.Series([1, 2, np.nan, 4, 5]), "quantitative")
    _check(pd.Series([1, 2, None, 4, 5]), "quantitative")
    _check(pd.Series([np.nan, np.nan, np.nan]), "quantitative")
    _check(pd.Series([None, None, None]), "nominal")
    _check(pd.Series(["a", "b", np.nan, "d"]), "nominal")
    _check(pd.Series(["a", "b", None, "d"]), "nominal")
    _check(pd.Series(["a", "b", "", "d"]), "nominal")
    _check(pd.Series(["", "", ""]), "nominal")


@pytest.mark.skipif(
    not hasattr(pd, "Int64Dtype"),
    reason=f"Nullable integers not supported in pandas v{pd.__version__}",
)
def test_infer_vegalite_type_nullable_integer():
    def _check(arr, typ):
        assert infer_vegalite_type_for_pandas(arr) == typ

    _check(pd.Series(pd.array([1, 2, None, 4, 5], dtype="Int64")), "quantitative")
    _check(pd.Series(pd.array([1, 2, 3, 4, 5], dtype="Int64")), "quantitative")
    _check(pd.Series(pd.array([1.0, 2.0, None, 4.0, 5.0], dtype="Float64")), "quantitative")


@pytest.mark.skipif(
    not hasattr(pd, "BooleanDtype"),
    reason=f"Nullable boolean not supported in pandas v{pd.__version__}",
)
def test_infer_vegalite_type_nullable_boolean():
    def _check(arr, typ):
        assert infer_vegalite_type_for_pandas(arr) == typ

    _check(pd.Series(pd.array([True, False, None], dtype="boolean")), "nominal")
    _check(pd.Series(pd.array([True, False, True], dtype="boolean")), "nominal")


def test_sanitize_dataframe():
    # create a dataframe with various types
    df = pd.DataFrame(
        {
            "s": list("abcde"),
            "f": np.arange(5, dtype=float),
            "i": np.arange(5, dtype=int),
            "b": np.array([True, False, True, True, False]),
            "d": pd.date_range("2012-01-01", periods=5, freq="h"),
            "c": pd.Series(list("ababc"), dtype="category"),
            "c2": pd.Series([1, "A", 2.5, "B", None], dtype="category"),
            "o": pd.Series([np.array(i) for i in range(5)]),
            "p": pd.date_range("2012-01-01", periods=5, freq="h").tz_localize("UTC"),
        }
    )

    # add some nulls
    df.iloc[0, df.columns.get_loc("s")] = None
    df.iloc[0, df.columns.get_loc("f")] = np.nan
    df.iloc[0, df.columns.get_loc("d")] = pd.NaT
    df.iloc[0, df.columns.get_loc("o")] = np.array(np.nan)

    # JSON serialize. This will fail on non-sanitized dataframes
    print(df[["s", "c2"]])
    df_clean = sanitize_pandas_dataframe(df)
    print(df_clean[["s", "c2"]])
    print(df_clean[["s", "c2"]].to_dict())
    s = json.dumps(df_clean.to_dict(orient="records"))
    print(s)

    # Re-construct pandas dataframe
    df2 = pd.read_json(io.StringIO(s))

    # Re-order the columns to match df
    df2 = df2[df.columns]

    # pandas doesn't properly recognize np.array(np.nan); use float64 so df matches read_json
    df.iloc[0, df.columns.get_loc("o")] = np.nan
    df["o"] = df["o"].astype(np.float64)

    # Re-apply original types
    for col in df:
        if str(df[col].dtype).startswith("datetime"):
            # astype(datetime) introduces time-zone issues:
            # to_datetime() does not.
            utc = isinstance(df[col].dtype, pd.DatetimeTZDtype)
            df2[col] = pd.to_datetime(df2[col], utc=utc)
        else:
            df2[col] = df2[col].astype(df[col].dtype)

    assert df.equals(df2)


@pytest.mark.filterwarnings("ignore:'H' is deprecated.*:FutureWarning")
@skip_requires_pyarrow
def test_sanitize_dataframe_arrow_columns():
    import pyarrow as pa

    # create a dataframe with various types
    df = pd.DataFrame(
        {
            "s": list("abcde"),
            "f": np.arange(5, dtype=float),
            "i": np.arange(5, dtype=int),
            "b": np.array([True, False, True, True, False]),
            "d": pd.date_range("2012-01-01", periods=5, freq="h"),
            "c": pd.Series(list("ababc"), dtype="category"),
            "p": pd.date_range("2012-01-01", periods=5, freq="h").tz_localize("UTC"),
        }
    )
    df_arrow = pa.Table.from_pandas(df).to_pandas(types_mapper=pd.ArrowDtype)
    df_clean = sanitize_pandas_dataframe(df_arrow)
    records = df_clean.to_dict(orient="records")
    assert records[0] == {
        "s": "a",
        "f": 0.0,
        "i": 0,
        "b": True,
        "d": "2012-01-01T00:00:00",
        "c": "a",
        "p": "2012-01-01T00:00:00+00:00",
    }

    # Make sure we can serialize to JSON without error
    json.dumps(records)


@skip_requires_pyarrow(requires_tzdata=True)
def test_sanitize_pyarrow_table_columns() -> None:
    import pyarrow as pa

    # create a dataframe with various types
    df = pd.DataFrame(
        {
            "s": list("abcde"),
            "f": np.arange(5, dtype=float),
            "i": np.arange(5, dtype=int),
            "b": np.array([True, False, True, True, False]),
            "d": pd.date_range("2012-01-01", periods=5, freq="h"),
            "c": pd.Series(list("ababc"), dtype="category"),
            "p": pd.date_range("2012-01-01", periods=5, freq="h").tz_localize("UTC"),
        }
    )

    # Create pyarrow table with explicit schema so that date32 type is preserved
    pa_table = pa.Table.from_pandas(
        df,
        pa.schema(
            (
                pa.field("s", pa.string()),
                pa.field("f", pa.float64()),
                pa.field("i", pa.int64()),
                pa.field("b", pa.bool_()),
                pa.field("d", pa.date32()),
                pa.field("c", pa.dictionary(pa.int8(), pa.string())),
                pa.field("p", pa.timestamp("ns", tz="UTC")),
            )
        ),
    )
    sanitized = sanitize_narwhals_dataframe(nw.from_native(pa_table, eager_only=True))
    values = sanitized.rows(named=True)

    assert values[0] == {
        "s": "a",
        "f": 0.0,
        "i": 0,
        "b": True,
        "d": "2012-01-01T00:00:00",
        "c": "a",
        "p": "2012-01-01T00:00:00.000000000",
    }

    # Make sure we can serialize to JSON without error
    json.dumps(values)


@skip_requires_polars
def test_sanitize_polars_datetime_timezone_preserved() -> None:
    import polars as pl

    start = pl.datetime(2023, 11, 5, time_zone="US/Mountain")
    df = pl.DataFrame(
        {
            "datetime": pl.datetime_range(
                start, start.dt.offset_by("3h"), "1h", closed="both", eager=True
            ),
            "value": [10, 20, 30, 40],
        }
    )

    sanitized = sanitize_narwhals_dataframe(nw.from_native(df, eager_only=True))

    assert sanitized.rows(named=True) == [
        {"datetime": "2023-11-05T00:00:00-0600", "value": 10},
        {"datetime": "2023-11-05T01:00:00-0600", "value": 20},
        {"datetime": "2023-11-05T01:00:00-0700", "value": 30},
        {"datetime": "2023-11-05T02:00:00-0700", "value": 40},
    ]


def test_sanitize_dataframe_colnames():
    df = pd.DataFrame(np.arange(12).reshape(4, 3))

    # Test that RangeIndex is converted to strings
    df = sanitize_pandas_dataframe(df)
    assert [isinstance(col, str) for col in df.columns]

    # Test that non-string columns result in an error
    df.columns = [4, "foo", "bar"]
    with pytest.raises(ValueError, match=r"Dataframe contains invalid column name: 4."):
        sanitize_pandas_dataframe(df)


def test_sanitize_dataframe_timedelta():
    df = pd.DataFrame({"r": pd.timedelta_range(start="1 day", periods=4)})
    with pytest.raises(ValueError, match='Field "r" has type "timedelta'):
        sanitize_pandas_dataframe(df)


def test_sanitize_dataframe_infs():
    df = pd.DataFrame({"x": [0, 1, 2, np.inf, -np.inf, np.nan]})
    df_clean = sanitize_pandas_dataframe(df)
    assert list(df_clean.dtypes) == [object]
    assert list(df_clean["x"]) == [0, 1, 2, None, None, None]


@pytest.mark.skipif(
    not hasattr(pd, "Int64Dtype"),
    reason=f"Nullable integers not supported in pandas v{pd.__version__}",
)
def test_sanitize_nullable_integers():
    df = pd.DataFrame(
        {
            "int_np": [1, 2, 3, 4, 5],
            "int64": pd.Series([1, 2, 3, None, 5], dtype="UInt8"),
            "int64_nan": pd.Series([1, 2, 3, float("nan"), 5], dtype="Int64"),
            "float": [1.0, 2.0, 3.0, 4, 5.0],
            "float_null": [1, 2, None, 4, 5],
            "float_inf": [1, 2, None, 4, (float("inf"))],
        }
    )

    df_clean = sanitize_pandas_dataframe(df)
    assert {col.dtype.name for _, col in df_clean.items()} == {"object"}

    result_python = {col_name: list(col) for col_name, col in df_clean.items()}
    assert result_python == {
        "int_np": [1, 2, 3, 4, 5],
        "int64": [1, 2, 3, None, 5],
        "int64_nan": [1, 2, 3, None, 5],
        "float": [1.0, 2.0, 3.0, 4.0, 5.0],
        "float_null": [1.0, 2.0, None, 4.0, 5.0],
        "float_inf": [1.0, 2.0, None, 4.0, None],
    }


@pytest.mark.skipif(
    not hasattr(pd, "StringDtype"),
    reason=f"dedicated String dtype not supported in pandas v{pd.__version__}",
)
def test_sanitize_string_dtype():
    df = pd.DataFrame(
        {
            "string_object": ["a", "b", "c", "d"],
            "string_string": pd.array(["a", "b", "c", "d"], dtype="string"),
            "string_object_null": ["a", "b", None, "d"],
            "string_string_null": pd.array(["a", "b", None, "d"], dtype="string"),
        }
    )

    df_clean = sanitize_pandas_dataframe(df)
    # pandas 3+ with pyarrow may leave .dtype.name as "str" in some cases
    assert {col.dtype.name for _, col in df_clean.items()} <= {"object", "str"}

    result_python = {col_name: list(col) for col_name, col in df_clean.items()}
    assert result_python == {
        "string_object": ["a", "b", "c", "d"],
        "string_string": ["a", "b", "c", "d"],
        "string_object_null": ["a", "b", None, "d"],
        "string_string_null": ["a", "b", None, "d"],
    }


@pytest.mark.skipif(
    not hasattr(pd, "BooleanDtype"),
    reason=f"Nullable boolean dtype not supported in pandas v{pd.__version__}",
)
def test_sanitize_boolean_dtype():
    df = pd.DataFrame(
        {
            "bool_none": pd.array([True, False, None], dtype="boolean"),
            "none": pd.array([None, None, None], dtype="boolean"),
            "bool": pd.array([True, False, True], dtype="boolean"),
        }
    )

    df_clean = sanitize_pandas_dataframe(df)
    assert {col.dtype.name for _, col in df_clean.items()} == {"object"}

    result_python = {col_name: list(col) for col_name, col in df_clean.items()}
    assert result_python == {
        "bool_none": [True, False, None],
        "none": [None, None, None],
        "bool": [True, False, True],
    }


def test_sanitize_datetime_nat_becomes_none():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2020-01-01", "2020-01-02", None, "2020-01-04"]),
        "value": [1.5, np.nan, 3.0, 4.0]
    })
    df_clean = sanitize_pandas_dataframe(df)

    assert df_clean["date"].iloc[0] == "2020-01-01T00:00:00"
    assert df_clean["date"].iloc[1] == "2020-01-02T00:00:00"
    assert df_clean["date"].iloc[2] is None
    assert df_clean["date"].iloc[3] == "2020-01-04T00:00:00"

    records = df_clean.to_dict(orient="records")
    json_str = json.dumps(records)
    assert '"date": null' in json_str


def test_sanitize_empty_strings_preserved():
    df = pd.DataFrame({
        "category": ["A", "B", "", "D"],
        "value": [1, 2, 3, 4]
    })
    df_clean = sanitize_pandas_dataframe(df)

    assert list(df_clean["category"]) == ["A", "B", "", "D"]

    records = df_clean.to_dict(orient="records")
    json_str = json.dumps(records)
    assert '"category": ""' in json_str


def test_sanitize_all_missing_columns():
    df = pd.DataFrame({
        "all_nan": [np.nan, np.nan, np.nan],
        "all_none": [None, None, None],
        "value": [1, 2, 3]
    })
    df_clean = sanitize_pandas_dataframe(df)

    assert list(df_clean["all_nan"]) == [None, None, None]
    assert list(df_clean["all_none"]) == [None, None, None]

    records = df_clean.to_dict(orient="records")
    json.dumps(records)


@pytest.mark.skipif(
    not hasattr(pd, "Int64Dtype"),
    reason=f"Nullable integers not supported in pandas v{pd.__version__}",
)
def test_sanitize_nullable_integer_with_missing_values():
    df = pd.DataFrame({
        "nullable_int": pd.array([1, 2, None, 4, 5], dtype="Int64"),
        "nullable_float": pd.array([1.0, 2.0, None, 4.0, 5.0], dtype="Float64"),
        "regular_float": [1.0, 2.0, np.nan, 4.0, 5.0]
    })
    df_clean = sanitize_pandas_dataframe(df)

    result_python = {col_name: list(col) for col_name, col in df_clean.items()}
    assert result_python == {
        "nullable_int": [1, 2, None, 4, 5],
        "nullable_float": [1.0, 2.0, None, 4.0, 5.0],
        "regular_float": [1.0, 2.0, None, 4.0, 5.0]
    }

    records = df_clean.to_dict(orient="records")
    json_str = json.dumps(records)
    assert "NaN" not in json_str
    assert "nan" not in json_str


def test_sanitize_mixed_missing_values():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2020-01-01", "2020-01-02", None, "2020-01-04", "2020-01-05"]),
        "value": [1.5, 2.5, np.nan, 4.5, 5.5],
        "category": ["A", None, "B", "", "A"],
    })
    df_clean = sanitize_pandas_dataframe(df)

    assert df_clean["date"].iloc[2] is None
    assert df_clean["value"].iloc[2] is None
    assert df_clean["category"].iloc[1] is None
    assert df_clean["category"].iloc[3] == ""

    records = df_clean.to_dict(orient="records")
    json_str = json.dumps(records)

    assert '"date": null' in json_str
    assert '"value": null' in json_str
    assert '"category": null' in json_str
    assert '"category": ""' in json_str
    assert "NaN" not in json_str
    assert "nan" not in json_str
    assert "NaT" not in json_str


def test_infer_vegalite_type_for_string_dates():
    assert infer_vegalite_type_for_pandas(
        pd.Series(["2020-01-01", "2020-01-02", "2020-01-03"])
    ) == "temporal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["2020-01-01T00:00:00", "2020-01-02T00:00:00"])
    ) == "temporal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["2020/01/01", "2020/01/02", "2020/01/03"])
    ) == "temporal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["Jan 1, 2020", "Feb 2, 2020", "Mar 3, 2020"])
    ) == "temporal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["2020-01-01", None, "2020-01-03"])
    ) == "temporal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["2020-01-01", "", "2020-01-03"])
    ) == "temporal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["a", "b", "c"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["2020-01-01", "not_a_date", "2020-01-03"])
    ) == "nominal"


def test_infer_vegalite_type_for_string_dates_edge_cases():
    assert infer_vegalite_type_for_pandas(
        pd.Series(["2020", "2021", "2022"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["20200101", "20200102", "20200103"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["1.0.0", "1.1.0", "2.0.0"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["1.2", "1.3", "1.4"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["01-02-2020", "03-04-2020", "05-06-2020"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["01.01.2020", "02.02.2020", "03.03.2020"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["", "", ""])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series([None, None, None])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["192.168.1.1", "192.168.1.2", "192.168.1.3"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["1609459200", "1609545600", "1609632000"])
    ) == "nominal"
    assert infer_vegalite_type_for_pandas(
        pd.Series(["v1.0.0-20200101", "v1.1.0-20200201"])
    ) == "nominal"


def test_infer_vegalite_type_for_datetime_with_timezone():
    assert infer_vegalite_type_for_pandas(
        pd.date_range("2020-01-01", periods=3, freq="D", tz="UTC")
    ) == "temporal"
    assert infer_vegalite_type_for_pandas(
        pd.date_range("2020-01-01", periods=3, freq="D", tz="America/New_York")
    ) == "temporal"


def test_infer_vegalite_type_for_mixed_datetime():
    mixed_timestamps = pd.Series([
        pd.Timestamp("2020-01-01", tz="UTC"),
        pd.Timestamp("2020-01-02"),
        pd.Timestamp("2020-01-03", tz="UTC"),
    ])
    assert infer_vegalite_type_for_pandas(mixed_timestamps) == "temporal"


def test_infer_vegalite_type_for_narwhals_string_dates():
    from altair.utils.core import infer_vegalite_type_for_narwhals

    df_string_dates = pd.DataFrame({
        "date": ["2020-01-01", "2020-01-02", "2020-01-03"],
        "value": [1, 2, 3]
    })
    df_nw = nw.from_native(df_string_dates, eager_only=True)
    assert infer_vegalite_type_for_narwhals(df_nw["date"]) == "temporal"

    df_regular_strings = pd.DataFrame({
        "name": ["a", "b", "c"],
        "value": [1, 2, 3]
    })
    df_nw2 = nw.from_native(df_regular_strings, eager_only=True)
    assert infer_vegalite_type_for_narwhals(df_nw2["name"]) == "nominal"


def test_infer_vegalite_type_for_narwhals_string_dates_edge_cases():
    from altair.utils.core import infer_vegalite_type_for_narwhals

    test_cases_nominal = [
        ("纯数字年份", pd.Series(["2020", "2021", "2022"])),
        ("无分隔符数字串", pd.Series(["20200101", "20200102", "20200103"])),
        ("版本号", pd.Series(["1.0.0", "1.1.0", "2.0.0"])),
        ("点分ID", pd.Series(["1.2", "1.3", "1.4"])),
        ("歧义日期", pd.Series(["01-02-2020", "03-04-2020", "05-06-2020"])),
        ("德语格式", pd.Series(["01.01.2020", "02.02.2020", "03.03.2020"])),
        ("全空字符串", pd.Series(["", "", ""])),
        ("IP地址", pd.Series(["192.168.1.1", "192.168.1.2", "192.168.1.3"])),
    ]

    for name, series in test_cases_nominal:
        df = pd.DataFrame({"col": series, "value": [1, 2, 3]})
        df_nw = nw.from_native(df, eager_only=True)
        assert infer_vegalite_type_for_narwhals(df_nw["col"]) == "nominal", f"Failed for {name}"

    test_cases_temporal = [
        ("ISO格式", pd.Series(["2020-01-01", "2020-01-02", "2020-01-03"])),
        ("ISO带时间", pd.Series(["2020-01-01T12:00:00", "2020-01-02T13:00:00", "2020-01-03T14:00:00"])),
        ("斜杠格式", pd.Series(["2020/01/01", "2020/01/02", "2020/01/03"])),
        ("月份名称", pd.Series(["Jan 1, 2020", "Feb 2, 2020", "Mar 3, 2020"])),
        ("混合空值", pd.Series(["2020-01-01", None, "2020-01-03"])),
        ("混合空字符串", pd.Series(["2020-01-01", "", "2020-01-03"])),
    ]

    for name, series in test_cases_temporal:
        df = pd.DataFrame({"col": series, "value": [1, 2, 3]})
        df_nw = nw.from_native(df, eager_only=True)
        assert infer_vegalite_type_for_narwhals(df_nw["col"]) == "temporal", f"Failed for {name}"


def test_has_explicit_date_structure():
    from altair.utils.core import _has_explicit_date_structure

    should_match = [
        "2020-01-01",
        "2020/01/01",
        "2020-01-01T12:00:00",
        "2020-01-01 12:00:00",
        "Jan 1, 2020",
        "January 1, 2020",
        "2020/12/31",
        "2020-1-1",
    ]

    for value in should_match:
        assert _has_explicit_date_structure(value) is True, f"Should match: '{value}'"

    should_not_match = [
        "01/01/2020",
        "01-02-2020",
        "01.01.2020",
        "2020",
        "20200101",
        "1.0.0",
        "192.168.1.1",
        "01",
        "001",
        "",
        "not a date",
        "v1.0.0-20200101",
    ]

    for value in should_not_match:
        assert _has_explicit_date_structure(value) is False, f"Should not match: '{value}'"


@pytest.fixture
def reset_date_inference():
    """Fixture to reset date inference mode after each test."""
    from altair.utils.core import reset_date_inference_mode
    yield
    reset_date_inference_mode()


class TestDateInferenceModes:
    """Tests for the three date inference modes: strict, loose, disabled."""

    def test_strict_mode_pandas(self, reset_date_inference):
        """Test strict mode with pandas - only unambiguous formats."""
        from altair.utils.core import (
            infer_vegalite_type_for_pandas,
            DateInferenceMode,
        )

        # Strict mode should accept YYYY-MM-DD
        result = infer_vegalite_type_for_pandas(
            pd.Series(["2020-01-01", "2020-01-02", "2020-01-03"]),
            date_inference_mode=DateInferenceMode.STRICT,
        )
        assert result == "temporal"

        # Strict mode should reject ambiguous DD-MM-YYYY
        result = infer_vegalite_type_for_pandas(
            pd.Series(["01-02-2020", "03-04-2020", "05-06-2020"]),
            date_inference_mode=DateInferenceMode.STRICT,
        )
        assert result == "nominal"

        # Strict mode should reject compact YYYYMMDD
        result = infer_vegalite_type_for_pandas(
            pd.Series(["20200101", "20200102", "20200103"]),
            date_inference_mode=DateInferenceMode.STRICT,
        )
        assert result == "nominal"

    def test_loose_mode_pandas(self, reset_date_inference):
        """Test loose mode with pandas - accepts more formats."""
        from altair.utils.core import (
            infer_vegalite_type_for_pandas,
            DateInferenceMode,
        )

        # Loose mode should accept DD-MM-YYYY
        result = infer_vegalite_type_for_pandas(
            pd.Series(["01-02-2020", "03-04-2020", "05-06-2020"]),
            date_inference_mode=DateInferenceMode.LOOSE,
        )
        assert result == "temporal"

        # Loose mode should accept compact YYYYMMDD
        result = infer_vegalite_type_for_pandas(
            pd.Series(["20200101", "20200102", "20200103"]),
            date_inference_mode=DateInferenceMode.LOOSE,
        )
        assert result == "temporal"

        # Loose mode should still reject regular strings
        result = infer_vegalite_type_for_pandas(
            pd.Series(["a", "b", "c"]),
            date_inference_mode=DateInferenceMode.LOOSE,
        )
        assert result == "nominal"

    def test_disabled_mode_pandas(self, reset_date_inference):
        """Test disabled mode - never infers dates automatically."""
        from altair.utils.core import (
            infer_vegalite_type_for_pandas,
            DateInferenceMode,
        )

        # Disabled mode should reject even unambiguous formats
        result = infer_vegalite_type_for_pandas(
            pd.Series(["2020-01-01", "2020-01-02", "2020-01-03"]),
            date_inference_mode=DateInferenceMode.DISABLED,
        )
        assert result == "nominal"

        # Disabled mode should reject ISO format
        result = infer_vegalite_type_for_pandas(
            pd.Series(["2020-01-01T00:00:00", "2020-01-02T00:00:00"]),
            date_inference_mode=DateInferenceMode.DISABLED,
        )
        assert result == "nominal"

    def test_strict_mode_narwhals(self, reset_date_inference):
        """Test strict mode with narwhals DataFrame."""
        from altair.utils.core import (
            infer_vegalite_type_for_narwhals,
            DateInferenceMode,
        )

        # Strict mode should accept YYYY-MM-DD
        df = pd.DataFrame({
            "date": ["2020-01-01", "2020-01-02", "2020-01-03"],
            "value": [1, 2, 3]
        })
        df_nw = nw.from_native(df, eager_only=True)
        result = infer_vegalite_type_for_narwhals(
            df_nw["date"],
            date_inference_mode=DateInferenceMode.STRICT,
        )
        assert result == "temporal"

        # Strict mode should reject ambiguous DD-MM-YYYY
        df = pd.DataFrame({
            "date": ["01-02-2020", "03-04-2020", "05-06-2020"],
            "value": [1, 2, 3]
        })
        df_nw = nw.from_native(df, eager_only=True)
        result = infer_vegalite_type_for_narwhals(
            df_nw["date"],
            date_inference_mode=DateInferenceMode.STRICT,
        )
        assert result == "nominal"

    def test_loose_mode_narwhals(self, reset_date_inference):
        """Test loose mode with narwhals DataFrame."""
        from altair.utils.core import (
            infer_vegalite_type_for_narwhals,
            DateInferenceMode,
        )

        # Loose mode should accept DD-MM-YYYY
        df = pd.DataFrame({
            "date": ["01-02-2020", "03-04-2020", "05-06-2020"],
            "value": [1, 2, 3]
        })
        df_nw = nw.from_native(df, eager_only=True)
        result = infer_vegalite_type_for_narwhals(
            df_nw["date"],
            date_inference_mode=DateInferenceMode.LOOSE,
        )
        assert result == "temporal"

    def test_disabled_mode_narwhals(self, reset_date_inference):
        """Test disabled mode with narwhals DataFrame."""
        from altair.utils.core import (
            infer_vegalite_type_for_narwhals,
            DateInferenceMode,
        )

        # Disabled mode should reject even unambiguous formats
        df = pd.DataFrame({
            "date": ["2020-01-01", "2020-01-02", "2020-01-03"],
            "value": [1, 2, 3]
        })
        df_nw = nw.from_native(df, eager_only=True)
        result = infer_vegalite_type_for_narwhals(
            df_nw["date"],
            date_inference_mode=DateInferenceMode.DISABLED,
        )
        assert result == "nominal"


class TestDateInferenceIntegration:
    """Integration tests for date inference with chart.to_dict()."""

    def test_strict_mode_chart_to_dict(self, reset_date_inference):
        """Test strict mode through chart.to_dict() - no ambiguous formats."""
        import altair as alt

        df = pd.DataFrame({
            'date_strict': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'date_ambiguous': ['01-02-2020', '03-04-2020', '05-06-2020'],
            'value': [1, 2, 3],
        })

        # Default is strict mode
        chart = alt.Chart(df).mark_point().encode(x='date_strict', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'temporal'

        chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'nominal'

    def test_loose_mode_chart_to_dict(self, reset_date_inference):
        """Test loose mode through chart.to_dict() using context manager."""
        import altair as alt

        df = pd.DataFrame({
            'date_ambiguous': ['01-02-2020', '03-04-2020', '05-06-2020'],
            'value': [1, 2, 3],
        })

        # Default strict mode
        chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'nominal'

        # With loose mode context manager
        with alt.enable_date_inference_loose():
            chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
            spec = chart.to_dict()
            assert spec['encoding']['x']['type'] == 'temporal'

        # After exiting context, should be back to strict
        chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'nominal'

    def test_disabled_mode_chart_to_dict(self, reset_date_inference):
        """Test disabled mode - no automatic date inference."""
        import altair as alt

        df = pd.DataFrame({
            'date_strict': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value': [1, 2, 3],
        })

        # Disabled mode should not auto-infer dates
        with alt.disable_date_inference():
            chart = alt.Chart(df).mark_point().encode(x='date_strict', y='value')
            spec = chart.to_dict()
            assert spec['encoding']['x']['type'] == 'nominal'

        # After exiting, should be back to normal
        chart = alt.Chart(df).mark_point().encode(x='date_strict', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'temporal'

    def test_explicit_type_takes_precedence(self, reset_date_inference):
        """Test that explicit :T type specification always works."""
        import altair as alt

        df = pd.DataFrame({
            'date': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value': [1, 2, 3],
        })

        # Explicit :T should work even in disabled mode
        with alt.disable_date_inference():
            chart = alt.Chart(df).mark_point().encode(x='date:T', y='value')
            spec = chart.to_dict()
            assert spec['encoding']['x']['type'] == 'temporal'

        # Explicit :N should override auto-inference
        chart = alt.Chart(df).mark_point().encode(x='date:N', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'nominal'

    def test_spec_has_no_illegal_fields(self, reset_date_inference):
        """Test that generated spec has no illegal fields like __inference_metadata__."""
        import altair as alt

        df = pd.DataFrame({
            'date': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value': [1, 2, 3],
        })

        chart = alt.Chart(df).mark_point().encode(x='date', y='value')
        spec = chart.to_dict()

        # Check for illegal dunder fields in encoding
        for channel in spec.get('encoding', {}):
            channel_spec = spec['encoding'][channel]
            if isinstance(channel_spec, dict):
                for key in channel_spec:
                    assert not key.startswith('__'), \
                        f"Found illegal dunder key '{key}' in spec"

        # Spec should be JSON serializable
        import json
        json_str = json.dumps(spec)
        assert '__inference_metadata__' not in json_str

    def test_global_set_date_inference_mode(self, reset_date_inference):
        """Test global set_date_inference_mode function."""
        import altair as alt
        from altair.utils.core import DateInferenceMode

        df = pd.DataFrame({
            'date_ambiguous': ['01-02-2020', '03-04-2020', '05-06-2020'],
            'value': [1, 2, 3],
        })

        # Default strict mode
        chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'nominal'

        # Set to loose globally with string
        alt.set_date_inference_mode('loose')
        chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'temporal'

        # Set to disabled with enum
        alt.set_date_inference_mode(DateInferenceMode.DISABLED)
        chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'nominal'

    def test_metadata_no_cross_contamination(self, reset_date_inference):
        """Test that metadata from one chart doesn't leak into another."""
        import altair as alt

        df1 = pd.DataFrame({
            'date1': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value1': [1, 2, 3],
        })

        df2 = pd.DataFrame({
            'date2': ['2021-01-01', '2021-01-02', '2021-01-03'],
            'value2': [4, 5, 6],
        })

        # First chart's metadata should be isolated
        with alt.capture_inference_metadata() as metadata1:
            chart1 = alt.Chart(df1).mark_point().encode(x='date1', y='value1')
            spec1 = chart1.to_dict()

        assert 'date1' in metadata1
        assert 'date2' not in metadata1
        assert 'value1' in metadata1
        assert 'value2' not in metadata1

        # Second chart's metadata should be isolated
        with alt.capture_inference_metadata() as metadata2:
            chart2 = alt.Chart(df2).mark_point().encode(x='date2', y='value2')
            spec2 = chart2.to_dict()

        assert 'date2' in metadata2
        assert 'date1' not in metadata2
        assert 'value2' in metadata2
        assert 'value1' not in metadata2

    def test_capture_inference_metadata_content(self, reset_date_inference):
        """Test that capture_inference_metadata captures correct information."""
        import altair as alt
        from altair.utils.core import TypeInferenceMetadata

        df = pd.DataFrame({
            'date': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value': [1, 2, 3],
        })

        with alt.capture_inference_metadata() as metadata:
            chart = alt.Chart(df).mark_point().encode(x='date', y='value')
            spec = chart.to_dict()

        # Check metadata structure
        assert 'date' in metadata
        assert 'value' in metadata

        date_meta = metadata['date']
        assert isinstance(date_meta, TypeInferenceMetadata)
        assert date_meta.inferred_type == 'temporal'
        assert date_meta.inference_mode == 'strict'
        assert 'string_pattern_match' in date_meta.inference_source

        value_meta = metadata['value']
        assert isinstance(value_meta, TypeInferenceMetadata)
        assert value_meta.inferred_type == 'quantitative'

    def test_spec_contains_inference_metadata_in_usermeta(self, reset_date_inference):
        """Test that spec contains inference metadata in usermeta when tracking is enabled."""
        import altair as alt

        df = pd.DataFrame({
            'date_strict': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value': [1, 2, 3],
        })

        with alt.capture_inference_metadata():
            chart = alt.Chart(df).mark_point().encode(x='date_strict', y='value')
            spec = chart.to_dict()

        # Check usermeta exists
        assert 'usermeta' in spec
        assert '_altair_inference' in spec['usermeta']

        # Check inference metadata structure
        inference_meta = spec['usermeta']['_altair_inference']
        assert 'date_strict' in inference_meta
        assert 'value' in inference_meta

        # Check date_strict metadata fields
        date_meta = inference_meta['date_strict']
        assert date_meta['inferred_type'] == 'temporal'
        assert date_meta['inference_mode'] == 'strict'
        assert 'string_pattern_match' in date_meta['inference_source']
        assert 'matched_patterns' in date_meta
        assert 'confidence_score' in date_meta
        assert 'notes' in date_meta

        # Check value metadata fields
        value_meta = inference_meta['value']
        assert value_meta['inferred_type'] == 'quantitative'
        assert value_meta['inference_mode'] == 'strict'

    def test_spec_no_inference_metadata_when_not_tracking(self, reset_date_inference):
        """Test that spec does NOT contain _altair_inference when not in tracking context."""
        import altair as alt

        df = pd.DataFrame({
            'date': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value': [1, 2, 3],
        })

        chart = alt.Chart(df).mark_point().encode(x='date', y='value')
        spec = chart.to_dict()

        # Should NOT have _altair_inference in usermeta
        if 'usermeta' in spec:
            assert '_altair_inference' not in spec['usermeta'], \
                "Spec should not contain _altair_inference when not tracking"

        # Encoding should still work correctly
        assert spec['encoding']['x']['type'] == 'temporal'
        assert spec['encoding']['y']['type'] == 'quantitative'

    def test_spec_usermeta_preserves_existing_usermeta(self, reset_date_inference):
        """Test that existing usermeta is preserved when adding inference metadata."""
        import altair as alt

        df = pd.DataFrame({
            'date': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value': [1, 2, 3],
        })

        # Create chart with existing usermeta
        chart = alt.Chart(df).mark_point().encode(x='date', y='value')
        chart.usermeta = {'custom_key': 'custom_value', 'other': {'nested': 'data'}}

        with alt.capture_inference_metadata():
            spec = chart.to_dict()

        # Check existing usermeta is preserved
        assert 'usermeta' in spec
        assert spec['usermeta']['custom_key'] == 'custom_value'
        assert spec['usermeta']['other']['nested'] == 'data'

        # Check inference metadata is added
        assert '_altair_inference' in spec['usermeta']
        assert 'date' in spec['usermeta']['_altair_inference']

    def test_explicit_type_no_inference_metadata(self, reset_date_inference):
        """Test that explicitly typed fields do NOT appear in inference metadata."""
        import altair as alt

        df = pd.DataFrame({
            'date': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'value': [1, 2, 3],
        })

        # Explicitly specify types
        with alt.capture_inference_metadata():
            chart = alt.Chart(df).mark_point().encode(x='date:T', y='value:Q')
            spec = chart.to_dict()

        # No inference metadata should be collected since types are explicit
        if 'usermeta' in spec and '_altair_inference' in spec['usermeta']:
            inference_meta = spec['usermeta']['_altair_inference']
            assert 'date' not in inference_meta, \
                "Explicitly typed field should not be in inference metadata"
            assert 'value' not in inference_meta, \
                "Explicitly typed field should not be in inference metadata"

    def test_nested_context_managers(self, reset_date_inference):
        """Test that nested context managers work correctly."""
        import altair as alt

        df = pd.DataFrame({
            'date_strict': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'date_ambiguous': ['01-02-2020', '03-04-2020', '05-06-2020'],
            'value': [1, 2, 3],
        })

        # Outer: strict, Inner: loose
        with alt.enable_date_inference_strict():
            with alt.enable_date_inference_loose():
                chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
                spec = chart.to_dict()
                assert spec['encoding']['x']['type'] == 'temporal'

            # Back to strict after exiting inner
            chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
            spec = chart.to_dict()
            assert spec['encoding']['x']['type'] == 'nominal'

    @skip_requires_polars
    def test_polars_dataframe_integration(self, reset_date_inference):
        """Test date inference with polars DataFrame (narwhals backend)."""
        import altair as alt
        import polars as pl

        df = pl.DataFrame({
            'date_strict': ['2020-01-01', '2020-01-02', '2020-01-03'],
            'date_ambiguous': ['01-02-2020', '03-04-2020', '05-06-2020'],
            'value': [1, 2, 3],
        })

        # Strict mode
        chart = alt.Chart(df).mark_point().encode(x='date_strict', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'temporal'

        chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
        spec = chart.to_dict()
        assert spec['encoding']['x']['type'] == 'nominal'

        # Loose mode
        with alt.enable_date_inference_loose():
            chart = alt.Chart(df).mark_point().encode(x='date_ambiguous', y='value')
            spec = chart.to_dict()
            assert spec['encoding']['x']['type'] == 'temporal'

        # Disabled mode
        with alt.disable_date_inference():
            chart = alt.Chart(df).mark_point().encode(x='date_strict', y='value')
            spec = chart.to_dict()
            assert spec['encoding']['x']['type'] == 'nominal'


class TestDateInferenceMetadata:
    """Tests for TypeInferenceMetadata class."""

    def test_metadata_to_dict(self):
        """Test TypeInferenceMetadata.to_dict() method."""
        from altair.utils.core import TypeInferenceMetadata

        meta = TypeInferenceMetadata(
            inferred_type='temporal',
            inference_mode='strict',
            inference_source='string_pattern_match_and_pandas_parse',
            matched_patterns=['YYYY-MM-DD or similar'],
            confidence_score=0.9,
            notes='Test metadata',
        )

        meta_dict = meta.to_dict()
        assert meta_dict['inferred_type'] == 'temporal'
        assert meta_dict['inference_mode'] == 'strict'
        assert meta_dict['inference_source'] == 'string_pattern_match_and_pandas_parse'
        assert 'YYYY-MM-DD' in meta_dict['matched_patterns'][0]
        assert meta_dict['confidence_score'] == 0.9
        assert meta_dict['notes'] == 'Test metadata'

    def test_metadata_default_values(self):
        """Test TypeInferenceMetadata default values."""
        from altair.utils.core import TypeInferenceMetadata

        meta = TypeInferenceMetadata(
            inferred_type='nominal',
            inference_mode='strict',
            inference_source='fallback',
        )

        meta_dict = meta.to_dict()
        assert meta_dict['inferred_type'] == 'nominal'
        assert meta_dict['matched_patterns'] == []
        assert meta_dict['confidence_score'] is None
        assert meta_dict['notes'] is None


class TestMergeThemeAndChartSpec:
    """Tests for the _merge_theme_and_chart_spec function."""

    def test_chart_spec_overrides_theme_top_level(self):
        """Test that chart-level top-level properties override theme defaults."""
        from altair.utils.core import _merge_theme_and_chart_spec

        theme_config = {"width": 500, "height": 400, "background": "#ffffff"}
        chart_spec = {"width": 800, "height": 600}

        result = _merge_theme_and_chart_spec(theme_config, chart_spec)

        assert result["width"] == 800
        assert result["height"] == 600
        assert result["background"] == "#ffffff"

    def test_config_deep_merge(self):
        """Test that config objects are deeply merged, not replaced."""
        from altair.utils.core import _merge_theme_and_chart_spec

        theme_config = {
            "config": {
                "view": {"continuousWidth": 300, "continuousHeight": 300},
                "axis": {"labelFontSize": 14, "titleFontSize": 16},
                "legend": {"labelFontSize": 12},
            }
        }
        chart_spec = {
            "config": {
                "axis": {"labelFontSize": 18, "titleColor": "blue"},
                "title": {"fontSize": 24},
            }
        }

        result = _merge_theme_and_chart_spec(theme_config, chart_spec)

        assert result["config"]["view"] == {"continuousWidth": 300, "continuousHeight": 300}
        assert result["config"]["axis"] == {
            "labelFontSize": 18,
            "titleFontSize": 16,
            "titleColor": "blue",
        }
        assert result["config"]["legend"] == {"labelFontSize": 12}
        assert result["config"]["title"] == {"fontSize": 24}

    def test_empty_theme_config(self):
        """Test with empty theme config."""
        from altair.utils.core import _merge_theme_and_chart_spec

        theme_config = {}
        chart_spec = {"width": 500, "config": {"axis": {"labelFontSize": 14}}}

        result = _merge_theme_and_chart_spec(theme_config, chart_spec)

        assert result == chart_spec

    def test_empty_chart_spec(self):
        """Test with empty chart spec."""
        from altair.utils.core import _merge_theme_and_chart_spec

        theme_config = {"width": 500, "height": 400}
        chart_spec = {}

        result = _merge_theme_and_chart_spec(theme_config, chart_spec)

        assert result == theme_config
        assert result is not theme_config

    def test_nested_config_deep_merge(self):
        """Test deeply nested config properties are merged correctly."""
        from altair.utils.core import _merge_theme_and_chart_spec

        theme_config = {
            "config": {
                "header": {
                    "titleFontSize": 14,
                    "labelFontSize": 12,
                    "titleFontWeight": "bold",
                }
            }
        }
        chart_spec = {
            "config": {
                "header": {
                    "titleFontSize": 16,
                    "titleColor": "red",
                }
            }
        }

        result = _merge_theme_and_chart_spec(theme_config, chart_spec)

        assert result["config"]["header"] == {
            "titleFontSize": 16,
            "labelFontSize": 12,
            "titleFontWeight": "bold",
            "titleColor": "red",
        }

    def test_non_map_values_override(self):
        """Test that non-dict values override completely."""
        from altair.utils.core import _merge_theme_and_chart_spec

        theme_config = {"config": {"background": "white", "font": "Arial"}}
        chart_spec = {"config": {"background": "transparent"}}

        result = _merge_theme_and_chart_spec(theme_config, chart_spec)

        assert result["config"]["background"] == "transparent"
        assert result["config"]["font"] == "Arial"

    def test_usermeta_preserved(self):
        """Test that usermeta from both theme and chart are preserved."""
        from altair.utils.core import _merge_theme_and_chart_spec

        theme_config = {"usermeta": {"embedOptions": {"theme": "dark"}}}
        chart_spec = {"usermeta": {"custom_key": "custom_value"}}

        result = _merge_theme_and_chart_spec(theme_config, chart_spec)

        assert result["usermeta"] == {"custom_key": "custom_value"}


class TestDeepMergeConfig:
    """Tests for the _deep_merge_config function."""

    def test_basic_merge(self):
        """Test basic merge of two config dicts."""
        from altair.utils.core import _deep_merge_config

        base = {"a": 1, "b": 2}
        override = {"b": 3, "c": 4}

        result = _deep_merge_config(base, override)

        assert result == {"a": 1, "b": 3, "c": 4}

    def test_nested_merge(self):
        """Test nested dict merge."""
        from altair.utils.core import _deep_merge_config

        base = {"outer": {"inner1": 1, "inner2": 2}}
        override = {"outer": {"inner2": 5, "inner3": 6}}

        result = _deep_merge_config(base, override)

        assert result == {"outer": {"inner1": 1, "inner2": 5, "inner3": 6}}

    def test_override_replaces_non_dict(self):
        """Test that override replaces non-dict values even if base is dict."""
        from altair.utils.core import _deep_merge_config

        base = {"key": {"nested": "value"}}
        override = {"key": "simple_value"}

        result = _deep_merge_config(base, override)

        assert result == {"key": "simple_value"}

    def test_deeply_nested(self):
        """Test multiple levels of nesting."""
        from altair.utils.core import _deep_merge_config

        base = {
            "level1": {
                "level2": {
                    "level3": {"value": 1, "preserved": "yes"},
                    "other": "preserved",
                }
            }
        }
        override = {
            "level1": {
                "level2": {
                    "level3": {"value": 2, "new": "added"},
                }
            }
        }

        result = _deep_merge_config(base, override)

        assert result == {
            "level1": {
                "level2": {
                    "level3": {"value": 2, "preserved": "yes", "new": "added"},
                    "other": "preserved",
                }
            }
        }

    def test_empty_override(self):
        """Test with empty override dict."""
        from altair.utils.core import _deep_merge_config

        base = {"a": 1, "b": 2}
        override = {}

        result = _deep_merge_config(base, override)

        assert result == {"a": 1, "b": 2}

    def test_empty_base(self):
        """Test with empty base dict."""
        from altair.utils.core import _deep_merge_config

        base = {}
        override = {"a": 1, "b": 2}

        result = _deep_merge_config(base, override)

        assert result == {"a": 1, "b": 2}
