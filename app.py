"""臺北 YouBike 空站觀察：115-1 地理資訊系統運用程式的 App 範本。

執行方式：在終端機輸入 solara run app.py
"""

from pathlib import Path

from ipyleaflet import TileLayer, WidgetControl
import ipywidgets as widgets
import ipyvue
import leafmap.leafmap as leafmap
import pandas as pd
import plotly.express as px
import solara
import history

DATA_PATH = Path(__file__).parent / "data" / "w3_youbike_long3.csv"

# 讀檔放在元件外面：App 啟動時只讀一次，切換選項時不會重新讀檔。
# sno、act 指定為字串，避免被自動轉成整數（W3 的 read_json 陷阱，read_csv 也一樣）。
df = pd.read_csv(DATA_PATH, dtype={"sno": str, "act": str})
print("[效能測試]正在載入csv檔") #檢驗csv是否重複讀檔
df = df[df["act"] == "1"]  # 只看營運中的站

行政區對照_PATH = Path(__file__).parent / "data" / "station_uid_township.csv"
行政區對照 = pd.read_csv(行政區對照_PATH, dtype={"StationUID": str})

時段們 = sorted(df["時段"].unique())
行政區們 = ["全部行政區"] + sorted(df["sarea"].unique())

# reactive：值改變時，用到它的元件會自動重新執行。
門檻 = solara.reactive(0)
時段 = solara.reactive(時段們[0])
行政區 = solara.reactive("全部行政區")

# 依可借車數分五級，使用適合色覺辨識的 Cividis 順序色帶。
分級顏色 = {
    "0 輛（空站）": "#00204C",
    "1–2 輛": "#575D6D",
    "3–5 輛": "#8C8981",
    "6–10 輛": "#C8B978",
    "11 輛以上": "#FFEA46",
}


def 各區空站比例(資料, 門檻值):
    """計算各區的站數、空站數與空站比例（可借車 <= 門檻值 算空站）。"""
    資料 = 資料.assign(空站=資料["available_rent_bikes"] <= 門檻值)
    表 = 資料.groupby("sarea").agg(站數=("sno", "size"), 空站數=("空站", "sum")) 
    表["空站比例"] = (表["空站數"] / 表["站數"]).round(3)
    return 表.sort_values("空站比例", ascending=False).reset_index()


def 可借車分級(可借車數):
    """依站點可借車數回傳分級名稱。"""
    if 可借車數 == 0:
        return "0 輛（空站）"
    if 可借車數 <= 2:
        return "1–2 輛"
    if 可借車數 <= 5:
        return "3–5 輛"
    if 可借車數 <= 10:
        return "6–10 輛"
    return "11 輛以上"


def 各級距站數(資料):
    """計算目前篩選資料中，各可借車級距的站數。"""
    表 = 資料.copy()
    表["可借車級距"] = 表["available_rent_bikes"].map(可借車分級)
    表 = 表["可借車級距"].value_counts().reindex(分級顏色, fill_value=0)
    return 表.rename_axis("可借車級距").rename("站數").reset_index()


def 建立站點地圖(資料, 行政區名稱):
    """用 Leafmap 顯示分級站點，並明確加入 OpenStreetMap 底圖。"""
    有座標資料 = 資料.dropna(subset=["latitude", "longitude"])
    if 有座標資料.empty:
        return None

    中心緯度 = float(有座標資料["latitude"].mean())
    中心經度 = float(有座標資料["longitude"].mean())
    地圖 = leafmap.Map(
        center=(中心緯度, 中心經度),
        zoom=14 if 行政區名稱 != "全部行政區" else 12,
        height="min(40vh, 360px)",
        scroll_wheel_zoom=True,
        draw_control=False,
        measure_control=False,
    )
    地圖.layout.width = "100%"

    # 移除 Leafmap 預設圖層，再明確加入底圖，避免部署時依賴隱含預設值。
    地圖.layers = ()
    地圖.add_layer(
        TileLayer(
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            attribution="© OpenStreetMap contributors",
            name="OpenStreetMap",
        )
    )

    站點特徵 = []
    for 站 in 有座標資料.itertuples():
        可借車數 = int(站.available_rent_bikes)
        級距 = 可借車分級(可借車數)
        站點特徵.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(站.longitude), float(站.latitude)],
                },
                "properties": {
                    "站名": str(站.sna),
                    "可借車數": 可借車數,
                    "可借車級距": 級距,
                },
            }
        )

    def 站點樣式(特徵):
        """依每個站點的可借車級距設定圓點顏色。"""
        級距 = 特徵["properties"]["可借車級距"]
        return {
            "radius": 6,
            "color": "#ffffff",
            "weight": 1,
            "fillColor": 分級顏色[級距],
            "fillOpacity": 0.9,
        }

    地圖.add_geojson(
        {"type": "FeatureCollection", "features": 站點特徵},
        layer_name="YouBike 站點",
        style_callback=站點樣式,
        point_style={"radius": 6},
        info_mode="on_click",
        fields=["站名", "可借車數"],
        zoom_to_layer=False,
    )

    地圖.add_legend(
        title="可借車數（輛）",
        legend_dict=分級顏色,
        position="bottomright",
        shape_type="circle",
    )
    return 地圖


@solara.component
def Page():
    solara.Title("YouBike 空站觀察")
    solara.Markdown("# 臺北 YouBike 各區空站比例")
    solara.Markdown(
        "### 資料與地圖來源\n"
        "- 資料來源：[臺北市 YouBike 2.0 即時資料（臺北市資料大平臺）]"
        "(https://tcgbusfs.blob.core.windows.net/dotapp/youbike/v2/youbike_immediate.json)，"
        "依政府資料開放授權條款第 1 版使用。\n"
        f"- 資料時段：{時段.value}（目前選取時段）。\n"
        "- 底圖來源：OpenStreetMap contributors；"
        "[底圖著作權與使用說明](https://www.openstreetmap.org/copyright)。"
    )

    # 篩選控制項採直向排列，手機窄螢幕也能使用完整寬度。
    with solara.Column(
        style={
            "width": "75%",
            "max-width": "480px",
            "margin": "0 auto",
            "box-sizing": "border-box",
        }
    ):
        solara.SliderInt("空站門檻：可借車 ≤", value=門檻, min=0, max=5)
        solara.Select("選擇行政區", value=行政區, values=行政區們)
        solara.Select("選擇時段", value=時段, values=時段們)

    當時 = df[df["時段"] == 時段.value]
    if 行政區.value != "全部行政區":
        當時 = 當時[當時["sarea"] == 行政區.value]

    solara.Markdown("## YouBike 站點地圖")
    # 門檻滑桿不影響站點位置與可借車級距，因此不列入地圖快取依賴。
    # 行政區或時段改變時才建立新的地圖元件。
    地圖 = solara.use_memo(
        lambda: 建立站點地圖(當時, 行政區.value),
        dependencies=[行政區.value, 時段.value],
        debug_name="YouBike 站點地圖",
    )
    if 地圖 is None:
        solara.Warning("目前篩選條件沒有可顯示的站點。")
    else:
        # isolation 避免地圖控制項的圖層順序蓋住頁面其他內容。
        with solara.Div(
            style={
                "width": "75%",
                "max-width": "100%",
                "min-width": "0",
                "margin": "0",
                "isolation": "isolate",
            }
        ):
            solara.display(地圖)

    表 = 各區空站比例(當時, 門檻.value)

    if 行政區.value == "全部行政區":
        圖表標題 = f"{時段.value}，可借車 ≤ {門檻.value} 算空站（只算營運中的站）"
    else:
        圖表標題 = f"{行政區.value}，{時段.value}，可借車 ≤ {門檻.value} 算空站（只算營運中的站）"

    圖 = px.bar(
        表,
        x="空站比例",
        y="sarea",
        orientation="h",
        title=圖表標題,
        labels={"sarea": "", "空站比例": "空站比例"},
    )
    # 每區給 30 px 高度，行政區名稱才不會被 Plotly 自動隔行省略；換成區數更多的縣市也適用。
    圖.update_layout(
        autosize=True,
        yaxis={"categoryorder": "total ascending"},
        xaxis_tickformat=".0%",
        height=150 + 30 * len(表),
        margin={"l": 12, "r": 12, "t": 70, "b": 35},
        title={"font": {"size": 16}},
    )
    with solara.Div(
        style={"width": "75%", "max-width": "100%", "min-width": "0", "margin": "0"}
    ):
        solara.FigurePlotly(圖)

    with solara.Div(
        style={"width": "75%", "max-width": "100%", "min-width": "0", "margin": "0"}
    ):
        solara.DataFrame(表, scrollable=False)

    級距站數表 = 各級距站數(當時)
    if 行政區.value == "全部行政區":
        級距圖標題 = f"{時段.value} 各可借車級距站數"
    else:
        級距圖標題 = f"{行政區.value}・{時段.value} 各可借車級距站數"

    級距圖 = px.bar(
        級距站數表,
        x="可借車級距",
        y="站數",
        title=級距圖標題,
        color="可借車級距",
        color_discrete_map=分級顏色,
        category_orders={"可借車級距": list(分級顏色)},
        labels={"可借車級距": "可借車數（輛）", "站數": "站數"},
    )
    級距圖.update_layout(
        autosize=True,
        height=340,
        showlegend=False,
        margin={"l": 12, "r": 12, "t": 70, "b": 45},
        title={"font": {"size": 16}},
        xaxis={"tickangle": 0, "tickfont": {"size": 10}},
    )

    solara.Markdown("## 目前篩選站點的可借車級距")
    with solara.Div(
        style={"width": "75%", "max-width": "100%", "min-width": "0", "margin": "0"}
    ):
        solara.FigurePlotly(級距圖)
    with solara.Div(
        style={"width": "75%", "max-width": "100%", "min-width": "0", "margin": "0"}
    ):
        solara.DataFrame(級距站數表, scrollable=False)


#保留原本台北頁面，讓新頁面可以和它一起呈現。
台北市YouBike頁面 = Page

#W12
from tdx import 即時模式, 取得即時資料


ipyvue.define_module(
    "youbike-page-visibility-timer",
    code='''
import { h } from "vue";

export const PageVisibilityTimer = {
  data() {
    return { timerId: null, visibilityHandler: null };
  },
  methods: {
    tick() {},
    startTimer() {
      if (this.timerId === null) {
        this.timerId = window.setInterval(() => this.tick(), 60_000);
      }
    },
    stopTimer() {
      if (this.timerId !== null) {
        window.clearInterval(this.timerId);
        this.timerId = null;
      }
    },
    removeVisibilityHandler() {
      document.removeEventListener("visibilitychange", this.visibilityHandler);
      this.stopTimer();
    },
  },
  mounted() {
    this.visibilityHandler = () => {
      if (document.visibilityState === "visible") {
        this.tick();
        this.startTimer();
      } else {
        this.stopTimer();
      }
    };
    document.addEventListener("visibilitychange", this.visibilityHandler);
    if (document.visibilityState === "visible") {
      this.startTimer();
    }
  },
  beforeDestroy() {
    this.removeVisibilityHandler();
  },
  beforeUnmount() {
    this.removeVisibilityHandler();
  },
  render() {
    return h("span", { style: { display: "none" } });
  },
};
''',
)


@solara.component_vue(
    esm_module="youbike-page-visibility-timer",
    esm_export="PageVisibilityTimer",
)
def 頁面可見時計時器(event_tick):
    pass


狀態樣式 = {
    "空車": {"顏色": "#D55E00", "大小": 11},
    "滿站": {"顏色": "#0072B2", "大小": 9},
    "正常": {"顏色": "#009E73", "大小": 7},
    "暫停營運": {"顏色": "#777777", "大小": 5},
}
狀態篩選 = solara.reactive("全部狀態")


def 計算狀態指標(全部資料, 顯示資料, 篩選狀態):
    """依目前按鈕選項回傳要顯示的指標卡片。"""
    if 篩選狀態 == "全部狀態":
        指標 = []
        for 狀態名稱 in ["空車", "滿站", "正常", "暫停營運"]:
            站數 = int((全部資料["狀態"] == 狀態名稱).sum())
            指標.append((f"{狀態名稱}站數", f"{站數} 站", ""))

        可借車總數 = int(全部資料["可借車"].fillna(0).sum())
        指標.append(("可借車輛總數", f"{可借車總數} 輛", ""))
        return 指標

    站數 = len(顯示資料)
    可借車總數 = int(顯示資料["可借車"].fillna(0).sum())

    if 篩選狀態 == "空車":
        尚有營運的總站數 = int((全部資料["狀態"] != "暫停營運").sum())
        if 尚有營運的總站數 == 0:
            比例文字 = "不適用"
        else:
            比例文字 = f"{站數 / 尚有營運的總站數 * 100:.1f}%"

        可還車空位總數 = int(顯示資料["可還空位"].fillna(0).sum())
        return [
            ("空車站數", f"{站數} 站", ""),
            (
                "空車站數比例",
                比例文字,
                f"空車站數 ÷ 尚有營運的總站數（{尚有營運的總站數} 站）",
            ),
            ("可還車空位總數", f"{可還車空位總數} 個", ""),
        ]

    if 篩選狀態 == "滿站":
        尚有營運的總站數 = int((全部資料["狀態"] != "暫停營運").sum())
        if 尚有營運的總站數 == 0:
            比例文字 = "不適用"
        else:
            比例文字 = f"{站數 / 尚有營運的總站數 * 100:.1f}%"

        return [
            ("滿站站數", f"{站數} 站", ""),
            (
                "滿站站數比例",
                比例文字,
                f"滿站站數 ÷ 尚有營運的總站數（{尚有營運的總站數} 站）",
            ),
            ("可借車輛總數", f"{可借車總數} 輛", ""),
        ]

    if 篩選狀態 == "正常":
        return [
            ("正常站數", f"{站數} 站", ""),
            ("可借車輛總數", f"{可借車總數} 輛", ""),
        ]

    return [("暫停營運站數", f"{站數} 站", "")]


def 計算各區統計(資料):
    """合併鄉鎮市區對照，計算各區總站數、空站數和滿站數。"""
    合併資料 = 資料.merge(
        行政區對照,
        on="StationUID",
        how="left",
        validate="one_to_one",
    )
    未對應行政區數 = int(合併資料["鄉鎮市區"].isna().sum())
    有行政區資料 = 合併資料.dropna(subset=["鄉鎮市區"]).copy()

    if 有行政區資料.empty:
        空表 = pd.DataFrame(
            columns=["鄉鎮市區", "總站數", "空站數", "滿站數", "營運站數", "空站比例", "空站比例(%)"]
        )
        return 空表, 未對應行政區數

    有行政區資料["空站"] = (有行政區資料["狀態"] == "空車").astype(int)
    有行政區資料["滿站"] = (有行政區資料["狀態"] == "滿站").astype(int)
    有行政區資料["營運中"] = (有行政區資料["狀態"] != "暫停營運").astype(int)

    統計表 = (
        有行政區資料.groupby("鄉鎮市區")
        .agg(
            總站數=("StationUID", "size"),
            空站數=("空站", "sum"),
            滿站數=("滿站", "sum"),
            營運站數=("營運中", "sum"),
        )
        .reset_index()
    )
    統計表["空站比例"] = float("nan")
    有營運站的區 = 統計表["營運站數"] > 0
    統計表.loc[有營運站的區, "空站比例"] = (
        統計表.loc[有營運站的區, "空站數"]
        / 統計表.loc[有營運站的區, "營運站數"]
    )
    統計表["空站比例(%)"] = (統計表["空站比例"] * 100).round(1)
    統計表 = 統計表.sort_values("總站數", ascending=True).reset_index(drop=True)
    return 統計表, 未對應行政區數


def 建立各區空站比例圖(統計表):
    """建立各鄉鎮市區空站比例橫條圖。"""
    圖 = px.bar(
        統計表,
        x="空站比例",
        y="鄉鎮市區",
        orientation="h",
        title="各鄉鎮市區空站比例",
        labels={"鄉鎮市區": "", "空站比例": "空站比例"},
    )
    圖.update_layout(
        autosize=True,
        xaxis_tickformat=".0%",
        yaxis={"categoryorder": "array", "categoryarray": 統計表["鄉鎮市區"].tolist()},
        height=150 + 28 * len(統計表),
        margin={"l": 12, "r": 12, "t": 65, "b": 35},
        title={"font": {"size": 16}},
    )
    return 圖


def 建立各區站數圖(統計表):
    """建立各區總站數、空站數和滿站數的分組橫條圖。"""
    長表 = 統計表.melt(
        id_vars="鄉鎮市區",
        value_vars=["總站數", "空站數", "滿站數"],
        var_name="統計項目",
        value_name="站數",
    )
    圖 = px.bar(
        長表,
        x="站數",
        y="鄉鎮市區",
        color="統計項目",
        barmode="group",
        title="各鄉鎮市區站數統計",
        labels={"鄉鎮市區": "", "站數": "站數", "統計項目": ""},
        category_orders={"鄉鎮市區": 統計表["鄉鎮市區"].tolist()},
    )
    圖.update_layout(
        autosize=True,
        height=150 + 28 * len(統計表),
        margin={"l": 12, "r": 12, "t": 65, "b": 35},
        title={"font": {"size": 16}},
    )
    return 圖


def 建立狀態地圖(資料, 抓取時間文字):
    """用色盲友善顏色與不同圓點大小表示站點狀態。"""
    有座標資料 = 資料.dropna(subset=["經度", "緯度"])
    if 有座標資料.empty:
        return None

    中心緯度 = float(有座標資料["緯度"].mean())
    中心經度 = float(有座標資料["經度"].mean())
    地圖 = leafmap.Map(
        center=(中心緯度, 中心經度),
        zoom=11,
        height="min(65vh, 640px)",
        scroll_wheel_zoom=True,
        draw_control=False,
        measure_control=False,
    )
    地圖.layout.width = "100%"
    地圖.layers = ()
    地圖.add_layer(
        TileLayer(
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            attribution="© OpenStreetMap contributors",
            name="OpenStreetMap",
        )
    )

    狀態圖例列 = []
    for 狀態, 樣式 in 狀態樣式.items():
        圓點直徑 = 樣式["大小"] * 2
        狀態圖例列.append(
            '<div style="display:flex; align-items:center; gap:8px; margin:4px 0;">'
            f'<span style="display:inline-block; flex:none; width:{圓點直徑}px; '
            f'height:{圓點直徑}px; border-radius:50%; background:{樣式["顏色"]}; '
            'border:1px solid #202020;"></span>'
            f"<span>{狀態}</span></div>"
        )
    圖例 = widgets.HTML(
        value=(
            '<div style="background:#ffffff; padding:7px 10px; '
            'border:1px solid #777777; border-radius:4px; color:#202020; '
            'font-size:12px; line-height:1.4;">'
            '<strong>站點狀態</strong>'
            f"{''.join(狀態圖例列)}</div>"
        )
    )
    地圖.add_control(WidgetControl(widget=圖例, position="topright"))

    站點特徵 = []
    for 站 in 有座標資料.itertuples():
        可借車數 = "無資料" if pd.isna(站.可借車) else int(站.可借車)
        可還空位 = "無資料" if pd.isna(站.可還空位) else int(站.可還空位)
        站點特徵.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(站.經度), float(站.緯度)],
                },
                "properties": {
                    "站名": str(站.站名),
                    "狀態": str(站.狀態),
                    "可借車數": 可借車數,
                    "可還空位": 可還空位,
                },
            }
        )

    def 站點樣式(特徵):
        """依站點狀態設定圓點顏色與大小。"""
        狀態 = 特徵["properties"]["狀態"]
        樣式 = 狀態樣式[狀態]
        return {
            "radius": 樣式["大小"],
            "color": "#202020",
            "weight": 1.5,
            "fillColor": 樣式["顏色"],
            "fillOpacity": 0.9,
        }

    地圖.add_geojson(
        {"type": "FeatureCollection", "features": 站點特徵},
        layer_name="YouBike 站點狀態",
        style_callback=站點樣式,
        point_style={"radius": 7},
        info_mode="on_click",
        fields=["站名", "狀態", "可借車數", "可還空位"],
        zoom_to_layer=False,
    )
    時間標籤 = widgets.HTML(
        value=(
            '<div style="background:#ffffff; padding:8px 10px; '
            'border:1px solid #777777; border-radius:4px; color:#202020; '
            'font-size:12px; line-height:1.5;">'
            f'<strong>即時資料抓取時間</strong><br>{抓取時間文字}'
            "</div>"
        )
    )
    地圖.add_control(WidgetControl(widget=時間標籤, position="bottomleft"))
    return 地圖


def 格式化資料時間(時間):
    """格式化 tdx.py 提供的 TDX UpdateTime。"""
    if 時間 is None or pd.isna(時間):
        return "無資料"
    if hasattr(時間, "strftime"):
        return 時間.strftime("%Y-%m-%d %H:%M:%S %Z")
    return str(時間)


def 取得抓取時間說明(回應):
    """依目前資料來源與更新結果說明即時資料抓取時間。"""
    抓取時間 = 回應["抓取時間"]
    if 抓取時間 is None:
        if 即時模式:
            return "尚未成功抓取；目前顯示快照"
        return "快照模式，沒有即時抓取時間"

    格式化時間 = 格式化資料時間(抓取時間)
    if 回應["錯誤"]:
        return f"最後成功抓取時間：{格式化時間}；最近一次更新失敗"
    return 格式化時間


@solara.component
def 高雄市YouBike頁面():
    更新刻度 = solara.use_reactive(0)

    def 通知頁面檢查快取(_事件=None):
        更新刻度.value += 1

    頁面可見時計時器(event_tick=通知頁面檢查快取)
    更新刻度.value

    solara.Title("高雄 YouBike 站點即時狀態地圖")
    solara.Markdown("# 高雄 YouBike 站點即時狀態地圖")

    回應 = 取得即時資料("Kaohsiung")
    資料 = 回應["表"]
    if 狀態篩選.value == "全部狀態":
        顯示資料 = 資料
    else:
        顯示資料 = 資料[資料["狀態"] == 狀態篩選.value]

    指標列表 = 計算狀態指標(資料, 顯示資料, 狀態篩選.value)

    solara.Markdown("## 指標")
    卡片樣式 = {
        "padding": "6px 7px",
        "border": "1px solid #d8dee4",
        "border-radius": "10px",
        "background-color": "#cad1aa",
        "min-width": "0",
        "font-size": "12px",
        "overflow-wrap": "anywhere",
    }
    with solara.Div(
        style={
            "display": "grid",
            "grid-template-columns": "repeat(3, minmax(0, 1fr))",
            "gap": "6px",
            "margin": "8px 0 20px",
        }
    ):
        for 指標名稱, 指標值, 補充說明 in 指標列表:
            with solara.Div(style=卡片樣式):
                solara.Markdown(f"**{指標名稱}**\n\n#### {指標值}\n\n{補充說明}")

    if 回應["錯誤"]:
        solara.Warning(
            f"{回應['錯誤']}；目前顯示資料時間為 {格式化資料時間(回應['資料時間'])}。"
        )
    if 回應["沒有座標"]:
        solara.Warning(f"有 {回應['沒有座標']} 筆可借車資料找不到對應站點資料，未顯示於地圖。")

    地圖 = solara.use_memo(
        lambda: 建立狀態地圖(顯示資料, 取得抓取時間說明(回應)),
        dependencies=[
            狀態篩選.value,
            回應["抓取時間"],
            回應["錯誤"],
            "圓點樣式",
        ],
        debug_name="高雄 YouBike 站點狀態地圖",
    )

    if 顯示資料.empty:
        solara.Warning("目前沒有可顯示的站點資料。")
        return

    if 地圖 is None:
        solara.Warning("目前沒有含座標的站點可顯示。")
        return

    solara.Markdown("## 站點地圖")
    solara.Markdown("選擇狀態以同步篩選地圖與上方指標：")
    with solara.Row(
        style={
            "display": "flex",
            "flex-wrap": "wrap",
            "gap": "8px",
            "margin": "8px 0 12px",
        }
    ):
        for 選項 in ["全部狀態"] + list(狀態樣式):
            solara.Button(
                label=選項,
                on_click=lambda 選取狀態=選項: setattr(狀態篩選, "value", 選取狀態),
                outlined=狀態篩選.value != 選項,
                color="primary",
            )
    with solara.Div(style={"width": "100%", "min-width": "0", "isolation": "isolate"}):
        solara.display(地圖)

    if 即時模式 and 回應["下次更新"] is not None:
        下次更新文字 = 格式化資料時間(回應["下次更新"])
    else:
        下次更新文字 = "快照模式，無下次更新"

    if 即時模式 and 回應["抓取時間"] is not None:
        if 回應["錯誤"]:
            TDX更新時間標籤 = "最後成功資料中的 TDX UpdateTime"
        else:
            TDX更新時間標籤 = "即時資料的 TDX UpdateTime"
    else:
        TDX更新時間標籤 = "快照中的 TDX UpdateTime"

    solara.Markdown(
        "## 資料資訊\n"
        "- **資料來源：** TDX 運輸資料流通服務，高雄市公共自行車站點與車輛資料。\n"
        f"- **即時資料抓取時間：** {取得抓取時間說明(回應)}\n"
        f"- **{TDX更新時間標籤}：** {格式化資料時間(回應['資料時間'])}\n"
        f"- **下次更新時間：** {下次更新文字}"
    )

    solara.Markdown("## 各鄉鎮市區站點統計")
    solara.Markdown(
        "以下統計以全部站點狀態計算，不受上方地圖狀態按鈕影響。"
        "空站比例 = 空站數 ÷ 尚有營運的總站數。"
    )
    統計表, 未對應行政區數 = 計算各區統計(資料)
    if 未對應行政區數:
        solara.Warning(
            f"有 {未對應行政區數} 筆站點沒有鄉鎮市區對照，未納入各區統計。"
        )

    if 統計表.empty:
        solara.Warning("目前沒有可用的鄉鎮市區統計資料。")
    else:
        空站比例圖 = 建立各區空站比例圖(統計表)
        各區站數圖 = 建立各區站數圖(統計表)
        with solara.Div(style={"width": "100%", "min-width": "0"}):
            solara.FigurePlotly(空站比例圖)
            solara.FigurePlotly(各區站數圖)
            solara.DataFrame(
                統計表[["鄉鎮市區", "總站數", "空站數", "滿站數"]],
                scrollable=False,
            )

頁面選擇 = solara.reactive("高雄市")


@solara.component
def 高雄市歷史資料頁面():
    鄉鎮清單 = history.鄉鎮清單()
    if not 鄉鎮清單:
        solara.Warning("目前沒有可用的歷史鄉鎮資料。")
        return

    選擇鄉鎮 = solara.use_reactive(鄉鎮清單[0])
    概況 = history.資料概況()
    小時資料 = history.鄉鎮小時(選擇鄉鎮.value)
    顯示表 = 小時資料[["小時", "快照數", "站次", "空車站次", "空車比例"]].copy()
    顯示表.index = range(1, len(顯示表) + 1)
    顯示表["空車比例"] = (顯示表["空車比例"] * 100).round(1).astype(str) + "%"

    solara.Markdown("## 高雄市 YouBike 歷史資料")
    solara.Markdown(
        "選擇鄉鎮市區後，查看該區各小時的空車比例。"
        "空車比例為該時段空車站次除以站次。"
    )
    solara.Select("選擇鄉鎮市區", value=選擇鄉鎮, values=鄉鎮清單)
    solara.DataFrame(顯示表, scrollable=False)

    折線資料 = 小時資料.melt(
        id_vars="小時",
        value_vars=["空車比例", "全縣市比例"],
        var_name="比較項目",
        value_name="比例",
    )
    折線資料["比較項目"] = 折線資料["比較項目"].replace(
        {"空車比例": 選擇鄉鎮.value, "全縣市比例": "全高雄市平均"}
    )
    圖 = px.line(
        折線資料,
        x="小時",
        y="比例",
        color="比較項目",
        markers=True,
        title=f"{選擇鄉鎮.value}與全高雄市平均各小時空車比例",
        labels={"小時": "小時（臺灣時間）", "比例": "空車比例", "比較項目": ""},
    )
    圖.update_layout(
        autosize=True,
        xaxis={"dtick": 1, "tickmode": "linear"},
        yaxis_tickformat=".0%",
        height=360,
        margin={"l": 12, "r": 12, "t": 65, "b": 40},
        title={"font": {"size": 16}},
    )
    with solara.Div(style={"width": "100%", "min-width": "0"}):
        solara.FigurePlotly(圖)

    solara.Markdown("## 選擇小時查看各鄉鎮市區空車比例")
    有資料小時 = history.有資料小時()
    if not 有資料小時:
        solara.Warning("目前沒有可用的歷史快照小時。")
    else:
        選擇小時 = solara.use_reactive(有資料小時[0])
        solara.Select("選擇小時（臺灣時間）", value=選擇小時, values=有資料小時)
        各區小時資料 = history.各區小時(選擇小時.value)
        各區顯示表 = 各區小時資料.copy()
        各區顯示表["空車比例"] = (各區顯示表["空車比例"] * 100).round(1).astype(str) + "%"
        各區顯示表.index = range(1, len(各區顯示表) + 1)
        solara.DataFrame(各區顯示表, scrollable=False)

        各區圖 = px.bar(
            各區小時資料,
            x="空車比例",
            y="鄉鎮市區",
            orientation="h",
            title=f"臺灣時間 {選擇小時.value:02d} 時各鄉鎮市區空車比例",
            labels={"鄉鎮市區": "", "空車比例": "空車比例"},
            text="空車比例",
        )
        各區圖.update_layout(
            autosize=True,
            xaxis_tickformat=".0%",
            yaxis={"categoryorder": "total ascending"},
            height=150 + 30 * len(各區小時資料),
            margin={"l": 12, "r": 12, "t": 65, "b": 35},
            title={"font": {"size": 16}},
        )
        各區圖.update_traces(texttemplate="%{x:.1%}", textposition="outside", cliponaxis=False)
        with solara.Div(style={"width": "100%", "min-width": "0"}):
            solara.FigurePlotly(各區圖)

    開始時間 = pd.Timestamp(概況["開始"]).strftime("%Y-%m-%d %H:%M")
    結束時間 = pd.Timestamp(概況["結束"]).strftime("%Y-%m-%d %H:%M")
    solara.Markdown(
        "## 資料資訊\n"
        "- **資料來源：** TDX 運輸資料流通服務，高雄市公共自行車即時車位資料。\n"
        f"- **資料時間範圍（臺灣時間）：** {開始時間} 至 {結束時間}\n"
        f"- **快照數：** {int(概況['快照數'])} 次\n"
        "- **此資料非即時資料，不會自動更新。**"
    )


@solara.component
def Page():
    solara.Title("YouBike 站點")
    with solara.Div(
        style={
            "width": "100%",
            "max-width": "390px",
            "margin": "0 auto",
            "padding": "0 12px",
            "box-sizing": "border-box",
            "min-width": "0",
            "overflow-x": "hidden",
        }
    ):
        solara.Markdown("# YouBike 站點")
        solara.Select(
            "選擇頁面",
            value=頁面選擇,
            values=["臺北市", "高雄市", "高雄市歷史頁"],
        )

        if 頁面選擇.value == "臺北市":
            台北市YouBike頁面()
        elif 頁面選擇.value == "高雄市":
            高雄市YouBike頁面()
        else:
            高雄市歷史資料頁面()

