"""测试复合图表遍历工具"""

import pytest

import altair as alt
from altair.utils._chart_traversal import (
    ChartType,
    TraversalPath,
    collect_charts,
    collect_unit_charts,
    create_path_from_parts,
    flatten_chart,
    get_chart_by_path,
    get_chart_type,
    get_container_type,
    get_subcharts,
    is_composite_chart,
    traverse_chart,
)


class TestChartType:
    """测试图表类型识别"""

    def test_unit_chart_type(self):
        """测试单元图类型识别"""
        chart = alt.Chart().mark_point()
        assert get_chart_type(chart) == ChartType.UNIT
        assert not is_composite_chart(chart)

    def test_layer_chart_type(self):
        """测试层叠图类型识别"""
        base = alt.Chart().mark_point()
        layer = base + base
        assert get_chart_type(layer) == ChartType.LAYER
        assert is_composite_chart(layer)

    def test_hconcat_chart_type(self):
        """测试水平拼接图类型识别"""
        base = alt.Chart().mark_point()
        hconcat = base | base
        assert get_chart_type(hconcat) == ChartType.HCONCAT
        assert is_composite_chart(hconcat)

    def test_vconcat_chart_type(self):
        """测试垂直拼接图类型识别"""
        base = alt.Chart().mark_point()
        vconcat = base & base
        assert get_chart_type(vconcat) == ChartType.VCONCAT
        assert is_composite_chart(vconcat)

    def test_facet_chart_type(self):
        """测试分面图类型识别"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart.facet(column="cat")
        
        assert get_chart_type(facet) == ChartType.FACET
        assert is_composite_chart(facet)

    def test_repeat_chart_type(self):
        """测试重复图类型识别"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart.repeat(["x", "y"])
        
        assert get_chart_type(repeat) == ChartType.REPEAT
        assert is_composite_chart(repeat)


class TestTraversalPath:
    """测试遍历路径"""

    def test_empty_path(self):
        """测试空路径"""
        path = TraversalPath()
        assert len(path) == 0
        assert path.to_tuple() == ()
        assert str(path) == ""

    def test_path_append(self):
        """测试路径追加"""
        path = TraversalPath()
        path1 = path.append("layer", 0)
        path2 = path1.append("hconcat", 1)
        
        assert len(path1) == 1
        assert len(path2) == 2
        assert path2.to_tuple() == (0, 1)
        assert str(path2) == "layer[0].hconcat[1]"

    def test_path_equality(self):
        """测试路径相等性"""
        path1 = TraversalPath(parts=(("layer", 0), ("hconcat", 1)))
        path2 = TraversalPath(parts=(("layer", 0), ("hconcat", 1)))
        path3 = TraversalPath(parts=(("layer", 0), ("hconcat", 2)))
        
        assert path1 == path2
        assert path1 != path3
        assert hash(path1) == hash(path2)

    def test_create_path_from_parts(self):
        """测试从路径段创建路径"""
        path = create_path_from_parts(("layer", 0), ("hconcat", 1))
        assert len(path) == 2
        assert path.parts == (("layer", 0), ("hconcat", 1))


class TestGetSubcharts:
    """测试获取子图"""

    def test_unit_chart_has_no_subcharts(self):
        """测试单元图没有子图"""
        chart = alt.Chart().mark_point()
        assert get_subcharts(chart) == []

    def test_layer_chart_subcharts(self):
        """测试层叠图子图"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        
        subcharts = get_subcharts(layer)
        assert len(subcharts) == 2
        assert get_chart_type(subcharts[0]) == ChartType.UNIT
        assert get_chart_type(subcharts[1]) == ChartType.UNIT

    def test_hconcat_chart_subcharts(self):
        """测试水平拼接图子图"""
        hconcat = alt.Chart().mark_point() | alt.Chart().mark_line()
        
        subcharts = get_subcharts(hconcat)
        assert len(subcharts) == 2
        assert get_chart_type(subcharts[0]) == ChartType.UNIT
        assert get_chart_type(subcharts[1]) == ChartType.UNIT

    def test_facet_chart_subcharts(self):
        """测试分面图子图"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart.facet(column="cat")
        
        subcharts = get_subcharts(facet)
        assert len(subcharts) == 1
        assert get_chart_type(subcharts[0]) == ChartType.UNIT

    def test_repeat_chart_subcharts(self):
        """测试重复图子图"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart.repeat(["x", "y"])
        
        subcharts = get_subcharts(repeat)
        assert len(subcharts) == 1
        assert get_chart_type(subcharts[0]) == ChartType.UNIT


class TestContainerType:
    """测试容器类型"""

    def test_unit_chart_no_container_type(self):
        """测试单元图没有容器类型"""
        chart = alt.Chart().mark_point()
        assert get_container_type(chart) is None

    def test_layer_chart_container_type(self):
        """测试层叠图容器类型"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_point()
        assert get_container_type(layer) == "layer"

    def test_hconcat_chart_container_type(self):
        """测试水平拼接图容器类型"""
        hconcat = alt.Chart().mark_point() | alt.Chart().mark_point()
        assert get_container_type(hconcat) == "hconcat"

    def test_vconcat_chart_container_type(self):
        """测试垂直拼接图容器类型"""
        vconcat = alt.Chart().mark_point() & alt.Chart().mark_point()
        assert get_container_type(vconcat) == "vconcat"

    def test_facet_chart_container_type(self):
        """测试分面图容器类型"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart.facet(column="cat")
        
        assert get_container_type(facet) == "facet"

    def test_repeat_chart_container_type(self):
        """测试重复图容器类型"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart.repeat(["x", "y"])
        
        assert get_container_type(repeat) == "repeat"


class TestTraverseChart:
    """测试图表遍历"""

    def test_traverse_simple_unit_chart(self):
        """测试遍历简单单元图"""
        chart = alt.Chart().mark_point()
        nodes = list(traverse_chart(chart))
        
        assert len(nodes) == 1
        assert nodes[0].chart_type == ChartType.UNIT
        assert len(nodes[0].path) == 0

    def test_traverse_layer_chart(self):
        """测试遍历层叠图"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        
        nodes = list(traverse_chart(layer))
        
        # 应该有3个节点：层叠图本身和两个子图
        assert len(nodes) == 3
        
        # 第一个节点是层叠图
        assert nodes[0].chart_type == ChartType.LAYER
        assert len(nodes[0].path) == 0
        
        # 后续节点是子图
        assert nodes[1].chart_type == ChartType.UNIT
        assert nodes[1].path.parts == (("layer", 0),)
        
        assert nodes[2].chart_type == ChartType.UNIT
        assert nodes[2].path.parts == (("layer", 1),)

    def test_traverse_nested_composite_charts(self):
        """测试遍历嵌套复合图表"""
        # 创建嵌套结构：(chart1 + chart2) | (chart3 & chart4)
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        vconcat = alt.Chart().mark_bar() & alt.Chart().mark_area()
        hconcat = layer | vconcat
        
        nodes = list(traverse_chart(hconcat))
        
        # 应该有7个节点
        # 1. hconcat
        # 2. layer
        # 3. chart1
        # 4. chart2
        # 5. vconcat
        # 6. chart3
        # 7. chart4
        assert len(nodes) == 7
        
        # 检查路径
        assert nodes[0].path.to_tuple() == ()
        assert nodes[1].path.to_tuple() == (0,)
        assert nodes[2].path.to_tuple() == (0, 0)
        assert nodes[3].path.to_tuple() == (0, 1)
        assert nodes[4].path.to_tuple() == (1,)
        assert nodes[5].path.to_tuple() == (1, 0)
        assert nodes[6].path.to_tuple() == (1, 1)
        
        # 检查图表类型
        assert nodes[0].chart_type == ChartType.HCONCAT
        assert nodes[1].chart_type == ChartType.LAYER
        assert nodes[2].chart_type == ChartType.UNIT
        assert nodes[3].chart_type == ChartType.UNIT
        assert nodes[4].chart_type == ChartType.VCONCAT
        assert nodes[5].chart_type == ChartType.UNIT
        assert nodes[6].chart_type == ChartType.UNIT

    def test_traverse_order(self):
        """测试遍历顺序"""
        # 使用 mark 类型来区分图表
        chart1 = alt.Chart().mark_point()
        chart2 = alt.Chart().mark_line()
        chart3 = alt.Chart().mark_bar()
        
        hconcat = chart1 | (chart2 + chart3)
        
        # 前序遍历
        nodes_pre = list(traverse_chart(hconcat, order="pre"))
        types_pre = [n.chart_type for n in nodes_pre]
        assert types_pre == [
            ChartType.HCONCAT, 
            ChartType.UNIT,  # chart1
            ChartType.LAYER,   # chart2 + chart3
            ChartType.UNIT,    # chart2
            ChartType.UNIT     # chart3
        ]
        
        # 后序遍历
        nodes_post = list(traverse_chart(hconcat, order="post"))
        types_post = [n.chart_type for n in nodes_post]
        assert types_post == [
            ChartType.UNIT,    # chart1
            ChartType.UNIT,    # chart2
            ChartType.UNIT,    # chart3
            ChartType.LAYER,   # chart2 + chart3
            ChartType.HCONCAT
        ]


class TestCollectCharts:
    """测试收集图表"""

    def test_collect_all_charts(self):
        """测试收集所有图表"""
        hconcat = alt.Chart().mark_point() | alt.Chart().mark_line()
        
        collected = collect_charts(hconcat)
        
        assert len(collected) == 3
        assert get_chart_type(collected[0][0]) == ChartType.HCONCAT
        assert get_chart_type(collected[1][0]) == ChartType.UNIT
        assert get_chart_type(collected[2][0]) == ChartType.UNIT

    def test_collect_unit_charts(self):
        """测试收集单元图"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        hconcat = layer | alt.Chart().mark_bar()
        
        unit_charts = collect_unit_charts(hconcat)
        
        assert len(unit_charts) == 3
        for chart, _ in unit_charts:
            assert get_chart_type(chart) == ChartType.UNIT


class TestFlattenChart:
    """测试展平图表"""

    def test_flatten_simple_chart(self):
        """测试展平简单图表"""
        chart = alt.Chart().mark_point()
        flattened = flatten_chart(chart)
        assert len(flattened) == 1
        assert get_chart_type(flattened[0]) == ChartType.UNIT

    def test_flatten_nested_charts(self):
        """测试展平嵌套图表"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        hconcat = layer | alt.Chart().mark_bar()
        
        flattened = flatten_chart(hconcat)
        
        # hconcat (1) + layer (1) + 3 unit charts (3) = 5
        assert len(flattened) == 5
        assert get_chart_type(flattened[0]) == ChartType.HCONCAT
        assert get_chart_type(flattened[1]) == ChartType.LAYER
        assert get_chart_type(flattened[2]) == ChartType.UNIT
        assert get_chart_type(flattened[3]) == ChartType.UNIT
        assert get_chart_type(flattened[4]) == ChartType.UNIT


class TestGetChartByPath:
    """测试根据路径获取图表"""

    def test_get_chart_by_simple_path(self):
        """测试根据简单路径获取图表"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        
        path0 = TraversalPath(parts=(("layer", 0),))
        path1 = TraversalPath(parts=(("layer", 1),))
        
        chart0 = get_chart_by_path(layer, path0)
        chart1 = get_chart_by_path(layer, path1)
        
        assert get_chart_type(chart0) == ChartType.UNIT
        assert get_chart_type(chart1) == ChartType.UNIT
        # 两个应该是不同的图表
        assert chart0 is not chart1

    def test_get_chart_by_nested_path(self):
        """测试根据嵌套路径获取图表"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        hconcat = layer | alt.Chart().mark_bar()
        
        # 获取 hconcat[0][1]
        path = TraversalPath(parts=(("hconcat", 0), ("layer", 1)))
        chart = get_chart_by_path(hconcat, path)
        assert get_chart_type(chart) == ChartType.UNIT
        
        # 获取 hconcat[1]
        path = TraversalPath(parts=(("hconcat", 1),))
        chart = get_chart_by_path(hconcat, path)
        assert get_chart_type(chart) == ChartType.UNIT


class TestSpecCompatibility:
    """测试 spec 输出兼容性"""

    def test_traversal_does_not_modify_spec(self):
        """测试遍历不会修改 spec"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        
        chart1 = alt.Chart(data).mark_point().encode(x="x", y="y")
        chart2 = alt.Chart(data).mark_line().encode(x="x", y="y")
        
        layer = chart1 + chart2
        
        # 获取原始 spec
        original_spec = layer.to_dict()
        
        # 执行遍历
        list(traverse_chart(layer))
        
        # 验证 spec 没有改变
        assert layer.to_dict() == original_spec

    def test_nested_composite_spec_unchanged(self):
        """测试嵌套复合图表 spec 不变"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        
        chart1 = alt.Chart(data).mark_point().encode(x="x", y="y")
        chart2 = alt.Chart(data).mark_line().encode(x="x", y="y")
        chart3 = alt.Chart(data).mark_bar().encode(x="x", y="y")
        
        layer = chart1 + chart2
        hconcat = layer | chart3
        
        # 获取原始 spec
        original_spec = hconcat.to_dict()
        
        # 收集所有单元图
        collect_unit_charts(hconcat)
        
        # 验证 spec 没有改变
        assert hconcat.to_dict() == original_spec


class TestInheritanceBehavior:
    """测试继承行为"""

    def test_path_inheritance(self):
        """测试路径继承"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        hconcat = layer | alt.Chart().mark_bar()
        
        nodes = list(traverse_chart(hconcat))
        
        # 验证路径正确反映了层级关系
        # hconcat (空路径)
        #   layer (hconcat[0])
        #     chart1 (hconcat[0].layer[0])
        #     chart2 (hconcat[0].layer[1])
        #   chart3 (hconcat[1])
        
        assert nodes[0].path.to_tuple() == ()
        assert nodes[1].path.to_tuple() == (0,)
        assert nodes[2].path.to_tuple() == (0, 0)
        assert nodes[3].path.to_tuple() == (0, 1)
        assert nodes[4].path.to_tuple() == (1,)

    def test_parent_reference(self):
        """测试父节点引用"""
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        
        nodes = list(traverse_chart(layer))
        
        # 根节点没有父节点
        assert nodes[0].parent is None
        
        # 子节点的父节点是根节点
        assert nodes[1].parent is not None
        assert nodes[1].parent.chart_type == ChartType.LAYER
        
        assert nodes[2].parent is not None
        assert nodes[2].parent.chart_type == ChartType.LAYER


class TestComplexNestedCharts:
    """测试复杂嵌套图表"""

    def test_deeply_nested_charts(self):
        """测试深度嵌套图表"""
        # 创建一个4层嵌套的图表
        # hconcat(
        #   vconcat(
        #     layer(chart1, chart2),
        #     chart3
        #   ),
        #   chart4
        # )
        layer = alt.Chart().mark_point() + alt.Chart().mark_line()
        vconcat = layer & alt.Chart().mark_bar()
        hconcat = vconcat | alt.Chart().mark_area()
        
        nodes = list(traverse_chart(hconcat))
        
        # 应该有7个节点
        assert len(nodes) == 7
        
        # 检查路径
        assert nodes[0].path.to_tuple() == ()  # hconcat
        assert nodes[1].path.to_tuple() == (0,)  # vconcat
        assert nodes[2].path.to_tuple() == (0, 0)  # layer
        assert nodes[3].path.to_tuple() == (0, 0, 0)  # chart1
        assert nodes[4].path.to_tuple() == (0, 0, 1)  # chart2
        assert nodes[5].path.to_tuple() == (0, 1)  # chart3
        assert nodes[6].path.to_tuple() == (1,)  # chart4
        
        # 检查图表类型
        assert nodes[0].chart_type == ChartType.HCONCAT
        assert nodes[1].chart_type == ChartType.VCONCAT
        assert nodes[2].chart_type == ChartType.LAYER
        assert nodes[3].chart_type == ChartType.UNIT
        assert nodes[4].chart_type == ChartType.UNIT
        assert nodes[5].chart_type == ChartType.UNIT
        assert nodes[6].chart_type == ChartType.UNIT

    def test_complex_nested_order(self):
        """测试复杂嵌套图表的顺序"""
        # 结构：
        # hconcat(
        #   layer(A, B),
        #   vconcat(C, layer(D, E))
        # )
        layer1 = alt.Chart().mark_point() + alt.Chart().mark_line()
        layer2 = alt.Chart().mark_area() + alt.Chart().mark_tick()
        vconcat = alt.Chart().mark_bar() & layer2
        hconcat = layer1 | vconcat
        
        # 前序遍历顺序
        nodes = list(traverse_chart(hconcat, order="pre"))
        types = [n.chart_type for n in nodes]
        
        # 顺序应该是：
        # hconcat (HCONCAT)
        #   layer1 (LAYER)
        #     chart1 (UNIT)
        #     chart2 (UNIT)
        #   vconcat (VCONCAT)
        #     chart3 (UNIT)
        #     layer2 (LAYER)
        #       chart4 (UNIT)
        #       chart5 (UNIT)
        assert types == [
            ChartType.HCONCAT,
            ChartType.LAYER,
            ChartType.UNIT,
            ChartType.UNIT,
            ChartType.VCONCAT,
            ChartType.UNIT,
            ChartType.LAYER,
            ChartType.UNIT,
            ChartType.UNIT,
        ]


class TestFacetChartTraversal:
    """测试 FacetChart 遍历"""

    def test_facet_chart_type_recognition(self):
        """测试 FacetChart 类型识别"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6], "cat": ["a", "b", "a"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart.facet(column="cat")
        
        assert get_chart_type(facet) == ChartType.FACET
        assert is_composite_chart(facet)
        assert get_container_type(facet) == "facet"

    def test_facet_chart_traversal_path(self):
        """测试 FacetChart 遍历路径"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart.facet(column="cat")
        
        nodes = list(traverse_chart(facet))
        
        # 应该有2个节点：facet 本身 + 子图
        assert len(nodes) == 2
        
        # 第一个节点是 facet
        assert nodes[0].chart_type == ChartType.FACET
        assert len(nodes[0].path) == 0
        assert str(nodes[0].path) == ""
        
        # 第二个节点是子图
        assert nodes[1].chart_type == ChartType.UNIT
        assert len(nodes[1].path) == 1
        assert nodes[1].path.parts == (("facet", 0),)
        assert str(nodes[1].path) == "facet[0]"

    def test_facet_chart_parent_reference(self):
        """测试 FacetChart 父子关系"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart.facet(column="cat")
        
        nodes = list(traverse_chart(facet))
        
        # 根节点没有父节点
        assert nodes[0].parent is None
        assert nodes[0].chart_type == ChartType.FACET
        
        # 子节点的父节点是根节点
        assert nodes[1].parent is not None
        assert nodes[1].parent.chart_type == ChartType.FACET
        assert nodes[1].parent is nodes[0]

    def test_facet_chart_traversal_order(self):
        """测试 FacetChart 遍历顺序"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart.facet(column="cat")
        
        # 前序遍历
        nodes_pre = list(traverse_chart(facet, order="pre"))
        types_pre = [n.chart_type for n in nodes_pre]
        assert types_pre == [ChartType.FACET, ChartType.UNIT]
        
        # 后序遍历
        nodes_post = list(traverse_chart(facet, order="post"))
        types_post = [n.chart_type for n in nodes_post]
        assert types_post == [ChartType.UNIT, ChartType.FACET]

    def test_facet_chart_spec_unchanged(self):
        """测试 FacetChart 遍历后 to_dict() 输出不变"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6], "cat": ["a", "b", "a"]})
        chart = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart.facet(column="cat")
        
        # 获取原始 spec
        original_spec = facet.to_dict()
        
        # 执行遍历
        list(traverse_chart(facet))
        collect_unit_charts(facet)
        
        # 验证 spec 没有改变
        assert facet.to_dict() == original_spec

    def test_nested_facet_in_composite(self):
        """测试嵌套在复合图表中的 FacetChart"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        chart1 = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart1.facet(column="cat")
        chart2 = alt.Chart(data).mark_line().encode(x="x", y="y")
        
        hconcat = facet | chart2
        
        nodes = list(traverse_chart(hconcat))
        
        # 应该有4个节点：
        # 1. hconcat
        # 2. facet
        # 3. chart1 (facet 的子图)
        # 4. chart2
        assert len(nodes) == 4
        
        # 检查路径
        assert nodes[0].path.to_tuple() == ()  # hconcat
        assert nodes[1].path.to_tuple() == (0,)  # facet
        assert nodes[2].path.to_tuple() == (0, 0)  # chart1
        assert nodes[3].path.to_tuple() == (1,)  # chart2
        
        # 检查类型
        assert nodes[0].chart_type == ChartType.HCONCAT
        assert nodes[1].chart_type == ChartType.FACET
        assert nodes[2].chart_type == ChartType.UNIT
        assert nodes[3].chart_type == ChartType.UNIT
        
        # 检查字符串路径
        assert str(nodes[0].path) == ""
        assert str(nodes[1].path) == "hconcat[0]"
        assert str(nodes[2].path) == "hconcat[0].facet[0]"
        assert str(nodes[3].path) == "hconcat[1]"

    def test_nested_facet_parent_chain(self):
        """测试嵌套 FacetChart 的父节点链"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        chart1 = alt.Chart(data).mark_point().encode(x="x", y="y")
        facet = chart1.facet(column="cat")
        chart2 = alt.Chart(data).mark_line().encode(x="x", y="y")
        
        hconcat = facet | chart2
        
        nodes = list(traverse_chart(hconcat))
        
        # 检查父节点链
        # chart1 (nodes[2]) -> facet (nodes[1]) -> hconcat (nodes[0])
        assert nodes[2].parent is nodes[1]
        assert nodes[1].parent is nodes[0]
        assert nodes[0].parent is None
        assert nodes[3].parent is nodes[0]


class TestRepeatChartTraversal:
    """测试 RepeatChart 遍历"""

    def test_repeat_chart_type_recognition(self):
        """测试 RepeatChart 类型识别"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart.repeat(["x", "y"])
        
        assert get_chart_type(repeat) == ChartType.REPEAT
        assert is_composite_chart(repeat)
        assert get_container_type(repeat) == "repeat"

    def test_repeat_chart_traversal_path(self):
        """测试 RepeatChart 遍历路径"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart.repeat(["x", "y"])
        
        nodes = list(traverse_chart(repeat))
        
        assert len(nodes) == 2
        
        assert nodes[0].chart_type == ChartType.REPEAT
        assert len(nodes[0].path) == 0
        assert str(nodes[0].path) == ""
        
        assert nodes[1].chart_type == ChartType.UNIT
        assert len(nodes[1].path) == 1
        assert nodes[1].path.parts == (("repeat", 0),)
        assert str(nodes[1].path) == "repeat[0]"

    def test_repeat_chart_parent_reference(self):
        """测试 RepeatChart 父子关系"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart.repeat(["x", "y"])
        
        nodes = list(traverse_chart(repeat))
        
        assert nodes[0].parent is None
        assert nodes[0].chart_type == ChartType.REPEAT
        
        assert nodes[1].parent is not None
        assert nodes[1].parent.chart_type == ChartType.REPEAT
        assert nodes[1].parent is nodes[0]

    def test_repeat_chart_traversal_order(self):
        """测试 RepeatChart 遍历顺序"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart.repeat(["x", "y"])
        
        nodes_pre = list(traverse_chart(repeat, order="pre"))
        types_pre = [n.chart_type for n in nodes_pre]
        assert types_pre == [ChartType.REPEAT, ChartType.UNIT]
        
        nodes_post = list(traverse_chart(repeat, order="post"))
        types_post = [n.chart_type for n in nodes_post]
        assert types_post == [ChartType.UNIT, ChartType.REPEAT]

    def test_repeat_chart_spec_unchanged(self):
        """测试 RepeatChart 遍历后 to_dict() 输出不变"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        chart = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart.repeat(["x", "y"])
        
        original_spec = repeat.to_dict()
        
        list(traverse_chart(repeat))
        collect_unit_charts(repeat)
        
        assert repeat.to_dict() == original_spec

    def test_nested_repeat_in_composite(self):
        """测试嵌套在复合图表中的 RepeatChart"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart1 = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart1.repeat(["x", "y"])
        chart2 = alt.Chart(data).mark_line().encode(x="x", y="y")
        
        hconcat = repeat | chart2
        
        nodes = list(traverse_chart(hconcat))
        
        assert len(nodes) == 4
        
        assert nodes[0].path.to_tuple() == ()
        assert nodes[1].path.to_tuple() == (0,)
        assert nodes[2].path.to_tuple() == (0, 0)
        assert nodes[3].path.to_tuple() == (1,)
        
        assert nodes[0].chart_type == ChartType.HCONCAT
        assert nodes[1].chart_type == ChartType.REPEAT
        assert nodes[2].chart_type == ChartType.UNIT
        assert nodes[3].chart_type == ChartType.UNIT
        
        assert str(nodes[0].path) == ""
        assert str(nodes[1].path) == "hconcat[0]"
        assert str(nodes[2].path) == "hconcat[0].repeat[0]"
        assert str(nodes[3].path) == "hconcat[1]"

    def test_nested_repeat_parent_chain(self):
        """测试嵌套 RepeatChart 的父节点链"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        chart1 = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart1.repeat(["x", "y"])
        chart2 = alt.Chart(data).mark_line().encode(x="x", y="y")
        
        hconcat = repeat | chart2
        
        nodes = list(traverse_chart(hconcat))
        
        assert nodes[2].parent is nodes[1]
        assert nodes[1].parent is nodes[0]
        assert nodes[0].parent is None
        assert nodes[3].parent is nodes[0]

    def test_complex_nested_facet_and_repeat(self):
        """测试复杂嵌套：facet 和 repeat 混合"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        
        chart1 = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart1.repeat(["x", "y"])
        
        chart2 = alt.Chart(data).mark_line().encode(x="x", y="y")
        facet = chart2.facet(column="cat")
        
        hconcat = repeat | facet
        
        nodes = list(traverse_chart(hconcat))
        
        assert len(nodes) == 5
        
        assert nodes[0].path.to_tuple() == ()
        assert nodes[1].path.to_tuple() == (0,)
        assert nodes[2].path.to_tuple() == (0, 0)
        assert nodes[3].path.to_tuple() == (1,)
        assert nodes[4].path.to_tuple() == (1, 0)
        
        assert nodes[0].chart_type == ChartType.HCONCAT
        assert nodes[1].chart_type == ChartType.REPEAT
        assert nodes[2].chart_type == ChartType.UNIT
        assert nodes[3].chart_type == ChartType.FACET
        assert nodes[4].chart_type == ChartType.UNIT
        
        assert str(nodes[0].path) == ""
        assert str(nodes[1].path) == "hconcat[0]"
        assert str(nodes[2].path) == "hconcat[0].repeat[0]"
        assert str(nodes[3].path) == "hconcat[1]"
        assert str(nodes[4].path) == "hconcat[1].facet[0]"
        
        assert nodes[0].parent is None
        assert nodes[1].parent is nodes[0]
        assert nodes[2].parent is nodes[1]
        assert nodes[3].parent is nodes[0]
        assert nodes[4].parent is nodes[3]

    def test_facet_and_repeat_spec_compatibility(self):
        """测试 facet 和 repeat 混合使用时 spec 兼容性"""
        import pandas as pd
        
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "cat": ["a", "b"]})
        
        chart1 = alt.Chart(data).mark_point().encode(
            alt.X(alt.repeat(), type="quantitative"),
            alt.Y("y", type="quantitative")
        )
        repeat = chart1.repeat(["x", "y"])
        
        chart2 = alt.Chart(data).mark_line().encode(x="x", y="y")
        facet = chart2.facet(column="cat")
        
        hconcat = repeat | facet
        
        original_spec = hconcat.to_dict()
        
        list(traverse_chart(hconcat))
        collect_unit_charts(hconcat)
        flatten_chart(hconcat)
        
        assert hconcat.to_dict() == original_spec
