"""统一的复合图表遍历工具模块

提供统一的接口来遍历和处理复合图表结构，包括：
- layer (LayerChart)
- concat (ConcatChart, HConcatChart, VConcatChart)
- facet (FacetChart)
- repeat (RepeatChart)

这个模块将被以下功能复用：
1. 参数传播
2. 主题应用
3. 数据资源扫描
4. 诊断功能
"""

from __future__ import annotations

import typing as t
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING, Any, Generic, TypeVar

if TYPE_CHECKING:
    from collections.abc import Iterable

    from altair import (
        Chart,
        ConcatChart,
        FacetChart,
        HConcatChart,
        LayerChart,
        RepeatChart,
        VConcatChart,
    )
    from altair.typing import ChartType


class ChartType(Enum):
    """图表类型枚举"""
    
    UNIT = auto()
    LAYER = auto()
    CONCAT = auto()
    HCONCAT = auto()
    VCONCAT = auto()
    FACET = auto()
    REPEAT = auto()


@dataclass
class TraversalPath:
    """图表遍历路径
    
    用于唯一标识复合图表中的子图位置
    """
    
    parts: tuple[tuple[str, int | str], ...] = ()
    
    def append(self, container_type: str, index: int | str) -> TraversalPath:
        """创建新的路径，追加新的路径段
        
        Parameters
        ----------
        container_type : str
            容器类型，如 'layer', 'hconcat', 'vconcat', 'concat', 'facet', 'repeat'
        index : int | str
            索引位置或子图标识
        
        Returns
        -------
        TraversalPath
            新的路径对象
        """
        return TraversalPath(parts=(*self.parts, (container_type, index)))
    
    def to_tuple(self) -> tuple[int, ...]:
        """将路径转换为元组表示
        
        主要用于与现有代码的兼容
        """
        result: list[int] = []
        for _, idx in self.parts:
            if isinstance(idx, int):
                result.append(idx)
        return tuple(result)
    
    def to_string(self) -> str:
        """将路径转换为字符串表示"""
        parts = []
        for container_type, idx in self.parts:
            if isinstance(idx, int):
                parts.append(f"{container_type}[{idx}]")
            else:
                parts.append(f"{container_type}.{idx}")
        return ".".join(parts)
    
    def __str__(self) -> str:
        return self.to_string()
    
    def __repr__(self) -> str:
        return f"TraversalPath({self.parts!r})"
    
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TraversalPath):
            return NotImplemented
        return self.parts == other.parts
    
    def __hash__(self) -> int:
        return hash(self.parts)
    
    def __len__(self) -> int:
        return len(self.parts)


@dataclass
class TraversalNode:
    """遍历节点
    
    包含遍历过程中的单个节点信息
    """
    
    chart: Any
    path: TraversalPath = field(default_factory=TraversalPath)
    parent: "TraversalNode | None" = None
    container_type: str | None = None
    
    @property
    def is_composite(self) -> bool:
        """判断是否为复合图表"""
        return is_composite_chart(self.chart)
    
    @property
    def chart_type(self) -> ChartType:
        """获取图表类型"""
        return get_chart_type(self.chart)
    
    @property
    def depth(self) -> int:
        """获取当前深度"""
        return len(self.path)
    
    def get_subcharts(self) -> list[Any]:
        """获取子图列表"""
        return get_subcharts(self.chart)


# 复合图表类型映射
# 类型: (子图属性名, 是否为列表类型, 容器类型名称)
_COMPOSITE_CHART_CONFIG: dict[type, tuple[str, bool, str]] = {}


def register_composite_chart(
    chart_class: type, attr_name: str, is_list: bool, container_type: str
) -> None:
    """注册复合图表类型
    
    Parameters
    ----------
    chart_class : type
        图表类
    attr_name : str
        子图属性名
    is_list : bool
        是否为列表类型
    container_type : str
        容器类型名称
    """
    _COMPOSITE_CHART_CONFIG[chart_class] = (attr_name, is_list, container_type)


def init_composite_chart_config() -> None:
    """初始化复合图表配置
    
    这个函数需要在导入相关模块后调用，以避免循环导入
    """
    if _COMPOSITE_CHART_CONFIG:
        return
    
    try:
        from altair import (
            ConcatChart,
            FacetChart,
            HConcatChart,
            LayerChart,
            RepeatChart,
            VConcatChart,
        )
        
        register_composite_chart(LayerChart, "layer", True, "layer")
        register_composite_chart(ConcatChart, "concat", True, "concat")
        register_composite_chart(HConcatChart, "hconcat", True, "hconcat")
        register_composite_chart(VConcatChart, "vconcat", True, "vconcat")
        register_composite_chart(FacetChart, "spec", False, "facet")
        register_composite_chart(RepeatChart, "spec", False, "repeat")
    except Exception:
        pass


def get_chart_type(chart: Any) -> ChartType:
    """获取图表类型
    
    Parameters
    ----------
    chart : Any
        图表对象
    
    Returns
    -------
    ChartType
        图表类型枚举
    """
    init_composite_chart_config()
    
    try:
        from altair import (
            ConcatChart,
            FacetChart,
            HConcatChart,
            LayerChart,
            RepeatChart,
            VConcatChart,
        )
        
        if isinstance(chart, LayerChart):
            return ChartType.LAYER
        elif isinstance(chart, ConcatChart):
            return ChartType.CONCAT
        elif isinstance(chart, HConcatChart):
            return ChartType.HCONCAT
        elif isinstance(chart, VConcatChart):
            return ChartType.VCONCAT
        elif isinstance(chart, FacetChart):
            return ChartType.FACET
        elif isinstance(chart, RepeatChart):
            return ChartType.REPEAT
        else:
            return ChartType.UNIT
    except Exception:
        return ChartType.UNIT


def is_composite_chart(chart: Any) -> bool:
    """判断是否为复合图表
    
    Parameters
    ----------
    chart : Any
        图表对象
    
    Returns
    -------
    bool
        是否为复合图表
    """
    return get_chart_type(chart) != ChartType.UNIT


def get_subcharts(chart: Any) -> list[Any]:
    """获取复合图表的子图列表
    
    Parameters
    ----------
    chart : Any
        图表对象
    
    Returns
    -------
    list[Any]
        子图列表。对于非复合图表，返回空列表
    """
    init_composite_chart_config()
    
    for chart_class, (attr_name, is_list, _) in _COMPOSITE_CHART_CONFIG.items():
        if isinstance(chart, chart_class):
            subcharts = getattr(chart, attr_name, None)
            if subcharts is None:
                return []
            
            from altair.utils.schemapi import Undefined
            
            if subcharts is Undefined:
                return []
            
            if is_list:
                if isinstance(subcharts, (list, tuple)):
                    return list(subcharts)
                return []
            else:
                return [subcharts]
    
    return []


def get_container_type(chart: Any) -> str | None:
    """获取复合图表的容器类型名称
    
    Parameters
    ----------
    chart : Any
        图表对象
    
    Returns
    -------
    str | None
        容器类型名称，非复合图表返回 None
    """
    init_composite_chart_config()
    
    for chart_class, (_, _, container_type) in _COMPOSITE_CHART_CONFIG.items():
        if isinstance(chart, chart_class):
            return container_type
    
    return None


def traverse_chart(
    chart: Any,
    visit: Callable[[TraversalNode], None] | None = None,
    order: Literal["pre", "post"] = "pre",
    include_self: bool = True,
) -> Iterator[TraversalNode]:
    """遍历图表结构
    
    深度优先遍历图表及其子图
    
    Parameters
    ----------
    chart : Any
        根图表
    visit : Callable[[TraversalNode], None], optional
        可选的访问函数，在每个节点处调用
    order : {"pre", "post"}, default "pre"
        遍历顺序："pre" 先访问父节点，"post" 先访问子节点
    include_self : bool, default True
        是否包含根节点本身
    
    Yields
    ------
    TraversalNode
        遍历节点
    """
    init_composite_chart_config()
    
    def _traverse(
        current: Any,
        path: TraversalPath,
        parent: TraversalNode | None,
    ) -> Iterator[TraversalNode]:
        node = TraversalNode(chart=current, path=path, parent=parent)
        
        if order == "pre":
            if visit is not None:
                visit(node)
            yield node
        
        for idx, subchart in enumerate(get_subcharts(current)):
            container_type = get_container_type(current)
            if container_type is None:
                container_type = "unknown"
            
            new_path = path.append(container_type, idx)
            yield from _traverse(subchart, new_path, node)
        
        if order == "post":
            if visit is not None:
                visit(node)
            yield node
    
    root_path = TraversalPath()
    
    if include_self:
        yield from _traverse(chart, root_path, None)
    else:
        for idx, subchart in enumerate(get_subcharts(chart)):
            container_type = get_container_type(chart)
            if container_type is None:
                container_type = "unknown"
            
            new_path = root_path.append(container_type, idx)
            yield from _traverse(subchart, new_path, None)


def collect_charts(
    chart: Any,
    filter_func: Callable[[TraversalNode], bool] | None = None,
) -> list[tuple[Any, TraversalPath]]:
    """收集图表中的所有子图
    
    Parameters
    ----------
    chart : Any
        根图表
    filter_func : Callable[[TraversalNode], bool], optional
        可选的过滤函数
    
    Returns
    -------
    list[tuple[Any, TraversalPath]]
        (图表对象, 路径) 对的列表
    """
    result = []
    
    for node in traverse_chart(chart):
        if filter_func is None or filter_func(node):
            result.append((node.chart, node.path))
    
    return result


def collect_unit_charts(chart: Any) -> list[tuple[Any, TraversalPath]]:
    """收集所有单元图表
    
    Parameters
    ----------
    chart : Any
        根图表
    
    Returns
    -------
    list[tuple[Any, TraversalPath]]
        (单元图表对象, 路径) 对的列表
    """
    return collect_charts(chart, filter_func=lambda node: node.chart_type == ChartType.UNIT)


def flatten_chart(chart: Any) -> list[Any]:
    """展平图表结构为图表列表
    
    按照遍历顺序返回所有图表
    
    Parameters
    ----------
    chart : Any
        根图表
    
    Returns
    -------
    list[Any]
        图表列表
    """
    return [node.chart for node in traverse_chart(chart)]


def chart_type_to_string(chart_type: ChartType) -> str:
    """将图表类型转换为字符串
    
    Parameters
    ----------
    chart_type : ChartType
        图表类型
    
    Returns
    -------
    str
        字符串表示
    """
    type_map = {
        ChartType.UNIT: "unit",
        ChartType.LAYER: "layer",
        ChartType.CONCAT: "concat",
        ChartType.HCONCAT: "hconcat",
        ChartType.VCONCAT: "vconcat",
        ChartType.FACET: "facet",
        ChartType.REPEAT: "repeat",
    }
    return type_map.get(chart_type, "unknown")


def create_path_from_parts(*parts: tuple[str, int | str]) -> TraversalPath:
    """从路径段创建路径
    
    Parameters
    ----------
    *parts : tuple[str, int | str]
        路径段
    
    Returns
    -------
    TraversalPath
        路径对象
    """
    return TraversalPath(parts=tuple(parts))


def get_chart_by_path(chart: Any, path: TraversalPath) -> Any:
    """根据路径获取图表
    
    Parameters
    ----------
    chart : Any
        根图表
    path : TraversalPath
        路径
    
    Returns
    -------
    Any
        目标图表
    """
    current = chart
    
    for container_type, idx in path.parts:
        subcharts = get_subcharts(current)
        
        if isinstance(idx, int):
            if idx < 0 or idx >= len(subcharts):
                raise IndexError(f"路径索引超出范围: {path}")
            current = subcharts[idx]
        else:
            found = False
            for i, subchart in enumerate(subcharts):
                if getattr(subchart, "name", None) == idx:
                    current = subchart
                    found = True
                    break
            if not found:
                raise KeyError(f"未找到命名为 {idx} 的子图")
    
    return current


# 与现有代码兼容的辅助函数
def get_subcharts_legacy(chart: Any) -> list[Any]:
    """与 _transformed_data.py 兼容的旧版子图获取函数
    
    这个函数保持与现有代码的兼容性
    """
    return get_subcharts(chart)


# 为 _transformed_data.py 中的图表类映射
def get_chart_class_mapping() -> dict[type, tuple[type, ...]]:
    """获取图表类映射
    
    返回用于类型检查的图表类映射，与 _transformed_data.py 中的
    _chart_class_mapping 保持兼容
    """
    init_composite_chart_config()
    
    try:
        from altair import (
            Chart,
            ConcatChart,
            ConcatSpecGenericSpec,
            FacetChart,
            FacetSpec,
            HConcatChart,
            HConcatSpecGenericSpec,
            LayerChart,
            LayerSpec,
            NonNormalizedSpec,
            TopLevelConcatSpec,
            TopLevelFacetSpec,
            TopLevelHConcatSpec,
            TopLevelLayerSpec,
            TopLevelUnitSpec,
            TopLevelVConcatSpec,
            UnitSpec,
            UnitSpecWithFrame,
            VConcatChart,
            VConcatSpecGenericSpec,
        )
        
        return {
            Chart: (
                Chart,
                TopLevelUnitSpec,
                UnitSpec,
                UnitSpecWithFrame,
                NonNormalizedSpec,
            ),
            LayerChart: (LayerChart, TopLevelLayerSpec, LayerSpec),
            ConcatChart: (ConcatChart, TopLevelConcatSpec, ConcatSpecGenericSpec),
            HConcatChart: (HConcatChart, TopLevelHConcatSpec, HConcatSpecGenericSpec),
            VConcatChart: (VConcatChart, TopLevelVConcatSpec, VConcatSpecGenericSpec),
            FacetChart: (FacetChart, TopLevelFacetSpec, FacetSpec),
        }
    except Exception:
        return {}


# 为 data_quality.py 中的常量
COMPOSITE_CHILD_ATTRS_LEGACY: tuple[str, ...] = ("layer", "hconcat", "vconcat")
COMPOSITE_SPEC_ATTRS_LEGACY: tuple[str, ...] = ("spec",)


__all__ = [
    "ChartType",
    "TraversalPath",
    "TraversalNode",
    "get_chart_type",
    "is_composite_chart",
    "get_subcharts",
    "get_container_type",
    "traverse_chart",
    "collect_charts",
    "collect_unit_charts",
    "flatten_chart",
    "chart_type_to_string",
    "create_path_from_parts",
    "get_chart_by_path",
    "get_subcharts_legacy",
    "get_chart_class_mapping",
    "COMPOSITE_CHILD_ATTRS_LEGACY",
    "COMPOSITE_SPEC_ATTRS_LEGACY",
]
