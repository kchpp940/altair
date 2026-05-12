from __future__ import annotations

import hashlib
import json
import typing as t
import warnings

import narwhals.stable.v1 as nw

from altair.utils import Undefined, is_undefined
from altair.utils.data import DataType
from altair.utils.data import is_data_type as _is_data_type

from .data import data_transformers
from .schema import core

if t.TYPE_CHECKING:
    from typing import Any

ChartDataType: t.TypeAlias = t.Optional[
    DataType | core.Data | str | core.Generator
]


def dataset_name(values: dict[str, Any] | list[str] | core.InlineDataset) -> str:
    """
    Generate a unique hash of the data.

    Parameters
    ----------
    values : list, dict, core.InlineDataset
        A representation of data values.

    Returns
    -------
    name : string
        A unique name generated from the hash of the values.
    """
    if isinstance(values, core.InlineDataset):
        values = values.to_dict()
    if values == [{}]:
        return "empty"
    values_json = json.dumps(values, sort_keys=True, default=str)
    hsh = hashlib.sha256(values_json.encode()).hexdigest()[:32]
    return "data-" + hsh


def consolidate_data(
    data: ChartDataType | core.UrlData, context: dict[str, Any]
) -> ChartDataType | core.NamedData | core.InlineData | core.UrlData:
    """
    If data is specified inline, then move it to context['datasets'].

    This function will modify context in-place, and return a new version of data
    """
    values: Any = Undefined
    kwds: dict = {}

    if isinstance(data, core.InlineData):
        if is_undefined(data.name) and not is_undefined(data.values):
            if isinstance(data.values, core.InlineDataset):
                values = data.to_dict()["values"]
            else:
                values = data.values
            kwds = {"format": data.format}

    elif isinstance(data, dict) and ("name" not in data) and ("values" in data):
        values = data["values"]
        kwds = {k: v for k, v in data.items() if k != "values"}

    if not is_undefined(values):
        name = dataset_name(values)
        data = core.NamedData(name=name, **kwds)
        context.setdefault("datasets", {})[name] = values

    return data


def prepare_data(
    data: ChartDataType, context: dict[str, Any] | None = None
) -> ChartDataType | core.NamedData | core.InlineData | core.UrlData | Any:
    """
    Convert input data to data for use within schema.

    Parameters
    ----------
    data :
        The input dataset in the form of a DataFrame, dictionary, altair data
        object, or other type that is recognized by the data transformers.
    context : dict (optional)
        The to_dict context in which the data is being prepared. This is used
        to keep track of information that needs to be passed up and down the
        recursive serialization routine, such as global named datasets.
    """
    if data is Undefined:
        return data

    elif not isinstance(data, dict) and _is_data_type(data):
        if func := data_transformers.get():
            data = func(nw.to_native(data, pass_through=True))

    elif isinstance(data, str):
        data = core.UrlData(data)

    if context is not None and data_transformers.consolidate_datasets:
        data = consolidate_data(data, context)

    if not isinstance(data, (dict, core.Data)):
        warnings.warn(f"data of type {type(data)} not recognized", stacklevel=1)

    return data
