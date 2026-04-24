import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timedelta
import time
import os
import json
from typing import Optional, List, Dict, Any

# ==================== 配置区域 ====================
st.set_page_config(
    page_title="个人早报仪表盘",
    page_icon="🌅",
    layout="wide"
)

# API 配置 - 支持从环境变量或 Streamlit Secrets 读取
def get_config(key: str, default: Any = None) -> Any:
    """从多个来源获取配置值"""
    # 优先从 Streamlit secrets 读取（安全处理）
    try:
        if hasattr(st, 'secrets'):
            # 尝试获取 secrets，失败时静默返回
            secrets_dict = st.secrets.to_dict()
            if key in secrets_dict:
                return secrets_dict[key]
    except Exception:
        # secrets 不存在或访问出错，继续尝试其他方式
        pass
    
    # 其次从环境变量读取
    if key in os.environ:
        return os.environ[key]
    
    # 默认值
    return default

# 和风天气 API 配置
HEFENG_WEATHER_KEY = get_config("HEFENG_WEATHER_KEY", "YOUR_HEFENG_API_KEY")
HEFENG_CITY_ID = get_config("HEFENG_CITY_ID", "101010100")  # 北京

# 请求配置
REQUEST_TIMEOUT = 15
MAX_RETRIES = 3
RETRY_DELAY = 2  # 秒

# 标准请求头 - 避免被 API 服务器拒绝
STANDARD_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive"
}

# ==================== 模拟数据（备用方案）====================
MOCK_WEATHER_DATA = [
    {
        "日期": datetime.now().strftime("%Y-%m-%d"),
        "最高温度": 28.0,
        "最低温度": 18.0,
        "天气状况": "晴",
        "风向": "东北风",
        "风力等级": "3级"
    },
    {
        "日期": (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d"),
        "最高温度": 26.0,
        "最低温度": 17.0,
        "天气状况": "多云",
        "风向": "东风",
        "风力等级": "2级"
    },
    {
        "日期": (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d"),
        "最高温度": 24.0,
        "最低温度": 16.0,
        "天气状况": "小雨",
        "风向": "南风",
        "风力等级": "4级"
    }
]

MOCK_NEWS_DATA = [
    {
        "标题": "国务院发布2024年经济发展新政策，多项惠民措施将落地",
        "热度": "3.2亿",
        "来源": "央视新闻",
        "链接": ""
    },
    {
        "标题": "科技巨头发布新一代AI大模型，性能提升超300%",
        "热度": "2.8亿",
        "来源": "科技日报",
        "链接": ""
    },
    {
        "标题": "国际体育赛事：中国队斩获多枚金牌，创造历史最佳战绩",
        "热度": "2.1亿",
        "来源": "体育周报",
        "链接": ""
    },
    {
        "标题": "新能源汽车销量持续增长，市场渗透率突破40%",
        "热度": "1.8亿",
        "来源": "财经网",
        "链接": ""
    },
    {
        "标题": "教育改革新方案公布，中小学课程将迎来重大调整",
        "热度": "1.5亿",
        "来源": "中国教育报",
        "链接": ""
    },
    {
        "标题": "医疗保障体系再升级，更多特效药纳入医保目录",
        "热度": "1.3亿",
        "来源": "健康报",
        "链接": ""
    },
    {
        "标题": "5G网络覆盖率再创新高，全国行政村实现全面覆盖",
        "热度": "1.1亿",
        "来源": "通信世界",
        "链接": ""
    },
    {
        "标题": "乡村振兴战略成效显著，农村居民收入持续增长",
        "热度": "9800万",
        "来源": "农民日报",
        "链接": ""
    },
    {
        "标题": "文化产业蓬勃发展，国潮品牌受到年轻人追捧",
        "热度": "8500万",
        "来源": "文化报",
        "链接": ""
    },
    {
        "标题": "环境保护取得新突破，清洁能源发电量占比持续提升",
        "热度": "7200万",
        "来源": "环境报",
        "链接": ""
    }
]

# ==================== 会话状态初始化 ====================
if 'weather_data' not in st.session_state:
    st.session_state.weather_data = None
if 'news_data' not in st.session_state:
    st.session_state.news_data = None
if 'last_update' not in st.session_state:
    st.session_state.last_update = None
if 'api_errors' not in st.session_state:
    st.session_state.api_errors = []
if 'use_mock_data' not in st.session_state:
    st.session_state.use_mock_data = False

# ==================== 核心工具函数 ====================

def make_request_with_retry(
    url: str,
    method: str = "GET",
    headers: Dict = None,
    params: Dict = None,
    max_retries: int = MAX_RETRIES,
    timeout: int = REQUEST_TIMEOUT
) -> Optional[Dict]:
    """
    带重试机制的 HTTP 请求函数
    
    Args:
        url: 请求 URL
        method: HTTP 方法
        headers: 请求头
        params: 查询参数
        max_retries: 最大重试次数
        timeout: 超时时间（秒）
    
    Returns:
        解析后的 JSON 数据，失败返回 None
    """
    if headers is None:
        headers = STANDARD_HEADERS.copy()
    
    last_error = None
    
    for attempt in range(max_retries):
        try:
            if method.upper() == "GET":
                response = requests.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=timeout,
                    allow_redirects=True
                )
            else:
                response = requests.post(
                    url,
                    headers=headers,
                    params=params,
                    timeout=timeout,
                    allow_redirects=True
                )
            
            # 检查 HTTP 状态码
            response.raise_for_status()
            
            # 尝试解析 JSON
            try:
                data = response.json()
                return data
            except json.JSONDecodeError as e:
                last_error = f"JSON 解析失败: {str(e)}"
                if attempt < max_retries - 1:
                    time.sleep(RETRY_DELAY * (attempt + 1))
                    continue
                return None
                
        except requests.exceptions.Timeout as e:
            last_error = f"请求超时 (尝试 {attempt + 1}/{max_retries})"
            if attempt < max_retries - 1:
                time.sleep(RETRY_DELAY * (attempt + 1))
                continue
                
        except requests.exceptions.ConnectionError as e:
            last_error = f"连接错误 (尝试 {attempt + 1}/{max_retries}): {str(e)}"
            if attempt < max_retries - 1:
                time.sleep(RETRY_DELAY * (attempt + 1))
                continue
                
        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code if hasattr(e, 'response') else '未知'
            
            # 处理 403 权限错误
            if status_code == 403:
                last_error = f"权限被拒绝 (403)：请检查 API Key 或 IP/域名授权"
                # 403 错误通常不需要重试，直接返回
                return None
            elif status_code == 401:
                last_error = f"未授权 (401)：API Key 无效或已过期"
                return None
            elif status_code == 404:
                last_error = f"接口不存在 (404)：请检查 API 地址"
                return None
            elif status_code >= 500:
                last_error = f"服务器错误 ({status_code}) (尝试 {attempt + 1}/{max_retries})"
                if attempt < max_retries - 1:
                    time.sleep(RETRY_DELAY * (attempt + 1))
                    continue
            else:
                last_error = f"HTTP 错误 ({status_code}): {str(e)}"
                if attempt < max_retries - 1:
                    time.sleep(RETRY_DELAY * (attempt + 1))
                    continue
                    
        except Exception as e:
            last_error = f"未知错误 (尝试 {attempt + 1}/{max_retries}): {str(e)}"
            if attempt < max_retries - 1:
                time.sleep(RETRY_DELAY * (attempt + 1))
                continue
    
    # 记录错误
    if last_error:
        st.session_state.api_errors.append(last_error)
    
    return None

# ==================== 天气数据获取 ====================

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_weather_data_cached(api_key: str, city_id: str) -> Optional[List[Dict]]:
    """
    缓存的天气数据获取函数
    使用 Streamlit 缓存装饰器，1小时内不重复请求
    """
    # 检查是否使用了占位符 Key
    if api_key == "YOUR_HEFENG_API_KEY" or not api_key:
        st.session_state.api_errors.append("和风天气 API Key 未配置，使用模拟数据")
        return None
    
    # 和风天气 API - 3天天气预报
    # 注意：免费版使用 devapi.qweather.com，付费版使用 api.qweather.com
    base_url = "https://devapi.qweather.com/v7/weather/3d"
    
    params = {
        "location": city_id,
        "key": api_key
    }
    
    # 发送请求
    data = make_request_with_retry(
        url=base_url,
        params=params,
        max_retries=2  # 天气 API 重试 2 次
    )
    
    if data is None:
        return None
    
    # 解析和风天气响应
    # 和风天气返回 code: "200" 表示成功
    code = data.get("code", "")
    
    if code == "200":
        daily_data = data.get("daily", [])
        processed_data = []
        
        for day in daily_data:
            try:
                processed_data.append({
                    "日期": day.get("fxDate", ""),
                    "最高温度": float(day.get("tempMax", 0)),
                    "最低温度": float(day.get("tempMin", 0)),
                    "天气状况": day.get("textDay", "未知"),
                    "风向": day.get("windDirDay", "未知"),
                    "风力等级": day.get("windScaleDay", "未知")
                })
            except (ValueError, TypeError) as e:
                st.session_state.api_errors.append(f"天气数据解析错误: {str(e)}")
                continue
        
        return processed_data if processed_data else None
    
    else:
        # 和风天气错误码处理
        error_messages = {
            "401": "API Key 无效",
            "402": "API Key 已过期",
            "403": "访问被拒绝，请检查 IP/域名授权或 API Key 权限",
            "404": "城市 ID 无效",
            "429": "请求过于频繁，请稍后重试",
            "500": "服务器内部错误"
        }
        
        error_msg = error_messages.get(code, f"未知错误码: {code}")
        st.session_state.api_errors.append(f"和风天气 API 错误: {error_msg}")
        
        return None


def get_weather_data() -> Optional[List[Dict]]:
    """获取天气数据的主函数"""
    st.session_state.api_errors = []
    
    # 尝试获取真实数据
    weather_data = fetch_weather_data_cached(HEFENG_WEATHER_KEY, HEFENG_CITY_ID)
    
    if weather_data:
        st.session_state.use_mock_data = False
        return weather_data
    else:
        # 使用模拟数据作为备用
        st.session_state.use_mock_data = True
        return MOCK_WEATHER_DATA.copy()

# ==================== 新闻数据获取 ====================

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_news_data_cached() -> Optional[List[Dict]]:
    """
    缓存的新闻数据获取函数
    尝试多个数据源，30分钟内不重复请求
    """
    all_news = []
    
    # 数据源配置 - 多个备选数据源
    news_sources = [
        # 数据源 1: 免费热搜聚合 API (知乎热榜)
        {
            "name": "知乎热榜",
            "url": "https://api.vvhan.com/api/hotlist",
            "params": {"type": "zhihuHot"},
            "source_name": "知乎"
        },
        # 数据源 2: 免费热搜聚合 API (微博热搜)
        {
            "name": "微博热搜",
            "url": "https://api.vvhan.com/api/hotlist",
            "params": {"type": "wbHot"},
            "source_name": "微博"
        },
        # 数据源 3: 百度热搜
        {
            "name": "百度热搜",
            "url": "https://api.vvhan.com/api/hotlist",
            "params": {"type": "baiduHot"},
            "source_name": "百度"
        }
    ]
    
    for source in news_sources:
        try:
            data = make_request_with_retry(
                url=source["url"],
                params=source["params"],
                max_retries=2
            )
            
            if data is None:
                continue
            
            # 解析响应
            success = data.get("success", False)
            news_items = []
            
            if success and "data" in data:
                news_items = data["data"]
            elif isinstance(data, list):
                news_items = data
            elif isinstance(data, dict) and "list" in data:
                news_items = data["list"]
            
            # 处理新闻项
            count = 0
            for item in news_items:
                if count >= 4:  # 每个源取前4条
                    break
                
                title = item.get("title", item.get("hot_word", item.get("name", "")))
                
                if not title:
                    continue
                
                hot_value = item.get("hot", item.get("hot_value", item.get("hotValue", "未知")))
                
                if isinstance(hot_value, (int, float)):
                    if hot_value > 100000000:
                        hot_value = f"{hot_value / 100000000:.1f}亿"
                    elif hot_value > 10000:
                        hot_value = f"{hot_value / 10000:.1f}万"
                    else:
                        hot_value = str(hot_value)
                
                all_news.append({
                    "标题": str(title).strip(),
                    "热度": str(hot_value),
                    "来源": source["source_name"],
                    "链接": item.get("url", item.get("link", ""))
                })
                count += 1
                
        except Exception as e:
            st.session_state.api_errors.append(f"{source['name']} 数据处理错误: {str(e)}")
            continue
    
    # 去重
    seen_titles = set()
    unique_news = []
    for news in all_news:
        title = news["标题"]
        if title and title not in seen_titles:
            seen_titles.add(title)
            unique_news.append(news)
    
    return unique_news[:10] if unique_news else None


def get_news_data() -> Optional[List[Dict]]:
    """获取新闻数据的主函数"""
    # 尝试获取真实数据
    news_data = fetch_news_data_cached()
    
    if news_data:
        st.session_state.use_mock_data = False
        return news_data
    else:
        # 使用模拟数据作为备用
        st.session_state.use_mock_data = True
        return MOCK_NEWS_DATA.copy()

# ==================== 刷新数据函数 ====================

def refresh_data():
    """刷新所有数据"""
    # 清除缓存
    fetch_weather_data_cached.clear()
    fetch_news_data_cached.clear()
    
    # 重新获取数据
    with st.spinner("正在刷新数据..."):
        st.session_state.weather_data = get_weather_data()
        st.session_state.news_data = get_news_data()
        st.session_state.last_update = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# ==================== 页面渲染 ====================

# 页面标题
st.title("🌅 个人早报仪表盘")
st.markdown("---")

# 顶部操作区
col1, col2, col3 = st.columns([2, 2, 1])
with col1:
    if st.button("🔄 刷新数据", type="primary", use_container_width=True):
        refresh_data()
        st.success("数据刷新完成！")

with col3:
    if st.session_state.last_update:
        st.caption(f"最后更新: {st.session_state.last_update}")

# 显示数据来源状态
if st.session_state.use_mock_data:
    st.warning("⚠️ 当前使用模拟数据（API 调用失败或未配置）")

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
        try:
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
            
        except Exception as e:
            st.error(f"天气数据展示错误: {str(e)}")
    else:
        st.warning("无法获取天气数据，请稍后重试")

# 右侧：新闻热搜
with right_col:
    st.header("🔥 新闻热搜")
    
    if st.session_state.news_data:
        # 显示热搜列表
        for idx, news in enumerate(st.session_state.news_data, 1):
            try:
                with st.expander(f"{idx}. {news['标题']}", expanded=(idx <= 3)):
                    col_news1, col_news2 = st.columns([3, 1])
                    with col_news1:
                        st.markdown(f"**来源:** {news['来源']}")
                    with col_news2:
                        st.markdown(f"**热度:** {news['热度']}")
                    
                    if news.get('链接'):
                        st.markdown(f"[查看详情]({news['链接']})")
            except Exception as e:
                st.error(f"新闻展示错误: {str(e)}")
    else:
        st.warning("无法获取新闻数据，请稍后重试")

# 底部信息
st.markdown("---")

# API 配置提示
if st.expander("⚙️ 配置说明", expanded=False):
    st.markdown("""
    **和风天气 API 配置步骤：
    
    1. 访问 [和风天气开发者平台](https://dev.qweather.com/) 注册账号
    2. 免费获取 API Key（个人开发者免费额度：1000次/天）
    3. 在控制台配置 IP 白名单或域名授权
    4. 创建 `.streamlit/secrets.toml` 文件配置：
    ```toml
    HEFENG_WEATHER_KEY = "你的APIKey"
    HEFENG_CITY_ID = "101010100"
    ```
    
    **常用城市ID：**
    - 北京: 101010100
    - 上海: 101020100
    - 广州: 101280101
    - 深圳: 101280601
    
    **注意：** 即使不配置 API Key，应用也会使用模拟数据正常运行。
    """)

# 错误日志（仅在有错误时显示）
if st.session_state.api_errors:
    with st.expander("❌ API 调用日志", expanded=False):
        for error in st.session_state.api_errors:
            st.warning(error)

# 底部版权信息
st.caption("📌 提示：数据每30分钟自动缓存，点击刷新按钮可手动更新。即使外部 API 故障时，应用会自动使用模拟数据保证核心功能可用。")
