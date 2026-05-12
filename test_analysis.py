import altair as alt

# 测试1: 默认主题
chart1 = alt.Chart('data.csv').mark_bar().encode(x='x:Q')
spec1 = chart1.to_dict()
print('测试1 - 默认主题:')
print(f'  config.view = {spec1.get("config", {}).get("view", {})}')
print()

# 测试2: 启用自定义主题
@alt.theme.register('test_theme', enable=True)
def test_theme():
    return {
        'width': 500,
        'height': 400,
        'config': {
            'view': {'continuousWidth': 600, 'continuousHeight': 500},
            'axis': {'labelFontSize': 14}
        }
    }

chart2 = alt.Chart('data.csv').mark_bar().encode(x='x:Q')
spec2 = chart2.to_dict()
print('测试2 - 自定义主题:')
print(f'  width = {spec2.get("width", "未设置")}')
print(f'  height = {spec2.get("height", "未设置")}')
print(f'  config.view = {spec2.get("config", {}).get("view", {})}')
print(f'  config.axis = {spec2.get("config", {}).get("axis", {})}')
print()

# 测试3: 自定义主题 + 显式图表配置
chart3 = alt.Chart('data.csv', width=800, height=600).mark_bar().encode(x='x:Q')
spec3 = chart3.to_dict()
print('测试3 - 自定义主题 + 显式图表属性:')
print(f'  width = {spec3.get("width", "未设置")}')
print(f'  height = {spec3.get("height", "未设置")}')
print()

# 测试4: 主题中的 config 与 显式 chart config 的合并
chart4 = (alt.Chart('data.csv')
    .mark_bar()
    .encode(x='x:Q')
    .configure_axis(labelFontSize=18, titleFontSize=20)
    .configure_view(stroke='red')
)
spec4 = chart4.to_dict()
print('测试4 - 显式 chart config:')
print(f'  config.axis = {spec4.get("config", {}).get("axis", {})}')
print(f'  config.view = {spec4.get("config", {}).get("view", {})}')
print()

# 清理
alt.theme.enable('default')
alt.theme.unregister('test_theme')
