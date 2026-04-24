import streamlit as st
import requests
import pandas as pd
from datetime import datetime
import time

# 设置页面配置
st.set_page_config(
    page_title="个人早报仪表盘",
    page_icon="🌅",
    layout="wide"
)

# API 配置
HEFENG_WEATHER_KEY = "YOUR_HEFENG_API_KEY"  # 需要用户替换为自己的和风天气 API Key
HEFENG_CITY_ID = "101010100"  # 北京，可根据需要修改
NEWS_API_URL = "https://api.vvhan.com/api/hotlist"  # 使用免费的热搜聚合 API

# 会话状态初始化
if 'weather_data' not in st.session_state:
    st.session_state.weather_data = None
if 'news_data' not in st.session_state:
    st.session_state.news_data = None
if 'last_update' not in st.session_state:
    st.session_state.last_update = None


def get_weather_data():
    """获取天气数据"""
    try:
        # 和风天气 API - 3天天气预报
        weather_url = f"https://devapi.qweather.com/v7/weather/3d?location={HEFENG_CITY_ID}&key={HEFENG_WEATHER_KEY}"
        
        with st.spinner("正在获取天气数据..."):
            response = requests.get(weather_url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            if data.get("code") == "200":
                daily_data = data.get("daily", [])
                processed_data = []
                for day in daily_data:
                    processed_data.append({
                        "日期": day["fxDate"],
                        "最高温度": float(day["tempMax"]),
                        "最低温度": float(day["tempMin"]),
                        "天气状况": day["textDay"],
                        "风向": day["windDirDay"],
                        "风力等级": day["windScaleDay"]
                    })
                return processed_data
            else:
                st.error(f"天气 API 返回错误: {data.get('message', '未知错误')}")
                return None
                
    except requests.exceptions.Timeout:
        st.error("天气 API 请求超时，请稍后重试")
        return None
    except requests.exceptions.ConnectionError:
        st.error("无法连接到天气 API，请检查网络连接")
        return None
    except Exception as e:
        st.error(f"获取天气数据时发生错误: {str(e)}")
        return None


def get_news_data():
    """获取新闻热搜数据"""
    try:
        # 使用免费的热搜聚合 API
        with st.spinner("正在获取新闻热搜..."):
            # 尝试多个数据源
            sources = [
                {"url": "https://api.vvhan.com/api/hotlist", "params": {"type": "zhihuHot"}},
                {"url": "https://api.vvhan.com/api/hotlist", "params": {"type": "wbHot"}},
            ]
            
            all_news = []
            
            for source in sources:
                try:
                    response = requests.get(
                        source["url"], 
                        params=source["params"],
                        timeout=10
                    )
                    response.raise_for_status()
                    
                    data = response.json()
                    
                    if data.get("success") and "data" in data:
                        news_items = data["data"]
                        for idx, item in enumerate(news_items[:5]):  # 每个源取前5条
                            all_news.append({
                                "标题": item.get("title", item.get("hot_word", "")),
                                "热度": item.get("hot", item.get("hot_value", "未知")),
                                "链接": item.get("url", item.get("link", "")),
                                "来源": "知乎" if "zhihu" in str(source) else "微博"
                            })
                except Exception:
                    continue
            
            # 按热度排序并去重
            seen_titles = set()
            unique_news = []
            for news in all_news:
                if news["标题"] not in seen_titles and news["标题"]:
                    seen_titles.add(news["标题"])
                    unique_news.append(news)
            
            return unique_news[:10]  # 返回前10条
            
    except requests.exceptions.Timeout:
        st.error("新闻 API 请求超时，请稍后重试")
        return None
    except requests.exceptions.ConnectionError:
        st.error("无法连接到新闻 API，请检查网络连接")
        return None
    except Exception as e:
        st.error(f"获取新闻数据时发生错误: {str(e)}")
        return None


def refresh_data():
    """刷新所有数据"""
    st.session_state.weather_data = get_weather_data()
    st.session_state.news_data = get_news_data()
    st.session_state.last_update = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# 页面标题
st.title("🌅 个人早报仪表盘")
st.markdown("---")

# 顶部操作区
col1, col2, col3 = st.columns([2, 2, 1])
with col1:
    if st.button("🔄 刷新数据", type="primary"):
        refresh_data()
        st.success("数据已刷新！")

with col3:
    if st.session_state.last_update:
        st.caption(f"最后更新: {st.session_state.last_update}")

st.markdown("---")

# 初始加载数据
if st.session_state.weather_data is None or st.session_state.news_data is None:
    refresh_data()

# 主内容区 - 两栏布局
left_col, right_col = st.columns([1, 1])

# 左侧：天气信息
with left_col:
    st.header("🌡️ 天气预报")
    
    if st.session_state.weather_data:
        # 创建数据框
        weather_df = pd.DataFrame(st.session_state.weather_data)
        
        # 显示当前天气概览
        today = weather_df.iloc[0]
        st.metric(
            label=f"今日天气 ({today['日期']})",
            value=f"{today['天气状况']}",
            delta=f"最高 {today['最高温度']}°C / 最低 {today['最低温度']}°C"
        )
        
        st.info(f"风向: {today['风向']} | 风力等级: {today['风力等级']}")
        
        # 绘制温度趋势图
        st.subheader("📈 气温趋势")
        chart_data = weather_df.melt(
            id_vars=["日期"], 
            value_vars=["最高温度", "最低温度"],
            var_name="温度类型",
            value_name="温度 (°C)"
        )
        
        st.line_chart(
            chart_data.set_index("日期"),
            color=["#FF6B6B", "#4ECDC4"]
        )
        
        # 穿衣建议
        st.subheader("👔 穿衣建议")
        avg_temp = (today["最高温度"] + today["最低温度"]) / 2
        
        if avg_temp > 28:
            clothing_advice = "炎热天气，建议穿着轻薄透气的衣物，如短袖、短裤，注意防晒。"
        elif avg_temp > 20:
            clothing_advice = "温暖舒适，建议穿着长袖衬衫、薄外套或连衣裙。"
        elif avg_temp > 10:
            clothing_advice = "凉爽天气，建议穿着夹克、毛衣等保暖衣物。"
        else:
            clothing_advice = "寒冷天气，建议穿着厚外套、羽绒服，注意保暖。"
        
        st.success(clothing_advice)
        
    else:
        st.warning("无法获取天气数据，请稍后重试")

# 右侧：新闻热搜
with right_col:
    st.header("🔥 新闻热搜")
    
    if st.session_state.news_data:
        # 显示热搜列表
        for idx, news in enumerate(st.session_state.news_data, 1):
            with st.expander(f"{idx}. {news['标题']}", expanded=True):
                col_news1, col_news2 = st.columns([3, 1])
                with col_news1:
                    st.markdown(f"**来源:** {news['来源']}")
                with col_news2:
                    st.markdown(f"**热度:** {news['热度']}")
                
                if news['链接']:
                    st.markdown(f"[查看详情]({news['链接']})")
    else:
        st.warning("无法获取新闻数据，请稍后重试")

# 底部信息
st.markdown("---")
st.caption("📌 提示：请确保已配置有效的和风天气 API Key。点击顶部的刷新按钮可手动更新数据。")
