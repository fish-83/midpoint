"""
中間駅提案アプリ - バックエンド
FastAPI + ダミーデータによるMVP実装

★★★ API連携ポイント ★★★
get_route_info() 関数を実際の経路検索APIに置き換えることで
リアルな所要時間・運賃・乗換情報を取得できます。
"""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Optional
from pathlib import Path
import math
from datetime import datetime

app = FastAPI(title="中間駅提案アプリ")
app.mount("/static", StaticFiles(directory="static"), name="static")

_INDEX_HTML = Path("templates/index.html")


# ============================================================
# 駅の座標データ（東京駅を原点としたおおよその位置、単位:km）
# 将来的にはAPIから取得するか、より精密なデータに置き換え可能
# ============================================================
STATION_COORDS: dict[str, tuple[float, float]] = {
    # 山手線・中央線エリア
    "東京": (0.0, 0.0),
    "有楽町": (-0.8, -0.5),
    "新橋": (-1.5, -1.5),
    "浜松町": (-2.0, -2.5),
    "品川": (-2.5, -6.5),
    "大崎": (-4.0, -5.5),
    "五反田": (-5.0, -5.0),
    "目黒": (-6.0, -4.5),
    "恵比寿": (-6.0, -3.5),
    "渋谷": (-6.0, -2.5),
    "原宿": (-7.0, -1.5),
    "代々木": (-7.5, -0.5),
    "新宿": (-8.0, 1.5),
    "新大久保": (-8.5, 2.5),
    "高田馬場": (-8.0, 3.5),
    "目白": (-8.5, 4.5),
    "池袋": (-7.5, 6.0),
    "大塚": (-5.5, 7.0),
    "巣鴨": (-4.5, 7.0),
    "駒込": (-3.5, 7.0),
    "田端": (-2.0, 7.5),
    "西日暮里": (-1.0, 7.5),
    "日暮里": (-0.5, 7.0),
    "鶯谷": (0.5, 6.5),
    "上野": (2.0, 5.5),
    "御徒町": (1.5, 4.5),
    "秋葉原": (1.5, 3.0),
    "神田": (1.0, 1.5),
    "お茶の水": (0.5, 3.0),
    "水道橋": (-0.5, 3.5),
    # 銀座・丸の内エリア
    "銀座": (-1.0, -1.5),
    "日比谷": (-2.0, -1.0),
    "霞が関": (-3.0, -0.5),
    "溜池山王": (-4.0, -0.5),
    "汐留": (-1.0, -3.0),
    # 赤坂・六本木エリア
    "六本木": (-6.0, -1.5),
    "赤坂": (-5.5, 0.0),
    "赤坂見附": (-5.0, 1.0),
    "青山一丁目": (-6.0, -1.0),
    "表参道": (-7.0, -2.0),
    "永田町": (-4.0, 0.5),
    # 飯田橋・四ツ谷エリア
    "飯田橋": (-2.0, 4.0),
    "市ヶ谷": (-3.5, 3.5),
    "四ツ谷": (-4.5, 2.5),
    # 中野・吉祥寺方面
    "中野": (-12.0, 2.0),
    "吉祥寺": (-18.0, 2.0),
    "立川": (-27.0, 2.0),
    "八王子": (-37.0, -4.0),
    # 渋谷・世田谷方面
    "三軒茶屋": (-9.0, -3.5),
    "下北沢": (-9.5, -2.0),
    "二子玉川": (-14.0, -5.0),
    "町田": (-24.0, -12.0),
    "藤沢": (-20.0, -22.0),
    "相模大野": (-28.0, -15.0),
    # 南部・神奈川方面
    "武蔵小杉": (-10.0, -8.0),
    "川崎": (-7.0, -12.0),
    "横浜": (-9.0, -17.0),
    "蒲田": (-8.0, -11.0),
    # 東部・千葉方面
    "錦糸町": (5.0, 1.5),
    "浅草": (4.5, 5.5),
    "北千住": (6.5, 9.5),
    "西船橋": (12.0, 3.0),
    "船橋": (15.0, 3.0),
    "千葉": (22.0, 2.5),
    "柏": (12.0, 14.0),
    "新木場": (8.0, -3.0),
    "豊洲": (6.0, -1.5),
    # 北部・埼玉方面
    "赤羽": (-5.0, 13.0),
    "浦和": (-4.0, 18.0),
    "大宮": (-6.0, 22.0),
}

# 集合場所の候補駅リスト（主要ターミナル・乗換駅）
CANDIDATE_STATIONS = [
    "新宿", "渋谷", "池袋", "秋葉原", "上野", "東京", "品川",
    "横浜", "新橋", "銀座", "六本木", "恵比寿", "中野", "吉祥寺",
    "三軒茶屋", "下北沢", "二子玉川", "錦糸町", "浅草", "北千住",
    "武蔵小杉", "川崎", "赤羽", "大宮", "蒲田", "立川",
    "お茶の水", "飯田橋", "四ツ谷", "表参道",
]

ALL_STATIONS = sorted(STATION_COORDS.keys())


# ============================================================
# ★★★ API連携ポイント: 以下3関数を置き換えてください ★★★
# ============================================================

def _estimate_fare(distance_km: float) -> int:
    """
    距離から運賃を概算する（JR近郊区間を参考にした簡易計算）
    ★ 将来的には経路検索APIから実際の運賃を取得してください
    """
    brackets = [
        (3, 150), (6, 180), (10, 210), (15, 240),
        (20, 270), (25, 310), (30, 350), (40, 420), (50, 500),
    ]
    for threshold, fare in brackets:
        if distance_km <= threshold:
            return fare
    return 600


def _estimate_transfers(distance_km: float) -> int:
    """
    距離から乗換回数を概算する（目安値）
    ★ 将来的には経路検索APIから実際の乗換回数を取得してください
    """
    if distance_km <= 8:
        return 0
    elif distance_km <= 20:
        return 1
    else:
        return 2


def get_route_info(
    origin_station: str,
    destination_station: str,
    dt: Optional[datetime] = None,
) -> Optional[dict]:
    """
    2駅間の経路情報を返す。

    ★★★ API連携ポイント ★★★
    この関数の中身を外部APIへのリクエストに置き換えてください。
    戻り値の dict 構造はそのまま維持することで、
    呼び出し元のコードを変更せずに済みます。

    対応可能なAPI例：
      - 駅すぱあと WebService (val.ekispert.com)
      - Yahoo!乗換案内 API
      - ジョルダン 乗換案内 API

    API連携後の実装イメージ:
        resp = requests.get(
            "https://api.ekispert.jp/v1/json/search/plain",
            params={"key": API_KEY, "from": origin_station, "to": destination_station},
        )
        data = resp.json()
        return {
            "time_minutes": data["..."],
            "fare_yen": data["..."],
            "transfers": data["..."],
            "origin": origin_station,
            "destination": destination_station,
        }

    Returns:
        dict with keys: time_minutes, fare_yen, transfers, origin, destination
        None if the route cannot be calculated
    """
    if origin_station == destination_station:
        return {
            "time_minutes": 0,
            "fare_yen": 0,
            "transfers": 0,
            "origin": origin_station,
            "destination": destination_station,
        }

    if origin_station not in STATION_COORDS or destination_station not in STATION_COORDS:
        return None

    x1, y1 = STATION_COORDS[origin_station]
    x2, y2 = STATION_COORDS[destination_station]
    distance_km = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)

    # 所要時間の計算: 乗車時間 + 乗換ロス（1回5分）+ 最低5分
    transfers = _estimate_transfers(distance_km)
    travel_time = max(5, int(5 + distance_km * 2.2 + transfers * 5))

    return {
        "time_minutes": travel_time,
        "fare_yen": _estimate_fare(distance_km),
        "transfers": transfers,
        "origin": origin_station,
        "destination": destination_station,
    }


# ============================================================
# スコア計算・ランキングロジック
# ============================================================

def calculate_score(routes: list[dict], priority: str) -> float:
    """
    候補駅のスコアを計算する（値が低いほど良い候補）

    priority:
      "time"      - 時間重視: 平均所要時間を最小化
      "fare"      - 運賃重視: 平均運賃を最小化
      "fairness"  - 公平性重視: 最大時間差を最小化
      "transfers" - 乗換回数少なめ
      "balanced"  - バランス重視（デフォルト）
    """
    n = len(routes)
    times = [r["time_minutes"] for r in routes]
    fares = [r["fare_yen"] for r in routes]
    transfers_list = [r["transfers"] for r in routes]

    avg_time = sum(times) / n
    time_diff = max(times) - min(times)
    avg_fare = sum(fares) / n
    avg_transfers = sum(transfers_list) / n

    # 優先条件ごとの重み設定
    weight_map = {
        #                    time   fairness  fare   transfers
        "time":      dict(t=2.0,  f=0.3,    c=0.3, x=3),
        "fare":      dict(t=0.5,  f=0.3,    c=1.5, x=3),
        "fairness":  dict(t=0.5,  f=2.0,    c=0.3, x=3),
        "transfers": dict(t=0.8,  f=0.5,    c=0.3, x=8),
        "balanced":  dict(t=1.0,  f=0.5,    c=0.5, x=5),
    }
    w = weight_map.get(priority, weight_map["balanced"])

    score = (
        avg_time * w["t"]
        + time_diff * w["f"]
        + avg_fare / 50 * w["c"]
        + avg_transfers * w["x"]
    )
    return round(score, 2)


def generate_reason(routes: list[dict], priority: str) -> str:
    """おすすめ理由の文章を生成する"""
    n = len(routes)
    times = [r["time_minutes"] for r in routes]
    fares = [r["fare_yen"] for r in routes]
    transfers_list = [r["transfers"] for r in routes]

    avg_time = round(sum(times) / n)
    time_diff = max(times) - min(times)
    avg_fare = round(sum(fares) / n)
    avg_transfers = sum(transfers_list) / n

    reasons = []

    if time_diff <= 8:
        reasons.append(f"全員の移動時間差が{time_diff}分と均等")
    elif time_diff <= 15:
        reasons.append(f"移動時間のばらつきが小さい（差{time_diff}分）")

    if avg_time <= 20:
        reasons.append(f"平均移動時間が{avg_time}分と短め")
    elif avg_time <= 35:
        reasons.append(f"平均移動時間は{avg_time}分")

    if avg_fare <= 200:
        reasons.append("全員の運賃が安め")
    elif avg_fare <= 300:
        reasons.append(f"運賃バランスが良い（平均{avg_fare}円）")

    if avg_transfers < 0.5:
        reasons.append("ほぼ乗換なしで行ける")
    elif avg_transfers < 1.2:
        reasons.append("乗換が少なめ")

    if not reasons:
        reasons.append("総合的なバランスが良い")

    return "、".join(reasons) + "ため"


# ============================================================
# Pydantic スキーマ
# ============================================================

class Participant(BaseModel):
    name: str
    station: str


class SearchRequest(BaseModel):
    participants: list[Participant]
    datetime_str: Optional[str] = None
    priority: str = "balanced"


# ============================================================
# エンドポイント
# ============================================================

@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(_INDEX_HTML.read_text(encoding="utf-8"))


@app.get("/api/stations")
async def get_stations():
    """フロントエンドの入力補完用に全駅リストを返す"""
    return {"stations": ALL_STATIONS}


@app.post("/api/search")
async def search(req: SearchRequest):
    """
    参加者の最寄駅リストから最適な集合駅をランキングして返す

    Returns:
        results: 上位10駅のランキング結果
        unknown_stations: データにない未知の駅名
    """
    dt = None
    if req.datetime_str:
        try:
            dt = datetime.fromisoformat(req.datetime_str)
        except ValueError:
            pass

    unknown_stations = [
        p.station for p in req.participants if p.station not in STATION_COORDS
    ]
    valid_participants = [
        p for p in req.participants if p.station in STATION_COORDS
    ]

    if not valid_participants:
        return {"results": [], "unknown_stations": unknown_stations}

    results = []

    for candidate in CANDIDATE_STATIONS:
        routes = []
        for participant in valid_participants:
            route = get_route_info(participant.station, candidate, dt)
            if route is None:
                break
            route["participant_name"] = participant.name
            routes.append(route)

        if len(routes) != len(valid_participants):
            continue

        times = [r["time_minutes"] for r in routes]
        fares = [r["fare_yen"] for r in routes]
        transfers_list = [r["transfers"] for r in routes]

        results.append({
            "station": candidate,
            "score": calculate_score(routes, req.priority),
            "avg_time": round(sum(times) / len(times), 1),
            "max_time": max(times),
            "min_time": min(times),
            "time_diff": max(times) - min(times),
            "avg_fare": round(sum(fares) / len(fares)),
            "total_fare": sum(fares),
            "avg_transfers": round(sum(transfers_list) / len(transfers_list), 1),
            "max_transfers": max(transfers_list),
            "participants": routes,
        })

    results.sort(key=lambda x: x["score"])

    for i, result in enumerate(results[:10]):
        result["rank"] = i + 1
        result["reason"] = generate_reason(result["participants"], req.priority)

    return {
        "results": results[:10],
        "unknown_stations": unknown_stations,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
