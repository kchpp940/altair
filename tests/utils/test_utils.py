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
