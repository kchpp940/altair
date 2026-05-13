"""Utility routines."""

from __future__ import annotations

import contextvars
import dataclasses
import enum
import itertools
import json
import re
import sys
import traceback
import warnings
from collections.abc import Callable, Iterator, Mapping, MutableMapping
from copy import deepcopy
from itertools import groupby
from operator import itemgetter
from typing import (
    TYPE_CHECKING,
    Any,
    Concatenate,
    Literal,
    ParamSpec,
    TypeVar,
    cast,
    overload,
)

import jsonschema
import narwhals.stable.v1 as nw
from narwhals.stable.v1.dependencies import is_pandas_dataframe, is_polars_dataframe
from narwhals.stable.v1.typing import IntoDataFrame

from altair.utils.schemapi import SchemaBase, SchemaLike, Undefined

if sys.version_info >= (3, 12):
    from typing import Protocol, TypeAliasType, runtime_checkable
else:
    from typing_extensions import Protocol, TypeAliasType, runtime_checkable

if TYPE_CHECKING:
    import pandas as pd
    from narwhals.stable.v1.typing import IntoExpr

    from altair.utils._dfi_types import DataFrame as DfiDataFrame
    from altair.vegalite.v6.schema._typing import StandardType_T as InferredVegaLiteType

    _PandasDataFrameT = TypeVar("_PandasDataFrameT", bound="pd.DataFrame")

TIntoDataFrame = TypeVar("TIntoDataFrame", bound=IntoDataFrame)
T = TypeVar("T")
P = ParamSpec("P")
R = TypeVar("R")

WrapsFunc = TypeAliasType("WrapsFunc", Callable[..., R], type_params=(R,))
WrappedFunc = TypeAliasType("WrappedFunc", Callable[P, R], type_params=(P, R))
# NOTE: Requires stringized form to avoid `< (3, 11)` issues
# See: https://github.com/vega/altair/actions/runs/10667859416/job/29567290871?pr=3565
WrapsMethod = TypeAliasType(
    "WrapsMethod", "Callable[Concatenate[T, ...], R]", type_params=(T, R)
)
WrappedMethod = TypeAliasType(
    "WrappedMethod", Callable[Concatenate[T, P], R], type_params=(T, P, R)
)


@runtime_checkable
class DataFrameLike(Protocol):
    def __dataframe__(
        self, nan_as_null: bool = False, allow_copy: bool = True
    ) -> DfiDataFrame: ...


TYPECODE_MAP = {
    "ordinal": "O",
    "nominal": "N",
    "quantitative": "Q",
    "temporal": "T",
    "geojson": "G",
}

INV_TYPECODE_MAP = {v: k for k, v in TYPECODE_MAP.items()}


# aggregates from vega-lite version 4.6.0
AGGREGATES = [
    "argmax",
    "argmin",
    "average",
    "count",
    "distinct",
    "max",
    "mean",
    "median",
    "min",
    "missing",
    "product",
    "q1",
    "q3",
    "ci0",
    "ci1",
    "stderr",
    "stdev",
    "stdevp",
    "sum",
    "valid",
    "values",
    "variance",
    "variancep",
    "exponential",
    "exponentialb",
]

# window aggregates from vega-lite version 4.6.0
WINDOW_AGGREGATES = [
    "row_number",
    "rank",
    "dense_rank",
    "percent_rank",
    "cume_dist",
    "ntile",
    "lag",
    "lead",
    "first_value",
    "last_value",
    "nth_value",
]

# timeUnits from vega-lite version 4.17.0
TIMEUNITS = [
    "year",
    "quarter",
    "month",
    "week",
    "day",
    "dayofyear",
    "date",
    "hours",
    "minutes",
    "seconds",
    "milliseconds",
    "yearquarter",
    "yearquartermonth",
    "yearmonth",
    "yearmonthdate",
    "yearmonthdatehours",
    "yearmonthdatehoursminutes",
    "yearmonthdatehoursminutesseconds",
    "yearweek",
    "yearweekday",
    "yearweekdayhours",
    "yearweekdayhoursminutes",
    "yearweekdayhoursminutesseconds",
    "yeardayofyear",
    "quartermonth",
    "monthdate",
    "monthdatehours",
    "monthdatehoursminutes",
    "monthdatehoursminutesseconds",
    "weekday",
    "weeksdayhours",
    "weekdayhours",
    "weekdayhoursminutes",
    "weekdayhoursminutesseconds",
    "dayhours",
    "dayhoursminutes",
    "dayhoursminutesseconds",
    "hoursminutes",
    "hoursminutesseconds",
    "minutesseconds",
    "secondsmilliseconds",
    "utcyear",
    "utcquarter",
    "utcmonth",
    "utcweek",
    "utcday",
    "utcdayofyear",
    "utcdate",
    "utchours",
    "utcminutes",
    "utcseconds",
    "utcmilliseconds",
    "utcyearquarter",
    "utcyearquartermonth",
    "utcyearmonth",
    "utcyearmonthdate",
    "utcyearmonthdatehours",
    "utcyearmonthdatehoursminutes",
    "utcyearmonthdatehoursminutesseconds",
    "utcyearweek",
    "utcyearweekday",
    "utcyearweekdayhours",
    "utcyearweekdayhoursminutes",
    "utcyearweekdayhoursminutesseconds",
    "utcyeardayofyear",
    "utcquartermonth",
    "utcmonthdate",
    "utcmonthdatehours",
    "utcmonthdatehoursminutes",
    "utcmonthdatehoursminutesseconds",
    "utcweekday",
    "utcweekdayhours",
    "utcweekdayhoursminutes",
    "utcweekdayhoursminutesseconds",
    "utcdayhours",
    "utcdayhoursminutes",
    "utcdayhoursminutesseconds",
    "utchoursminutes",
    "utchoursminutesseconds",
    "utcminutesseconds",
    "utcsecondsmilliseconds",
]

VALID_TYPECODES = list(itertools.chain(iter(TYPECODE_MAP), iter(INV_TYPECODE_MAP)))

SHORTHAND_UNITS = {
    "field": "(?P<field>.*)",
    "type": "(?P<type>{})".format("|".join(VALID_TYPECODES)),
    "agg_count": "(?P<aggregate>count)",
    "op_count": "(?P<op>count)",
    "aggregate": "(?P<aggregate>{})".format("|".join(AGGREGATES)),
    "window_op": "(?P<op>{})".format("|".join(AGGREGATES + WINDOW_AGGREGATES)),
    "timeUnit": "(?P<timeUnit>{})".format("|".join(TIMEUNITS)),
}

SHORTHAND_KEYS: frozenset[Literal["field", "aggregate", "type", "timeUnit"]] = (
    frozenset(("field", "aggregate", "type", "timeUnit"))
)


class DateInferenceMode(enum.Enum):
    """
    Date inference mode for string date fields.
    
    - DISABLED: Never infer dates from string fields. All string fields will be nominal.
    - STRICT: Only infer dates when all values match well-defined unambiguous formats.
      This is the most conservative approach to avoid false positives.
    - LOOSE: Infer dates more liberally, accepting more formats including some that
      could be ambiguous. This increases the risk of false positives.
    """
    
    DISABLED = "disabled"
    STRICT = "strict"
    LOOSE = "loose"


DEFAULT_DATE_INFERENCE_MODE = DateInferenceMode.STRICT
DATE_INFERENCE_MODE_DISABLED = DateInferenceMode.DISABLED
DATE_INFERENCE_MODE_STRICT = DateInferenceMode.STRICT
DATE_INFERENCE_MODE_LOOSE = DateInferenceMode.LOOSE


class _DataInferenceConfigStack:
    """
    Stack-based manager for date inference mode configuration.
    
    Uses a list as a stack to support context-manager-based overrides.
    Global default is at index 0; context managers push/pop additional entries.
    Only the date_inference_mode is stored globally; metadata_store is
    always per-call and passed through context.
    """
    
    def __init__(self) -> None:
        self._mode_stack: list[DateInferenceMode] = [DEFAULT_DATE_INFERENCE_MODE]
    
    def get_active_mode(self) -> DateInferenceMode:
        """Get the currently active date inference mode (top of stack)."""
        return self._mode_stack[-1]
    
    def set_default(self, mode: DateInferenceMode) -> None:
        """Set the global default date inference mode (bottom of stack)."""
        self._mode_stack[0] = mode
    
    def reset_default(self) -> None:
        """Reset the global default to STRICT mode."""
        self._mode_stack[0] = DEFAULT_DATE_INFERENCE_MODE
    
    def push(self, mode: DateInferenceMode) -> None:
        """Push a new mode onto the stack (for context managers)."""
        self._mode_stack.append(mode)
    
    def pop(self) -> DateInferenceMode:
        """Pop the top mode from the stack (for context managers)."""
        if len(self._mode_stack) <= 1:
            raise RuntimeError("Cannot pop the default mode from the stack")
        return self._mode_stack.pop()


_date_inference_stack = _DataInferenceConfigStack()

_inference_metadata_store_var: contextvars.ContextVar[
    dict[str, TypeInferenceMetadata] | None
] = contextvars.ContextVar("inference_metadata_store", default=None)


def get_active_date_inference_mode(
    context: dict[str, Any] | None = None,
) -> DateInferenceMode:
    """
    Get the active date inference mode.
    
    Respects context overrides if provided; otherwise returns the global mode.
    
    Parameters
    ----------
    context : dict, optional
        A context dictionary that may contain 'date_inference_mode' key.
    
    Returns
    -------
    DateInferenceMode
        The active date inference mode.
    """
    if context is not None:
        explicit = context.get("date_inference_mode")
        if explicit is not None:
            if isinstance(explicit, str):
                return DateInferenceMode(explicit)
            return explicit
    return _date_inference_stack.get_active_mode()


def get_active_metadata_store(
    context: dict[str, Any] | None = None,
) -> dict[str, TypeInferenceMetadata] | None:
    """
    Get the active metadata store.
    
    Checks in this order:
    1. Explicit 'inference_metadata_store' in context dict
    2. ContextVar set by capture_inference_metadata()
    3. None (no metadata collection)
    
    Parameters
    ----------
    context : dict, optional
        A context dictionary that may contain 'inference_metadata_store' key.
    
    Returns
    -------
    dict[str, TypeInferenceMetadata] | None
        The metadata store if available, otherwise None.
    """
    if context is not None:
        explicit = context.get("inference_metadata_store")
        if explicit is not None:
            return explicit
    return _inference_metadata_store_var.get()


def set_date_inference_mode(mode: DateInferenceMode | str) -> None:
    """
    Set the global default date inference mode.
    
    Parameters
    ----------
    mode : DateInferenceMode or str
        One of: 'disabled', 'strict', 'loose', or the corresponding enum value.
    
    Examples
    --------
    >>> import altair as alt
    >>> alt.set_date_inference_mode('loose')
    >>> alt.set_date_inference_mode(alt.DateInferenceMode.DISABLED)
    """
    if isinstance(mode, str):
        mode = DateInferenceMode(mode)
    _date_inference_stack.set_default(mode)


def reset_date_inference_mode() -> None:
    """
    Reset the global date inference mode to the default (STRICT).
    """
    _date_inference_stack.reset_default()


def enable_date_inference_strict():
    """
    Context manager to enable strict date inference mode.
    
    In this mode, only unambiguous date formats (e.g., YYYY-MM-DD) are
    recognized. This is the default behavior.
    
    Yields
    ------
    DateInferenceMode
        The active mode (STRICT).
    
    Examples
    --------
    >>> import altair as alt
    >>> with alt.enable_date_inference_strict():
    ...     # Charts created here use strict mode
    ...     pass
    """
    from contextlib import contextmanager
    
    @contextmanager
    def _context():
        _date_inference_stack.push(DateInferenceMode.STRICT)
        try:
            yield DateInferenceMode.STRICT
        finally:
            _date_inference_stack.pop()
    
    return _context()


def enable_date_inference_loose():
    """
    Context manager to enable loose date inference mode.
    
    In this mode, additional potentially ambiguous formats are recognized,
    including DD-MM-YYYY, DD.MM.YYYY, and YYYYMMDD. This increases the risk
    of false positives (e.g., mistaking version numbers or IDs for dates).
    
    Yields
    ------
    DateInferenceMode
        The active mode (LOOSE).
    
    Examples
    --------
    >>> import altair as alt
    >>> with alt.enable_date_inference_loose():
    ...     # Charts created here use loose mode
    ...     pass
    """
    from contextlib import contextmanager
    
    @contextmanager
    def _context():
        _date_inference_stack.push(DateInferenceMode.LOOSE)
        try:
            yield DateInferenceMode.LOOSE
        finally:
            _date_inference_stack.pop()
    
    return _context()


def disable_date_inference():
    """
    Context manager to disable automatic date inference.
    
    In this mode, no string fields are automatically inferred as temporal.
    Users must explicitly specify the type as 'temporal' or ':T'.
    
    Yields
    ------
    DateInferenceMode
        The active mode (DISABLED).
    
    Examples
    --------
    >>> import altair as alt
    >>> with alt.disable_date_inference():
    ...     # Charts created here never auto-infer dates
    ...     pass
    """
    from contextlib import contextmanager
    
    @contextmanager
    def _context():
        _date_inference_stack.push(DateInferenceMode.DISABLED)
        try:
            yield DateInferenceMode.DISABLED
        finally:
            _date_inference_stack.pop()
    
    return _context()


def capture_inference_metadata():
    """
    Context manager to capture type inference metadata for the enclosed scope.
    
    This context manager creates a fresh metadata store for each use,
    ensuring no cross-contamination between calls. Uses contextvars to
    safely work with both synchronous and async code.
    
    Yields
    ------
    dict[str, TypeInferenceMetadata]
        A reference to the metadata store that will be populated during
        to_dict() calls within this context.
    
    Examples
    --------
    >>> import altair as alt
    >>> import pandas as pd
    >>> df = pd.DataFrame({'date': ['2020-01-01', '2020-01-02'], 'val': [1, 2]})
    >>> chart = alt.Chart(df).mark_point().encode(x='date', y='val')
    >>> with alt.capture_inference_metadata() as metadata:
    ...     spec = chart.to_dict()
    >>> print(metadata.keys())  # ['date', 'val']
    >>> print(metadata['date'].inferred_type)  # 'temporal'
    
    Notes
    -----
    Metadata is only captured for fields where type inference actually
    occurs (i.e., when the user doesn't explicitly specify the type).
    Multiple nested calls each get their own isolated metadata store.
    """
    from contextlib import contextmanager
    
    @contextmanager
    def _context():
        metadata_store: dict[str, TypeInferenceMetadata] = {}
        token = _inference_metadata_store_var.set(metadata_store)
        try:
            yield metadata_store
        finally:
            _inference_metadata_store_var.reset(token)
    
    return _context()


@dataclasses.dataclass
class TypeInferenceMetadata:
    """
    Metadata tracking the source and reasoning behind type inference.
    
    This information can be preserved in generated specs for debugging and
    traceability purposes.
    """
    
    inferred_type: str
    inference_mode: str
    inference_source: str
    matched_patterns: list[str] = dataclasses.field(default_factory=list)
    confidence_score: float | None = None
    notes: str | None = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "inferred_type": self.inferred_type,
            "inference_mode": self.inference_mode,
            "inference_source": self.inference_source,
            "matched_patterns": self.matched_patterns,
            "confidence_score": self.confidence_score,
            "notes": self.notes,
        }


def _has_explicit_date_structure(value: Any) -> bool:
    """
    Check if a string value has an explicit date structure (strict mode).
    
    Returns True only for formats that are clearly intended as dates,
    not for ambiguous formats that could be IDs, version numbers, etc.
    
    Explicit date structures include:
    - YYYY-MM-DD or YYYY/MM/DD (with 4-digit year)
    - ISO 8601 format with T separator
    - Month names (Jan, Feb, etc.)
    
    Explicitly excluded:
    - Pure numbers (could be years, but also IDs)
    - Ambiguous formats like DD-MM-YYYY vs MM-DD-YYYY
    - Locale-dependent formats like DD.MM.YYYY
    """
    if not isinstance(value, str):
        return False

    value = value.strip()
    if not value:
        return False

    patterns = [
        r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[ T].*)?$',
        r'^\d{4}-\d{2}-\d{2}T',
        r'.*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*.*\d{4}.*',
    ]

    for pattern in patterns:
        if re.match(pattern, value, re.IGNORECASE):
            return True

    return False


def _has_loose_date_structure(value: Any) -> bool:
    """
    Check if a string value has a date-like structure (loose mode).
    
    This is more permissive than _has_explicit_date_structure and accepts
    additional formats that could be ambiguous in some contexts.
    
    In addition to strict mode patterns, this includes:
    - DD-MM-YYYY / DD/MM/YYYY / DD.MM.YYYY (day-first with 4-digit year)
    - 8-digit numbers that could be YYYYMMDD
    - ISO-like formats with spaces instead of T
    """
    if not isinstance(value, str):
        return False

    value = value.strip()
    if not value:
        return False

    if _has_explicit_date_structure(value):
        return True

    loose_patterns = [
        r'^\d{1,2}[-/.]\d{1,2}[-/.]\d{4}(?:[ T].*)?$',
        r'^\d{8}$',
    ]

    for pattern in loose_patterns:
        if re.match(pattern, value, re.IGNORECASE):
            return True

    return False


def _is_date_like(
    data: Any,
    mode: DateInferenceMode = DEFAULT_DATE_INFERENCE_MODE,
) -> tuple[bool, TypeInferenceMetadata | None]:
    """
    Check if data contains date-like values using configurable heuristics.
    
    Parameters
    ----------
    data : Any
        The data to check for date-like values.
    mode : DateInferenceMode
        The inference mode to use:
        - DISABLED: Always returns False
        - STRICT: Only match unambiguous formats (default)
        - LOOSE: Match additional potentially ambiguous formats
    
    Returns
    -------
    tuple[bool, TypeInferenceMetadata | None]
        A tuple of (is_date_like, metadata). Metadata contains traceable
        information about the inference decision.
    """
    import pandas as pd

    if mode == DateInferenceMode.DISABLED:
        return False, TypeInferenceMetadata(
            inferred_type="nominal",
            inference_mode=mode.value,
            inference_source="date_inference_disabled",
            notes="Automatic date inference is disabled",
        )

    non_null = [x for x in data if pd.notna(x)]
    if not non_null:
        return False, None

    non_empty = [x for x in non_null if x != ""]
    if not non_empty:
        return False, None

    structure_check = (
        _has_loose_date_structure
        if mode == DateInferenceMode.LOOSE
        else _has_explicit_date_structure
    )

    matched_patterns: list[str] = []
    for v in non_empty:
        if structure_check(v):
            if _has_explicit_date_structure(v):
                if v.strip().startswith(("20", "19")) and len(v) >= 4:
                    matched_patterns.append("YYYY-MM-DD or similar")
                elif "T" in v or "t" in v:
                    matched_patterns.append("ISO 8601 with T separator")
                else:
                    matched_patterns.append("Month name with year")
            elif mode == DateInferenceMode.LOOSE:
                matched_patterns.append("Loose format (DD-MM-YYYY or YYYYMMDD)")

    if not all(structure_check(v) for v in non_empty):
        return False, TypeInferenceMetadata(
            inferred_type="nominal",
            inference_mode=mode.value,
            inference_source="structure_check_failed",
            notes="Not all values have date-like structure",
        )

    try:
        parsed = pd.to_datetime(non_null, errors="raise")
        if pd.isna(parsed).all():
            return False, TypeInferenceMetadata(
                inferred_type="nominal",
                inference_mode=mode.value,
                inference_source="all_parsed_as_nat",
                notes="All values parsed as NaT",
            )
        return True, TypeInferenceMetadata(
            inferred_type="temporal",
            inference_mode=mode.value,
            inference_source="string_pattern_match_and_pandas_parse",
            matched_patterns=list(set(matched_patterns)),
            confidence_score=0.9 if mode == DateInferenceMode.STRICT else 0.7,
        )
    except (ValueError, TypeError):
        return False, TypeInferenceMetadata(
            inferred_type="nominal",
            inference_mode=mode.value,
            inference_source="pandas_parse_failed",
            notes="Pandas failed to parse values as dates",
        )


def infer_vegalite_type_for_pandas(
    data: Any,
    date_inference_mode: DateInferenceMode = DEFAULT_DATE_INFERENCE_MODE,
    return_metadata: bool = False,
) -> (
    InferredVegaLiteType
    | tuple[InferredVegaLiteType, list[Any]]
    | tuple[InferredVegaLiteType, list[Any], TypeInferenceMetadata]
    | tuple[InferredVegaLiteType, TypeInferenceMetadata]
):
    """
    From an array-like input, infer the correct vega typecode.

    ('ordinal', 'nominal', 'quantitative', or 'temporal').

    Parameters
    ----------
    data: Any
    date_inference_mode: DateInferenceMode
        The mode to use when inferring dates from string values.
        Default is STRICT (conservative, no false positives).
    return_metadata: bool
        If True, returns a tuple including TypeInferenceMetadata.
        Default is False for backward compatibility.
    
    Returns
    -------
    InferredVegaLiteType | tuple[...]
        Returns either just the inferred type, or a tuple that may include:
        - For ordinal types: (type, categories)
        - With metadata: (type, [categories], metadata)
        Metadata contains traceable information about how the type was inferred.
    """
    from pandas.api.types import infer_dtype

    typ = infer_dtype(data, skipna=False)
    metadata: TypeInferenceMetadata | None = None
    result: InferredVegaLiteType | tuple[InferredVegaLiteType, list[Any]]

    if typ in {
        "floating",
        "mixed-integer-float",
        "integer",
        "mixed-integer",
        "complex",
        "integer-na",
    }:
        result = "quantitative"
        metadata = TypeInferenceMetadata(
            inferred_type="quantitative",
            inference_mode=date_inference_mode.value,
            inference_source="pandas_dtype_numeric",
            notes=f"Inferred from pandas dtype: {typ}",
        )
    elif typ == "categorical" and hasattr(data, "cat") and data.cat.ordered:
        result = ("ordinal", data.cat.categories.tolist())
        metadata = TypeInferenceMetadata(
            inferred_type="ordinal",
            inference_mode=date_inference_mode.value,
            inference_source="pandas_categorical_ordered",
            notes="Inferred from ordered categorical pandas dtype",
        )
    elif typ in {"string", "bytes", "categorical", "boolean", "mixed", "unicode"}:
        if typ in {"string", "mixed", "unicode"}:
            is_date, date_metadata = _is_date_like(data, mode=date_inference_mode)
            if is_date:
                result = "temporal"
                metadata = date_metadata
            else:
                result = "nominal"
                metadata = date_metadata
        else:
            result = "nominal"
            metadata = TypeInferenceMetadata(
                inferred_type="nominal",
                inference_mode=date_inference_mode.value,
                inference_source=f"pandas_dtype_{typ}",
                notes=f"Inferred from pandas dtype: {typ}",
            )
    elif typ in {
        "datetime",
        "datetime64",
        "timedelta",
        "timedelta64",
        "date",
        "time",
        "period",
    }:
        result = "temporal"
        metadata = TypeInferenceMetadata(
            inferred_type="temporal",
            inference_mode=date_inference_mode.value,
            inference_source="pandas_dtype_temporal",
            notes=f"Inferred from native pandas datetime-like dtype: {typ}",
        )
    else:
        warnings.warn(
            f"I don't know how to infer vegalite type from '{typ}'.  "
            "Defaulting to nominal.",
            stacklevel=1,
        )
        result = "nominal"
        metadata = TypeInferenceMetadata(
            inferred_type="nominal",
            inference_mode=date_inference_mode.value,
            inference_source="fallback",
            notes=f"Unknown pandas dtype '{typ}', defaulting to nominal",
        )
    
    if return_metadata and metadata is not None:
        if isinstance(result, tuple):
            return result[0], result[1], metadata
        else:
            return result, metadata
    else:
        return result


def merge_props_geom(feat: dict[str, Any]) -> dict[str, Any]:
    """
    Merge properties with geometry.

    * Overwrites 'type' and 'geometry' entries if existing.
    """
    geom = {k: feat[k] for k in ("type", "geometry")}
    try:
        feat["properties"].update(geom)
        props_geom = feat["properties"]
    except (AttributeError, KeyError):
        # AttributeError when 'properties' equals None
        # KeyError when 'properties' is non-existing
        props_geom = geom

    return props_geom


def sanitize_geo_interface(geo: MutableMapping[Any, Any]) -> dict[str, Any]:
    """
    Sanitize a geo_interface to prepare it for serialization.

    * Make a copy
    * Convert type array or _Array to list
    * Convert tuples to lists (using json.loads/dumps)
    * Merge properties with geometry
    """
    geo = deepcopy(geo)

    # convert type _Array or array to list
    for key in geo:
        if str(type(geo[key]).__name__).startswith(("_Array", "array")):
            geo[key] = geo[key].tolist()

    # convert (nested) tuples to lists
    geo_dct: dict = json.loads(json.dumps(geo))

    # sanitize features
    if geo_dct["type"] == "FeatureCollection":
        geo_dct = geo_dct["features"]
        if len(geo_dct) > 0:
            for idx, feat in enumerate(geo_dct):
                geo_dct[idx] = merge_props_geom(feat)
    elif geo_dct["type"] == "Feature":
        geo_dct = merge_props_geom(geo_dct)
    else:
        geo_dct = {"type": "Feature", "geometry": geo_dct}

    return geo_dct


def numpy_is_subtype(dtype: Any, subtype: Any) -> bool:
    # This is only called on `numpy` inputs, so it's safe to import it here.
    import numpy as np

    try:
        return cast("bool", np.issubdtype(dtype, subtype))
    except (NotImplementedError, TypeError):
        return False


def sanitize_pandas_dataframe(df: _PandasDataFrameT) -> _PandasDataFrameT:  # noqa: C901
    """
    Sanitize a DataFrame to prepare it for serialization.

    * Make a copy
    * Convert RangeIndex columns to strings
    * Raise ValueError if column names are not strings
    * Raise ValueError if it has a hierarchical index.
    * Convert categoricals to strings.
    * Convert np.bool_ dtypes to Python bool objects
    * Convert np.int dtypes to Python int objects
    * Convert floats to objects and replace NaNs/infs with None.
    * Convert DateTime dtypes into appropriate string representations
    * Convert Nullable integers to objects and replace NaN with None
    * Convert Nullable boolean to objects and replace NaN with None
    * convert dedicated string column to objects and replace NaN with None
    * Raise a ValueError for TimeDelta dtypes
    """
    # This is safe to import here, as this function is only called on pandas input.
    # NumPy is a required dependency of pandas so is also safe to import.
    import numpy as np
    import pandas as pd

    df = cast("_PandasDataFrameT", df.copy())

    if isinstance(df.columns, pd.RangeIndex):
        df.columns = df.columns.astype(str)

    for col_name in df.columns:
        if not isinstance(col_name, str):
            msg = (
                f"Dataframe contains invalid column name: {col_name!r}. "
                "Column names must be strings"
            )
            raise ValueError(msg)

    if isinstance(df.index, pd.MultiIndex):
        msg = "Hierarchical indices not supported"
        raise ValueError(msg)
    if isinstance(df.columns, pd.MultiIndex):
        msg = "Hierarchical indices not supported"
        raise ValueError(msg)

    def to_list_if_array(val):
        if isinstance(val, np.ndarray):
            return val.tolist()
        else:
            return val

    for dtype_item in df.dtypes.items():
        # We know that the column names are strings from the isinstance check
        # further above but mypy thinks it is of type Hashable and therefore does not
        # let us assign it to the col_name variable which is already of type str.
        col_name = cast("str", dtype_item[0])
        dtype = dtype_item[1]
        dtype_name = str(dtype)
        if dtype_name == "category":
            # Work around bug in to_json for categorical types in older versions
            # of pandas as they do not properly convert NaN values to null in to_json.
            # We can probably remove this part once we require pandas >= 1.0
            col = df[col_name].astype(object)
            df[col_name] = col.where(col.notnull(), None)
        elif dtype_name in ("string", "str"):
            # dedicated string datatype (since 1.0)
            # https://pandas.pydata.org/pandas-docs/version/1.0.0/whatsnew/v1.0.0.html#dedicated-string-data-type
            col = df[col_name].astype(object)
            df[col_name] = col.where(col.notnull(), None)
        elif dtype_name == "bool":
            # convert numpy bools to objects; np.bool is not JSON serializable
            df[col_name] = df[col_name].astype(object)
        elif dtype_name == "boolean":
            # dedicated boolean datatype (since 1.0)
            # https://pandas.io/docs/user_guide/boolean.html
            col = df[col_name].astype(object)
            df[col_name] = col.where(col.notnull(), None)
        elif dtype_name.startswith(("datetime", "timestamp")):
            # Convert datetimes to strings. This needs to be a full ISO string
            # with time, which is why we cannot use ``col.astype(str)``.
            # This is because Javascript parses date-only times in UTC, but
            # parses full ISO-8601 dates as local time, and dates in Vega and
            # Vega-Lite are displayed in local time by default.
            # (see https://github.com/vega/altair/issues/1027)
            col = df[col_name]
            df[col_name] = col.apply(
                lambda x: x.isoformat() if pd.notna(x) else None
            )
        elif dtype_name.startswith("timedelta"):
            msg = (
                f'Field "{col_name}" has type "{dtype}" which is '
                "not supported by Altair. Please convert to "
                "either a timestamp or a numerical value."
                ""
            )
            raise ValueError(msg)
        elif dtype_name.startswith("geometry"):
            # geopandas >=0.6.1 uses the dtype geometry. Continue here
            # otherwise it will give an error on np.issubdtype(dtype, np.integer)
            continue
        elif (
            dtype_name
            in {
                "Int8",
                "Int16",
                "Int32",
                "Int64",
                "UInt8",
                "UInt16",
                "UInt32",
                "UInt64",
                "Float32",
                "Float64",
            }
        ):  # nullable integer datatypes (since 24.0) and nullable float datatypes (since 1.2.0)
            # https://pandas.pydata.org/pandas-docs/version/0.25/whatsnew/v0.24.0.html#optional-integer-na-support
            col = df[col_name].astype(object)
            df[col_name] = col.where(col.notnull(), None)
        elif numpy_is_subtype(dtype, np.integer):
            # convert integers to objects; np.int is not JSON serializable
            df[col_name] = df[col_name].astype(object)
        elif numpy_is_subtype(dtype, np.floating):
            # For floats, convert to Python float: np.float is not JSON serializable
            # Also convert NaN/inf values to null, as they are not JSON serializable
            col = df[col_name]
            bad_values = col.isnull() | np.isinf(col)
            df[col_name] = col.astype(object).where(~bad_values, None)
        elif dtype == object:  # noqa: E721
            # Convert numpy arrays saved as objects to lists
            # Arrays are not JSON serializable
            col = df[col_name].astype(object).apply(to_list_if_array)
            df[col_name] = col.where(col.notnull(), None)
    return df


def sanitize_narwhals_dataframe(
    data: nw.DataFrame[TIntoDataFrame],
) -> nw.DataFrame[TIntoDataFrame]:
    """Sanitize narwhals.DataFrame for JSON serialization."""
    schema = data.schema
    columns: list[IntoExpr] = []
    # See https://github.com/vega/altair/issues/1027 for why this is necessary.
    local_iso_fmt_string = "%Y-%m-%dT%H:%M:%S"
    is_polars = is_polars_dataframe(data.to_native())
    for name, dtype in schema.items():
        if dtype == nw.Date and is_polars:
            # Polars doesn't allow formatting `Date` with time directives.
            # The date -> datetime cast is extremely fast compared with `to_string`
            columns.append(
                nw.col(name).cast(nw.Datetime).dt.to_string(local_iso_fmt_string)
            )
        elif dtype == nw.Date:
            columns.append(nw.col(name).dt.to_string(local_iso_fmt_string))
        elif dtype == nw.Datetime:
            # Preserve timezone information when present so Vega-Lite can disambiguate
            # repeated local times during DST transitions.
            fmt = f"{local_iso_fmt_string}%.f"
            if getattr(dtype, "time_zone", None) is not None:
                fmt = f"{fmt}%z"
            columns.append(nw.col(name).dt.to_string(fmt))
        elif dtype == nw.Duration:
            msg = (
                f'Field "{name}" has type "{dtype}" which is '
                "not supported by Altair. Please convert to "
                "either a timestamp or a numerical value."
                ""
            )
            raise ValueError(msg)
        else:
            columns.append(name)
    return data.select(columns)


def to_eager_narwhals_dataframe(data: IntoDataFrame) -> nw.DataFrame[Any]:
    """
    Wrap `data` in `narwhals.DataFrame`.

    If `data` is not supported by Narwhals, but it is convertible
    to a PyArrow table, then first convert to a PyArrow Table,
    and then wrap in `narwhals.DataFrame`.
    """
    data_nw = nw.from_native(data, eager_or_interchange_only=True)
    if nw.get_level(data_nw) == "interchange":
        # If Narwhals' support for `data`'s class is only metadata-level, then we
        # use the interchange protocol to convert to a PyArrow Table.
        from altair.utils.data import arrow_table_from_dfi_dataframe

        pa_table = arrow_table_from_dfi_dataframe(data)  # type: ignore[arg-type]
        data_nw = nw.from_native(pa_table, eager_only=True)
    return data_nw


def parse_shorthand(  # noqa: C901
    shorthand: dict[str, Any] | str,
    data: IntoDataFrame | None = None,
    parse_aggregates: bool = True,
    parse_window_ops: bool = False,
    parse_timeunits: bool = True,
    parse_types: bool = True,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    General tool to parse shorthand values.

    These are of the form:

    - "col_name"
    - "col_name:O"
    - "average(col_name)"
    - "average(col_name):O"

    Optionally, a dataframe may be supplied, from which the type
    will be inferred if not specified in the shorthand.

    Parameters
    ----------
    shorthand : dict or string
        The shorthand representation to be parsed
    data : DataFrame, optional
        If specified and of type DataFrame, then use these values to infer the
        column type if not provided by the shorthand.
    parse_aggregates : boolean
        If True (default), then parse aggregate functions within the shorthand.
    parse_window_ops : boolean
        If True then parse window operations within the shorthand (default:False)
    parse_timeunits : boolean
        If True (default), then parse timeUnits from within the shorthand
    parse_types : boolean
        If True (default), then parse typecodes within the shorthand
    context : dict, optional
        A context dictionary that may contain:
        - 'date_inference_mode': DateInferenceMode or str
        - 'inference_metadata_store': dict to collect inference metadata

    Returns
    -------
    attrs : dict
        a dictionary of attributes extracted from the shorthand

    Examples
    --------
    >>> import pandas as pd
    >>> data = pd.DataFrame({"foo": ["A", "B", "A", "B"], "bar": [1, 2, 3, 4]})

    >>> parse_shorthand("name") == {"field": "name"}
    True

    >>> parse_shorthand("name:Q") == {"field": "name", "type": "quantitative"}
    True

    >>> parse_shorthand("average(col)") == {"aggregate": "average", "field": "col"}
    True

    >>> parse_shorthand("foo:O") == {"field": "foo", "type": "ordinal"}
    True

    >>> parse_shorthand("min(foo):Q") == {
    ...     "aggregate": "min",
    ...     "field": "foo",
    ...     "type": "quantitative",
    ... }
    True

    >>> parse_shorthand("month(col)") == {
    ...     "field": "col",
    ...     "timeUnit": "month",
    ...     "type": "temporal",
    ... }
    True

    >>> parse_shorthand("year(col):O") == {
    ...     "field": "col",
    ...     "timeUnit": "year",
    ...     "type": "ordinal",
    ... }
    True

    >>> parse_shorthand("foo", data) == {"field": "foo", "type": "nominal"}
    True

    >>> parse_shorthand("bar", data) == {"field": "bar", "type": "quantitative"}
    True

    >>> parse_shorthand("bar:O", data) == {"field": "bar", "type": "ordinal"}
    True

    >>> parse_shorthand("sum(bar)", data) == {
    ...     "aggregate": "sum",
    ...     "field": "bar",
    ...     "type": "quantitative",
    ... }
    True

    >>> parse_shorthand("count()", data) == {
    ...     "aggregate": "count",
    ...     "type": "quantitative",
    ... }
    True
    """
    from altair.utils.data import is_data_type

    if not shorthand:
        return {}

    patterns = []

    if parse_aggregates:
        patterns.extend([r"{agg_count}\(\)"])
        patterns.extend([r"{aggregate}\({field}\)"])
    if parse_window_ops:
        patterns.extend([r"{op_count}\(\)"])
        patterns.extend([r"{window_op}\({field}\)"])
    if parse_timeunits:
        patterns.extend([r"{timeUnit}\({field}\)"])

    patterns.extend([r"{field}"])

    if parse_types:
        patterns = list(itertools.chain(*((p + ":{type}", p) for p in patterns)))

    regexps = (
        re.compile(r"\A" + p.format(**SHORTHAND_UNITS) + r"\Z", re.DOTALL)
        for p in patterns
    )

    # find matches depending on valid fields passed
    if isinstance(shorthand, dict):
        attrs = shorthand
    else:
        attrs = next(
            exp.match(shorthand).groupdict()  # type: ignore[union-attr]
            for exp in regexps
            if exp.match(shorthand) is not None
        )

    # Handle short form of the type expression
    if "type" in attrs:
        attrs["type"] = INV_TYPECODE_MAP.get(attrs["type"], attrs["type"])

    # counts are quantitative by default
    if attrs == {"aggregate": "count"}:
        attrs["type"] = "quantitative"

    # times are temporal by default
    if "timeUnit" in attrs and "type" not in attrs:
        attrs["type"] = "temporal"

    # if data is specified and type is not, infer type from data
    if "type" not in attrs and is_data_type(data):
        unescaped_field = attrs["field"].replace("\\", "")
        data_nw = nw.from_native(data, eager_or_interchange_only=True)
        schema = data_nw.schema
        if unescaped_field in schema:
            mode = get_active_date_inference_mode(context)
            active_store = get_active_metadata_store(context)
            column = data_nw[unescaped_field]
            if schema[unescaped_field] in {
                nw.Object,
                nw.Unknown,
            } and is_pandas_dataframe(data_nw.to_native()):
                inference_result = infer_vegalite_type_for_pandas(
                    column.to_native(), date_inference_mode=mode, return_metadata=True
                )
            else:
                inference_result = infer_vegalite_type_for_narwhals(
                    column, date_inference_mode=mode, return_metadata=True
                )
            
            type_result: str = ""
            metadata: TypeInferenceMetadata | None = None
            
            if isinstance(inference_result, tuple):
                if len(inference_result) == 3:
                    type_result, sort_val, metadata = inference_result
                    attrs["sort"] = sort_val
                elif len(inference_result) == 2:
                    first, second = inference_result
                    if isinstance(second, TypeInferenceMetadata):
                        type_result = first
                        metadata = second
                    elif isinstance(second, list):
                        type_result = first
                        attrs["sort"] = second
                    else:
                        type_result = first
                else:
                    type_result = inference_result
            else:
                type_result = inference_result
            
            attrs["type"] = type_result
            if metadata is not None and active_store is not None:
                active_store[unescaped_field] = metadata

    # If an unescaped colon is still present, it's often due to an incorrect data type specification
    # but could also be due to using a column name with ":" in it.
    if (
        "field" in attrs
        and ":" in attrs["field"]
        and attrs["field"][attrs["field"].rfind(":") - 1] != "\\"
    ):
        raise ValueError(
            '"{}" '.format(attrs["field"].split(":")[-1])
            + "is not one of the valid encoding data types: {}.".format(
                ", ".join(TYPECODE_MAP.values())
            )
            + "\nFor more details, see https://altair-viz.github.io/user_guide/encodings/index.html#encoding-data-types. "
            + "If you are trying to use a column name that contains a colon, "
            + 'prefix it with a backslash; for example "column\\:name" instead of "column:name".'
        )
    return attrs


def _is_date_like_narwhals(
    column: nw.Series,
    mode: DateInferenceMode = DEFAULT_DATE_INFERENCE_MODE,
) -> tuple[bool, TypeInferenceMetadata | None]:
    """
    Check if a narwhals column contains date-like values using configurable heuristics.
    
    Parameters
    ----------
    column : nw.Series
        The narwhals series to check.
    mode : DateInferenceMode
        The inference mode to use (DISABLED, STRICT, or LOOSE).
    
    Returns
    -------
    tuple[bool, TypeInferenceMetadata | None]
        A tuple of (is_date_like, metadata).
    """
    import pandas as pd

    if mode == DateInferenceMode.DISABLED:
        return False, TypeInferenceMetadata(
            inferred_type="nominal",
            inference_mode=mode.value,
            inference_source="date_inference_disabled",
            notes="Automatic date inference is disabled",
        )

    non_null = column.drop_nulls()
    if non_null.is_empty():
        return False, None

    non_null_list = non_null.to_list()
    non_empty = [x for x in non_null_list if x != ""]
    if not non_empty:
        return False, None

    structure_check = (
        _has_loose_date_structure
        if mode == DateInferenceMode.LOOSE
        else _has_explicit_date_structure
    )

    matched_patterns: list[str] = []
    for v in non_empty:
        if structure_check(v):
            if _has_explicit_date_structure(v):
                if str(v).strip().startswith(("20", "19")) and len(str(v)) >= 4:
                    matched_patterns.append("YYYY-MM-DD or similar")
                elif "T" in str(v) or "t" in str(v):
                    matched_patterns.append("ISO 8601 with T separator")
                else:
                    matched_patterns.append("Month name with year")
            elif mode == DateInferenceMode.LOOSE:
                matched_patterns.append("Loose format (DD-MM-YYYY or YYYYMMDD)")

    if not all(structure_check(v) for v in non_empty):
        return False, TypeInferenceMetadata(
            inferred_type="nominal",
            inference_mode=mode.value,
            inference_source="structure_check_failed",
            notes="Not all values have date-like structure",
        )

    try:
        parsed = pd.to_datetime(non_null_list, errors="raise")
        if pd.isna(parsed).all():
            return False, TypeInferenceMetadata(
                inferred_type="nominal",
                inference_mode=mode.value,
                inference_source="all_parsed_as_nat",
                notes="All values parsed as NaT",
            )
        return True, TypeInferenceMetadata(
            inferred_type="temporal",
            inference_mode=mode.value,
            inference_source="string_pattern_match_and_pandas_parse",
            matched_patterns=list(set(matched_patterns)),
            confidence_score=0.9 if mode == DateInferenceMode.STRICT else 0.7,
        )
    except (ValueError, TypeError):
        return False, TypeInferenceMetadata(
            inferred_type="nominal",
            inference_mode=mode.value,
            inference_source="pandas_parse_failed",
            notes="Pandas failed to parse values as dates",
        )


def infer_vegalite_type_for_narwhals(
    column: nw.Series,
    date_inference_mode: DateInferenceMode = DEFAULT_DATE_INFERENCE_MODE,
    return_metadata: bool = False,
) -> (
    InferredVegaLiteType
    | tuple[InferredVegaLiteType, list]
    | tuple[InferredVegaLiteType, list, TypeInferenceMetadata]
    | tuple[InferredVegaLiteType, TypeInferenceMetadata]
):
    """
    Infer Vega-Lite type for a narwhals column.
    
    Parameters
    ----------
    column : nw.Series
        The narwhals series to infer type from.
    date_inference_mode : DateInferenceMode
        The mode to use for inferring dates from string values.
    return_metadata: bool
        If True, returns a tuple including TypeInferenceMetadata.
        Default is False for backward compatibility.
    """
    dtype = column.dtype
    metadata: TypeInferenceMetadata | None = None
    result: InferredVegaLiteType | tuple[InferredVegaLiteType, list]

    if (
        nw.is_ordered_categorical(column)
        and not (categories := column.cat.get_categories()).is_empty()
    ):
        result = ("ordinal", categories.to_list())
        metadata = TypeInferenceMetadata(
            inferred_type="ordinal",
            inference_mode=date_inference_mode.value,
            inference_source="narwhals_ordered_categorical",
            notes="Inferred from ordered categorical narwhals dtype",
        )

    elif dtype == nw.String:
        is_date, date_metadata = _is_date_like_narwhals(column, mode=date_inference_mode)
        if is_date:
            result = "temporal"
            metadata = date_metadata
        else:
            result = "nominal"
            metadata = date_metadata

    elif dtype == nw.Categorical or dtype == nw.Boolean:
        result = "nominal"
        metadata = TypeInferenceMetadata(
            inferred_type="nominal",
            inference_mode=date_inference_mode.value,
            inference_source=f"narwhals_dtype_{dtype.name.lower()}",
            notes=f"Inferred from narwhals {dtype.name} dtype",
        )

    elif dtype.is_numeric():
        result = "quantitative"
        metadata = TypeInferenceMetadata(
            inferred_type="quantitative",
            inference_mode=date_inference_mode.value,
            inference_source="narwhals_dtype_numeric",
            notes=f"Inferred from narwhals numeric dtype: {dtype}",
        )

    elif dtype == nw.Datetime or dtype == nw.Date:
        result = "temporal"
        metadata = TypeInferenceMetadata(
            inferred_type="temporal",
            inference_mode=date_inference_mode.value,
            inference_source="narwhals_dtype_temporal",
            notes=f"Inferred from native narwhals temporal dtype: {dtype}",
        )

    else:
        msg = f"Unexpected DtypeKind: {dtype}"
        raise ValueError(msg)
    
    if return_metadata and metadata is not None:
        if isinstance(result, tuple):
            return result[0], result[1], metadata
        else:
            return result, metadata
    else:
        return result


def _wrap_and_copy_doc(tp: Callable[..., Any], cb: Callable[..., Any]) -> None:
    """
    Raises when no doc was found.

    Notes
    -----
    - Reference to ``tp`` is stored in ``cb.__wrapped__``.
    - The doc for ``cb`` will have a ``.rst`` link added, referring  to ``tp``.
    """
    cb.__wrapped__ = getattr(tp, "__init__", tp)  # type: ignore[attr-defined]

    if doc_in := tp.__doc__:
        line_1 = f"{cb.__doc__ or f'Refer to :class:`{tp.__name__}`'}\n"
        cb.__doc__ = "".join((line_1, *doc_in.splitlines(keepends=True)[1:]))
    else:
        msg = f"Found no doc for {tp!r}"
        raise AttributeError(msg)


class _MethodSignatureCopier(Protocol[P]):
    def __call__(self, cb: WrapsMethod[T, R], /) -> WrappedMethod[T, P, R]: ...


def use_signature(tp: Callable[P, Any], /) -> _MethodSignatureCopier[P]:
    """
    Use the signature and doc of ``tp`` for the decorated method ``cb``.

    Returns
    -------
    A decorator that copies the doc and static typing signature from ``tp`` to ``cb``.
    """

    def decorate(cb: WrapsMethod[T, R], /) -> WrappedMethod[T, P, R]:
        _wrap_and_copy_doc(tp, cb)
        return cb

    return decorate


class _FunctionSignatureCopier(Protocol[P]):
    def __call__(self, cb: Callable[..., R], /) -> Callable[P, R]: ...


def use_signature_func(tp: Callable[P, Any], /) -> _FunctionSignatureCopier[P]:
    """
    Use the signature and doc of ``tp`` for the decorated function ``cb``.

    Returns
    -------
    A decorator that copies the doc and static typing signature from ``tp`` to ``cb``.
    """

    def decorate(fn: Callable[..., R], /) -> Callable[P, R]:
        _wrap_and_copy_doc(tp, fn)
        return fn

    return decorate


@overload
def update_nested(
    original: MutableMapping[Any, Any],
    update: Mapping[Any, Any],
    copy: Literal[False] = ...,
) -> MutableMapping[Any, Any]: ...
@overload
def update_nested(
    original: Mapping[Any, Any],
    update: Mapping[Any, Any],
    copy: Literal[True],
) -> MutableMapping[Any, Any]: ...
def update_nested(
    original: Any,
    update: Mapping[Any, Any],
    copy: bool = False,
) -> MutableMapping[Any, Any]:
    """
    Update nested dictionaries.

    Parameters
    ----------
    original : MutableMapping
        the original (nested) dictionary, which will be updated in-place
    update : Mapping
        the nested dictionary of updates
    copy : bool, default False
        if True, then copy the original dictionary rather than modifying it

    Returns
    -------
    original : MutableMapping
        a reference to the (modified) original dict

    Examples
    --------
    >>> original = {"x": {"b": 2, "c": 4}}
    >>> update = {"x": {"b": 5, "d": 6}, "y": 40}
    >>> update_nested(original, update)  # doctest: +SKIP
    {'x': {'b': 5, 'c': 4, 'd': 6}, 'y': 40}
    >>> original  # doctest: +SKIP
    {'x': {'b': 5, 'c': 4, 'd': 6}, 'y': 40}
    """
    if copy:
        original = deepcopy(original)
    for key, val in update.items():
        if isinstance(val, Mapping):
            orig_val = original.get(key, {})
            if isinstance(orig_val, MutableMapping):
                original[key] = update_nested(orig_val, val)
            else:
                original[key] = val
        else:
            original[key] = val
    return original


def _merge_theme_and_chart_spec(
    theme_config: dict[str, Any],
    chart_spec: dict[str, Any],
) -> dict[str, Any]:
    """
    Merge theme configuration with chart specification.

    This function implements a clear priority rule:
    - Theme configuration provides defaults (lower priority)
    - Chart specification explicitly set properties override theme (higher priority)

    For nested properties like 'config', we perform a deep merge where:
    - Properties in both theme and chart_spec: chart_spec value wins
    - Properties only in theme: kept as defaults
    - Properties only in chart_spec: added

    Parameters
    ----------
    theme_config : dict
        The theme configuration dictionary from the active theme
    chart_spec : dict
        The chart specification dictionary from to_dict()

    Returns
    -------
    dict
        The merged specification with proper priority applied

    Examples
    --------
    >>> theme = {"width": 500, "config": {"axis": {"labelFontSize": 14}}}
    >>> chart = {"width": 800, "config": {"axis": {"titleFontSize": 16}}}
    >>> _merge_theme_and_chart_spec(theme, chart)
    {'width': 800, 'config': {'axis': {'labelFontSize': 14, 'titleFontSize': 16}}}
    """
    if not theme_config:
        return chart_spec
    if not chart_spec:
        return deepcopy(theme_config)

    result: dict[str, Any] = deepcopy(theme_config)

    for key, value in chart_spec.items():
        if key == "config":
            result[key] = _deep_merge_config(result.get(key, {}), value)
        else:
            result[key] = value

    return result


def _deep_merge_config(
    base_config: dict[str, Any],
    override_config: dict[str, Any],
) -> dict[str, Any]:
    """
    Deep merge two config dictionaries.

    Rules:
    - override_config values take precedence over base_config
    - For nested dicts, merge recursively
    - For non-dict values, override_config wins if present

    Parameters
    ----------
    base_config : dict
        The base configuration (lower priority, e.g., theme)
    override_config : dict
        The override configuration (higher priority, e.g., chart-level config)

    Returns
    -------
    dict
        The deeply merged configuration
    """
    result: dict[str, Any] = deepcopy(base_config)

    for key, value in override_config.items():
        if key in result and isinstance(value, Mapping) and isinstance(result[key], Mapping):
            result[key] = _deep_merge_config(result[key], value)
        else:
            result[key] = value

    return result


def display_traceback(in_ipython: bool = True):
    exc_info = sys.exc_info()

    if in_ipython:
        from IPython.core.getipython import get_ipython

        ip = get_ipython()
    else:
        ip = None

    if ip is not None:
        ip.showtraceback(exc_info)
    else:
        traceback.print_exception(*exc_info)


_ChannelType = Literal["field", "datum", "value"]
_CHANNEL_CACHE: _ChannelCache
"""Singleton `_ChannelCache` instance.

Initialized on first use.
"""


class _ChannelCache:
    channel_to_name: dict[type[SchemaBase], str]
    name_to_channel: dict[str, dict[_ChannelType, type[SchemaBase]]]

    @classmethod
    def from_cache(cls) -> _ChannelCache:
        global _CHANNEL_CACHE
        try:
            cached = _CHANNEL_CACHE
        except NameError:
            cached = cls.__new__(cls)
            cached.channel_to_name = _init_channel_to_name()  # pyright: ignore[reportAttributeAccessIssue]
            cached.name_to_channel = _invert_group_channels(cached.channel_to_name)
            _CHANNEL_CACHE = cached
        return _CHANNEL_CACHE

    def get_encoding(self, tp: type[Any], /) -> str:
        if encoding := self.channel_to_name.get(tp):
            return encoding
        msg = f"positional of type {type(tp).__name__!r}"
        raise NotImplementedError(msg)

    def _wrap_in_channel(self, obj: Any, encoding: str, /):
        if isinstance(obj, SchemaBase):
            return obj
        elif isinstance(obj, str):
            obj = {"shorthand": obj}
        elif isinstance(obj, (list, tuple)):
            return [self._wrap_in_channel(el, encoding) for el in obj]
        elif isinstance(obj, SchemaLike):
            obj = obj.to_dict()
        if channel := self.name_to_channel.get(encoding):
            tp = channel["value" if "value" in obj else "field"]
            try:
                # Don't force validation here; some objects won't be valid until
                # they're created in the context of a chart.
                return tp.from_dict(obj, validate=False)
            except jsonschema.ValidationError:
                # our attempts at finding the correct class have failed
                return obj
        else:
            warnings.warn(f"Unrecognized encoding channel {encoding!r}", stacklevel=1)
            return obj

    def infer_encoding_types(self, kwargs: dict[str, Any], /):
        return {
            encoding: self._wrap_in_channel(obj, encoding)
            for encoding, obj in kwargs.items()
            if obj is not Undefined
        }


def _init_channel_to_name():
    """
    Construct a dictionary of channel type to encoding name.

    Note
    ----
    The return type is not expressible using annotations, but is used
    internally by `mypy`/`pyright` and avoids the need for type ignores.

    Returns
    -------
        mapping: dict[type[`<subclass of FieldChannelMixin and SchemaBase>`] | type[`<subclass of ValueChannelMixin and SchemaBase>`] | type[`<subclass of DatumChannelMixin and SchemaBase>`], str]
    """
    from altair.vegalite.v6.schema import channels as ch

    mixins = ch.FieldChannelMixin, ch.ValueChannelMixin, ch.DatumChannelMixin

    return {
        c: c._encoding_name
        for c in ch.__dict__.values()
        if isinstance(c, type) and issubclass(c, mixins) and issubclass(c, SchemaBase)
    }


def _invert_group_channels(
    m: dict[type[SchemaBase], str], /
) -> dict[str, dict[_ChannelType, type[SchemaBase]]]:
    """Grouped inverted index for `_ChannelCache.channel_to_name`."""

    def _reduce(it: Iterator[tuple[type[Any], str]]) -> Any:
        """
        Returns a 1-2 item dict, per channel.

        Never includes `datum`, as it is never utilized in `wrap_in_channel`.
        """
        item: dict[Any, type[SchemaBase]] = {}
        for tp, _ in it:
            name = tp.__name__
            if name.endswith("Datum"):
                continue
            elif name.endswith("Value"):
                sub_key = "value"
            else:
                sub_key = "field"
            item[sub_key] = tp
        return item

    grouper = groupby(m.items(), itemgetter(1))
    return {k: _reduce(chans) for k, chans in grouper}


def infer_encoding_types(args: tuple[Any, ...], kwargs: dict[str, Any]):
    """
    Infer typed keyword arguments for args and kwargs.

    Parameters
    ----------
    args : Sequence
        Sequence of function args
    kwargs : MutableMapping
        Dict of function kwargs

    Returns
    -------
    kwargs : dict
        All args and kwargs in a single dict, with keys and types
        based on the channels mapping.
    """
    cache = _ChannelCache.from_cache()
    # First use the mapping to convert args to kwargs based on their types.
    for arg in args:
        el = next(iter(arg), None) if isinstance(arg, (list, tuple)) else arg
        encoding = cache.get_encoding(type(el))
        if encoding not in kwargs:
            kwargs[encoding] = arg
        else:
            msg = f"encoding {encoding!r} specified twice."
            raise ValueError(msg)

    return cache.infer_encoding_types(kwargs)


def _get_field_aggregate(encoding_value: Any) -> tuple[str | None, str | None]:
    """
    Extract field and aggregate from an encoding value.

    Returns a tuple of (field, aggregate) where either can be None.
    """
    if encoding_value is None or encoding_value is Undefined:
        return None, None

    if isinstance(encoding_value, str):
        parsed = parse_shorthand(encoding_value)
        return parsed.get("field"), parsed.get("aggregate")

    if isinstance(encoding_value, dict):
        return encoding_value.get("field"), encoding_value.get("aggregate")

    if isinstance(encoding_value, SchemaBase):
        d = encoding_value.to_dict()
        return d.get("field"), d.get("aggregate")

    return None, None


def _build_field_to_aggregate_map(
    encodings: dict[str, Any],
) -> dict[str, str]:
    """
    Build a mapping from field name to aggregate from encoding channels.

    Only includes channels that are not tooltip, detail, or order
    (which are list-like channels).
    """
    field_to_agg: dict[str, str] = {}

    list_like_channels = {"tooltip", "detail", "order"}

    for channel, value in encodings.items():
        if channel in list_like_channels:
            continue
        field, aggregate = _get_field_aggregate(value)
        if field and aggregate:
            field_to_agg[field] = aggregate

    return field_to_agg


def _sync_tooltip_aggregates(
    existing_tooltip: Any, field_to_agg: dict[str, str]
) -> Any:
    """
    Sync aggregates in tooltip to match those in other encoding channels.

    If a field in tooltip has an aggregate that differs from the aggregate
    used in other channels (like x, y, color, etc.), update it to match.
    """
    if existing_tooltip is None or existing_tooltip is Undefined:
        return existing_tooltip

    if not field_to_agg:
        return existing_tooltip

    if isinstance(existing_tooltip, str):
        field, aggregate = _get_field_aggregate(existing_tooltip)
        if field in field_to_agg and aggregate != field_to_agg[field]:
            type_str = ""
            parsed = parse_shorthand(existing_tooltip)
            if "type" in parsed:
                type_code = TYPECODE_MAP.get(parsed["type"], parsed["type"])
                type_str = f":{type_code}"
            return f"{field_to_agg[field]}({field}){type_str}"
        return existing_tooltip

    if isinstance(existing_tooltip, (list, tuple)):
        result = []
        for item in existing_tooltip:
            result.append(_sync_tooltip_aggregates(item, field_to_agg))
        return type(existing_tooltip)(result)

    if isinstance(existing_tooltip, dict):
        field = existing_tooltip.get("field")
        aggregate = existing_tooltip.get("aggregate")
        if field in field_to_agg and aggregate != field_to_agg[field]:
            new_tooltip = dict(existing_tooltip)
            new_tooltip["aggregate"] = field_to_agg[field]
            return new_tooltip
        return existing_tooltip

    if isinstance(existing_tooltip, SchemaBase):
        d = existing_tooltip.to_dict()
        field = d.get("field")
        aggregate = d.get("aggregate")
        if field in field_to_agg and aggregate != field_to_agg[field]:
            new_dict = dict(d)
            new_dict["aggregate"] = field_to_agg[field]
            return type(existing_tooltip).from_dict(new_dict, validate=False)
        return existing_tooltip

    return existing_tooltip


def sync_encoding_aggregates(
    existing_encoding: dict[str, Any],
    new_encodings: dict[str, Any],
    force_sync: bool = False,
) -> dict[str, Any]:
    """
    Sync aggregates between encoding channels.

    When new encodings are provided, check if any fields have aggregates
    that differ from those in existing tooltip. If so, update the tooltip
    aggregates to match.

    This ensures consistency when using patterns like:
        base = Chart(data).encode(tooltip=['sum(value)'])
        chart = base.encode(y='mean(value)')  # tooltip should now use mean

    IMPORTANT: This only syncs when the user does NOT explicitly provide
    a new tooltip in the same encode() call. If the user explicitly provides
    a tooltip, we assume they want that specific tooltip and do not sync.

    Parameters
    ----------
    existing_encoding : dict
        The existing encoding dictionary
    new_encodings : dict
        The new encodings being added
    force_sync : bool, default False
        If True, sync even if tooltip is in new_encodings. This should only
        be used in specific cases where you know the tooltip should be synced.

    Returns
    -------
    dict
        The updated existing_encoding with synced aggregates
    """
    if "tooltip" not in existing_encoding:
        return existing_encoding

    if not force_sync and "tooltip" in new_encodings:
        return existing_encoding

    field_to_agg = _build_field_to_aggregate_map(new_encodings)

    if field_to_agg:
        existing_tooltip = existing_encoding["tooltip"]
        synced_tooltip = _sync_tooltip_aggregates(existing_tooltip, field_to_agg)
        if synced_tooltip is not existing_tooltip:
            existing_encoding = dict(existing_encoding)
            existing_encoding["tooltip"] = synced_tooltip

    return existing_encoding
