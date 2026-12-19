import io
import math
from datetime import datetime, timedelta
from urllib.parse import unquote

import folium
import geopandas as gpd
import pandas as pd
import requests
import streamlit as st
from gtts import gTTS
from shapely.geometry import LineString
from streamlit_folium import st_folium

# ==============================================================================
# [SECTION 1] 페이지 설정 및 모바일 PWA 메타태그
# ==============================================================================
st.set_page_config(
    page_title="안전경로 내비 브리핑",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <meta name="theme-color" content="#1f77b4">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-status-bar-style" content="default">
    <meta name="apple-mobile-web-app-title" content="안전경로">
    <link rel="manifest" href="./static/manifest.json">
    <style>
        .block-container { padding-top: 1.1rem; padding-bottom: 2rem; max-width: 1200px; }
        div[data-testid="stMetricValue"] { font-size: 1.3rem; }
        .stButton>button { width: 100%; border-radius: 8px; font-weight: 600; }
        div[data-testid="stPopover"] > button {
            padding: 0.2rem 0.55rem;
            min-height: 2rem;
            font-size: 0.82rem;
            border-radius: 999px;
            white-space: nowrap;
        }
    </style>
    <script>
        if ("serviceWorker" in navigator) {
            window.addEventListener("load", () => {
                navigator.serviceWorker.register("./static/sw.js").catch(() => {});
            });
        }
    </script>
    """,
    unsafe_allow_html=True,
)

st.title("🛡️ 티맵·기상·TAAS 실시간 안전경로")


def get_api_key(secret_name: str, user_input: str) -> str:
    """사용자가 직접 입력한 키를 우선 사용하고, 없으면 배포자 Secrets를 보조로 사용"""
    typed = (user_input or "").strip()
    if typed:
        return typed
    try:
        if secret_name in st.secrets and st.secrets[secret_name]:
            return str(st.secrets[secret_name]).strip()
    except Exception:
        pass
    return ""


# ==============================================================================
# [SECTION 2] 티맵(TMAP) 장소 검색(전국 POI) 및 자동차 길찾기
# ==============================================================================
def tmap_search_poi(keyword: str, app_key: str):
    if not app_key:
        if "시청" in keyword or "도착" in keyword:
            return 37.3422, 127.9202, "원주시청 (샘플 좌표)"
        return 37.3755, 127.8788, "만종역 (샘플 좌표)"

    url = "https://apis.openapi.sk.com/tmap/pois"
    headers = {"appKey": app_key}
    params = {
        "version": 1,
        "searchKeyword": keyword,
        "count": 1,
        "reqCoordType": "WGS84GEO",
        "resCoordType": "WGS84GEO",
    }
    try:
        res = requests.get(url, headers=headers, params=params, timeout=6).json()
        pois = res.get("searchPoiInfo", {}).get("pois", {}).get("poi", [])
        if not pois:
            return None, None, None
        poi = pois[0]
        lat = float(poi.get("frontLat") or poi.get("noorLat"))
        lon = float(poi.get("frontLon") or poi.get("noorLon"))
        return lat, lon, poi.get("name", keyword)
    except Exception:
        return None, None, None


def tmap_get_route(start_lat, start_lon, end_lat, end_lon, app_key: str):
    if not app_key:
        coords = [
            (127.8788, 37.3755),
            (127.8850, 37.3680),
            (127.8950, 37.3600),
            (127.9080, 37.3510),
            (127.9202, 37.3422),
        ]
        return coords, 6400, 780

    url = "https://apis.openapi.sk.com/tmap/routes?version=1"
    headers = {"appKey": app_key, "Content-Type": "application/json"}
    payload = {
        "startX": str(start_lon),
        "startY": str(start_lat),
        "endX": str(end_lon),
        "endY": str(end_lat),
        "reqCoordType": "WGS84GEO",
        "resCoordType": "WGS84GEO",
        "searchOption": "0",
    }
    try:
        res = requests.post(url, headers=headers, json=payload, timeout=8).json()
        route_coords, total_dist, total_time = [], 0, 0
        for feat in res.get("features", []):
            props = feat.get("properties", {})
            if "totalDistance" in props:
                total_dist = props["totalDistance"]
            if "totalTime" in props:
                total_time = props["totalTime"]
            geom = feat.get("geometry", {})
            if geom.get("type") == "LineString":
                for pt in geom.get("coordinates", []):
                    route_coords.append((pt[0], pt[1]))
        return route_coords, total_dist, total_time
    except Exception:
        return [], 0, 0


# ==============================================================================
# [SECTION 3] 기상청 초단기실황 & 최근 3개년 사고 데이터(세부내용 + 수준별 색상)
# ==============================================================================
def latlon_to_grid(lat, lon):
    re, grid = 6371.00877, 5.0
    slat1, slat2 = math.radians(30.0), math.radians(60.0)
    olon, olat = math.radians(126.0), math.radians(38.0)
    xo, yo = 43.0, 136.0
    re_g = re / grid
    sn = math.log(math.cos(slat1) / math.cos(slat2)) / math.log(
        math.tan(math.pi * 0.25 + slat2 * 0.5) / math.tan(math.pi * 0.25 + slat1 * 0.5)
    )
    sf = (math.pow(math.tan(math.pi * 0.25 + slat1 * 0.5), sn) * math.cos(slat1)) / sn
    ro = re_g * sf / math.pow(math.tan(math.pi * 0.25 + olat * 0.5), sn)
    ra = re_g * sf / math.pow(math.tan(math.pi * 0.25 + math.radians(lat) * 0.5), sn)
    theta = math.radians(lon) - olon
    if theta > math.pi:
        theta -= 2.0 * math.pi
    if theta < -math.pi:
        theta += 2.0 * math.pi
    theta *= sn
    return (
        int(math.floor(ra * math.sin(theta) + xo + 0.5)),
        int(math.floor(ro - ra * math.cos(theta) + yo + 0.5)),
    )


@st.cache_data(ttl=600)
def fetch_kma_weather(lat, lon, service_key: str):
    if not service_key:
        return {"status": "눈날림(시뮬레이션)", "temp": -1.5, "rain": 1.2, "is_icy": True, "is_wet": True}

    nx, ny = latlon_to_grid(lat, lon)
    now = datetime.now() - timedelta(hours=1 if datetime.now().minute < 40 else 0)
    params = {
        "serviceKey": unquote(service_key),
        "pageNo": 1,
        "numOfRows": 20,
        "dataType": "JSON",
        "base_date": now.strftime("%Y%m%d"),
        "base_time": now.strftime("%H00"),
        "nx": nx,
        "ny": ny,
    }
    try:
        url = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst"
        items = requests.get(url, params=params, timeout=6).json()["response"]["body"]["items"]["item"]
        obs = {r["category"]: float(r["obsrValue"]) for r in items}
        temp = obs.get("T1H", 0.0)
        rain = obs.get("RN1", 0.0)
        pty = int(obs.get("PTY", 0))
        is_wet = pty in (1, 2, 4, 5, 6) or rain > 0
        is_icy = (pty in (2, 3, 6, 7) and temp <= 2.0) or (is_wet and temp <= 0.5)
        status_map = {0: "맑음/흐림", 1: "비", 2: "비/눈", 3: "눈", 5: "빗방울", 6: "빗방울눈날림", 7: "눈날림"}
        return {"status": status_map.get(pty, "기타"), "temp": temp, "rain": rain, "is_icy": is_icy, "is_wet": is_wet}
    except Exception:
        return {"status": "조회실패(기본값)", "temp": 5.0, "rain": 0.0, "is_icy": False, "is_wet": False}


def pick_col(row, candidates, default="-"):
    for c in candidates:
        if c in row and pd.notna(row[c]) and str(row[c]).strip() != "":
            return str(row[c]).strip()
    return default


def classify_accident_level(row):
    sev = str(row.get("severity", row.get("사고수준", "")))
    acc_type = str(row.get("type", row.get("사고유형", "")))
    if any(k in sev for k in ("사망", "상", "높음")):
        return "상", "#d62728"
    if any(k in sev for k in ("중상", "중", "보통")):
        return "중", "#ff7f0e"
    if any(k in sev for k in ("경상", "하", "낮음")):
        return "하", "#f1c40f"

    dth = float(row.get("dth_dnv_cnt", row.get("사망자수", 0)) or 0)
    se = float(row.get("se_dnv_cnt", row.get("중상자수", 0)) or 0)
    sl = float(row.get("sl_dnv_cnt", row.get("경상자수", 0)) or 0)
    score = dth * 5 + se * 2 + sl
    if dth >= 1 or score >= 5:
        return "상", "#d62728"
    if se >= 1 or "결빙" in acc_type or score >= 2:
        return "중", "#ff7f0e"
    return "하", "#f1c40f"


def make_accident_detail_text(row) -> str:
    name = pick_col(row, ["name", "지점명", "spot_nm", "발생지점"], "사고지점")
    year = pick_col(row, ["year", "연도", "발생연도", "occrrnc_yr"], "")
    acc_type = pick_col(row, ["type", "사고유형", "acc_ty_lclas_nm"], "유형 미상")
    severity = pick_col(row, ["severity", "사고수준", "사고내용"], "")
    violation = pick_col(row, ["violation", "법규위반", "violtn_cn"], "")
    desc = pick_col(row, ["detail", "사고세부내용", "세부내용", "description"], "")

    parts = [f"{name}({year})" if year else name, acc_type]
    if severity:
        parts.append(severity)
    if violation:
        parts.append(f"원인:{violation}")
    if desc and desc != "-":
        parts.append(desc)
    return " · ".join(parts)


def filter_recent_3_years(gdf, base_year: int):
    if gdf.empty:
        return gdf
    year_col = next((c for c in ["year", "연도", "발생연도", "occrrnc_yr"] if c in gdf.columns), None)
    if not year_col:
        return gdf
    df = gdf.copy()
    df["_yr"] = pd.to_numeric(df[year_col], errors="coerce")
    return df[df["_yr"].between(base_year - 2, base_year)].drop(columns=["_yr"])


@st.cache_data(ttl=3600)
def load_accident_gdf(file_name: str | None = None, file_bytes: bytes | None = None):
    current_year = datetime.now().year
    if file_bytes is not None and file_name:
        lower = file_name.lower()
        bio = io.BytesIO(file_bytes)
        if lower.endswith((".geojson", ".json")):
            gdf = gpd.read_file(bio)
        else:
            df = pd.read_csv(bio)
            lat_col = next((c for c in ["lat", "위도", "y", "la_crd"] if c in df.columns), None)
            lon_col = next((c for c in ["lon", "경도", "x", "lo_crd"] if c in df.columns), None)
            if not lat_col or not lon_col:
                return gpd.GeoDataFrame(columns=["name", "year", "type", "level", "color", "detail_text", "geometry"], crs="EPSG:4326")
            gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[lon_col], df[lat_col]), crs="EPSG:4326")
        if gdf.crs and gdf.crs.to_string() != "EPSG:4326":
            gdf = gdf.to_crs("EPSG:4326")
        elif not gdf.crs:
            gdf = gdf.set_crs("EPSG:4326")
    else:
        sample = pd.DataFrame([
            {
                "name": "만종교차로",
                "year": current_year,
                "type": "결빙",
                "severity": "사망",
                "violation": "안전운전불이행",
                "detail": "야간 노면 결빙 구간에서 차로 이탈 후 추돌",
                "lat": 37.3710,
                "lon": 127.8840,
            },
            {
                "name": "무실삼거리",
                "year": current_year - 1,
                "type": "일반",
                "severity": "중상",
                "violation": "신호위반",
                "detail": "황색신호 무리한 진입으로 좌회전 차량과 측면 충돌",
                "lat": 37.3560,
                "lon": 127.8990,
            },
            {
                "name": "원주시청앞",
                "year": current_year - 2,
                "type": "일반",
                "severity": "경상",
                "violation": "안전거리미확보",
                "detail": "출퇴근 정체 구간 급정거로 후미 추돌",
                "lat": 37.3455,
                "lon": 127.9160,
            },
            {
                "name": "4년전제외지점",
                "year": current_year - 4,
                "type": "결빙",
                "severity": "사망",
                "violation": "과속",
                "detail": "최근 3개년 제외 대상 샘플",
                "lat": 37.3620,
                "lon": 127.8920,
            },
        ])
        gdf = gpd.GeoDataFrame(sample, geometry=gpd.points_from_xy(sample["lon"], sample["lat"]), crs="EPSG:4326")

    gdf = filter_recent_3_years(gdf, current_year)
    if not gdf.empty:
        levels = gdf.apply(classify_accident_level, axis=1)
        gdf["level"] = [lv[0] for lv in levels]
        gdf["color"] = [lv[1] for lv in levels]
        gdf["detail_text"] = gdf.apply(make_accident_detail_text, axis=1)
    return gdf


# ==============================================================================
# [SECTION 4] 공간 연산 (경로 버퍼 + 사고 공간 조인)
# ==============================================================================
def match_accidents_along_route(route_coords, accident_gdf, buffer_meters=150):
    if len(route_coords) < 2 or accident_gdf.empty:
        return gpd.GeoDataFrame(columns=accident_gdf.columns, crs="EPSG:4326")
    route_proj = gpd.GeoSeries([LineString(route_coords)], crs="EPSG:4326").to_crs("EPSG:5179")
    buffer_gdf = gpd.GeoDataFrame(geometry=route_proj.buffer(buffer_meters), crs="EPSG:5179")
    matched = gpd.sjoin(accident_gdf.to_crs("EPSG:5179"), buffer_gdf, how="inner", predicate="intersects")
    matched = matched.drop(columns=["index_right"], errors="ignore")
    matched = matched[~matched.index.duplicated(keep="first")]
    return matched.to_crs("EPSG:4326")


# ==============================================================================
# [SECTION 5] 주의사항 및 TTS 생성 (사고 세부내용 중심)
# ==============================================================================
def build_safety_briefing(weather, matched_gdf, duration_sec):
    hour = datetime.now().hour
    is_night = hour >= 21 or hour < 6

    warnings = []
    if weather["is_icy"]:
        warnings.append("결빙·블랙아이스 위험이 높습니다. 감속 및 차간거리 2배를 확보하세요.")
    elif weather["is_wet"]:
        warnings.append("노면 젖음 상태입니다. 제동거리 증가에 주의하세요.")
    if is_night:
        warnings.append("야간 시간대입니다. 전조등과 보행자 시야를 확인하세요.")

    if not matched_gdf.empty:
        warnings.append(f"최근 3개년 기준 경로 매칭 사고지점은 총 {len(matched_gdf)}곳입니다.")
        for _, row in matched_gdf.iterrows():
            warnings.append(f"사고 주의 — {row.get('detail_text', make_accident_detail_text(row))}")
    else:
        warnings.append("특이 위험 구간이 적습니다. 제한속도를 준수하며 운행하세요.")

    eta_min = max(1, round(duration_sec / 60))
    script = (
        f"안전경로 브리핑입니다. 예상 소요시간은 약 {eta_min}분, "
        f"기온은 {weather['temp']}도, 날씨는 {weather['status']}입니다. " + " ".join(warnings)
    )
    return warnings, script


def text_to_mp3_bytes(text: str) -> bytes | None:
    try:
        buf = io.BytesIO()
        gTTS(text=text, lang="ko").write_to_fp(buf)
        buf.seek(0)
        return buf.read()
    except Exception:
        return None


# ==============================================================================
# [SECTION 6] UI (초보자 안내 + API 키 직접 입력 + 작은 설명 버튼 + 세부 사고 표)
# ==============================================================================
st.info(
    "처음 오셨나요? 키 없이도 바로 체험 가능해요. "
    "출발지·목적지를 두고 **경로 안전 브리핑 생성**을 누르면 샘플 경로·사고 세부내용·지도·음성을 확인합니다."
)

title_col, help_col = st.columns([0.84, 0.16], vertical_alignment="center")
with title_col:
    st.markdown("#### 🔑 API 키 직접 입력")
with help_col:
    with st.popover("ℹ️ 설명"):
        st.markdown(
            """
            **API 키란?**  
            내 앱이 티맵·기상청 서버에 *"등록된 사용자예요"*라고 증명하는 출입증입니다. 입력값은 **현재 세션 조회에만 쓰이며 저장되지 않습니다.**

            **1. 티맵(TMAP) AppKey 확인 위치**
            - `openapi.sk.com` 로그인 → 우측 상단 **대시보드**
            - 좌측 **앱** → 해당 앱 클릭(없으면 **앱 만들기** 후 POI/길찾기 상품 추가)
            - 앱 상세의 **앱키(appKey)** 탭에서 복사
            - 비워두면 **샘플 경로 체험 모드**

            **2. 기상청 ServiceKey 확인 위치**
            - `data.go.kr` 로그인 → **기상청_단기예보 조회서비스** 활용신청
            - **마이페이지** → 신청 서비스 선택 → 인증키 확인
            - 호출 오류가 나면 인코딩/디코딩 키를 바꿔서 시도
            - 비워두면 **날씨 시뮬레이션 모드**

            **주의:** 공용 PC나 타인 기기에서는 사용 후 새로고침하거나 탭을 닫아 주세요.
            """
        )

c1, c2 = st.columns(2)
tmap_in = c1.text_input("티맵(TMAP) AppKey", type="password", placeholder="비워두면 샘플 경로 모드")
kma_in = c2.text_input("기상청 ServiceKey", type="password", placeholder="비워두면 날씨 시뮬레이션 모드")

tmap_key = get_api_key("TMAP_APP_KEY", tmap_in)
kma_key = get_api_key("KMA_SERVICE_KEY", kma_in)

s1, s2 = st.columns(2)
s1.caption("🟢 티맵: 실시간 전국 검색" if tmap_key else "🟡 티맵: 샘플 경로 체험")
s2.caption("🟢 기상청: 실시간 날씨" if kma_key else "🟡 기상청: 날씨 시뮬레이션")

buffer_m = st.slider("경로 매칭 버퍼 반경 (m)", 50, 500, 150, step=25)
acc_file = st.file_uploader("사고 데이터 파일 (선택: CSV, GeoJSON)", type=["csv", "geojson", "json"])

col_s, col_e = st.columns(2)
start_kw = col_s.text_input("출발지", value="만종역")
end_kw = col_e.text_input("목적지", value="원주시청")

if st.button("경로 안전 브리핑 생성", type="primary"):
    s_lat, s_lon, s_name = tmap_search_poi(start_kw, tmap_key)
    e_lat, e_lon, e_name = tmap_search_poi(end_kw, tmap_key)
    if s_lat is None or e_lat is None:
        st.error("장소 검색에 실패했습니다. TMAP AppKey 또는 검색어를 확인해 주세요.")
        st.stop()

    route_coords, dist_m, dur_sec = tmap_get_route(s_lat, s_lon, e_lat, e_lon, tmap_key)
    if not route_coords:
        st.error("경로 조회에 실패했습니다.")
        st.stop()

    mid_lon, mid_lat = route_coords[len(route_coords) // 2]
    weather = fetch_kma_weather(mid_lat, mid_lon, kma_key)
    file_name = acc_file.name if acc_file is not None else None
    file_bytes = acc_file.getvalue() if acc_file is not None else None
    acc_gdf = load_accident_gdf(file_name, file_bytes)
    matched = match_accidents_along_route(route_coords, acc_gdf, buffer_meters=buffer_m)
    warnings, tts_script = build_safety_briefing(weather, matched, dur_sec)

    st.session_state["result"] = {
        "s_name": s_name,
        "e_name": e_name,
        "route_coords": route_coords,
        "mid_lat": mid_lat,
        "mid_lon": mid_lon,
        "dist_m": dist_m,
        "dur_sec": dur_sec,
        "weather": weather,
        "matched": matched,
        "warnings": warnings,
        "mp3": text_to_mp3_bytes(tts_script),
    }

res = st.session_state.get("result")
if res:
    matched = res["matched"]
    weather = res["weather"]
    cy = datetime.now().year

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("거리", f"{res['dist_m'] / 1000:.1f} km")
    m2.metric("예상시간", f"{max(1, round(res['dur_sec'] / 60))} 분")
    m3.metric("기온 / 날씨", f"{weather['temp']}°C · {weather['status']}")
    m4.metric("매칭 사고지점", f"{len(matched)} 곳")

    st.subheader("⚠️ 안전 브리핑")
    for w in res["warnings"]:
        st.warning(w)
    if res["mp3"]:
        st.audio(res["mp3"], format="audio/mp3")
    else:
        st.caption("음성 브리핑 생성에 실패했습니다. (네트워크 상태 확인 필요)")

    if not matched.empty:
        st.caption(f"반영 기간: 최근 3개년 ({cy-2}~{cy}) | 경로 주변 사고 세부내용")
        detail_rows = []
        for _, row in matched.iterrows():
            detail_rows.append({
                "지점": pick_col(row, ["name", "지점명", "spot_nm", "발생지점"], "사고지점"),
                "연도": pick_col(row, ["year", "연도", "발생연도", "occrrnc_yr"], "-"),
                "유형": pick_col(row, ["type", "사고유형", "acc_ty_lclas_nm"], "-"),
                "심각도": pick_col(row, ["severity", "사고수준", "사고내용"], row.get("level", "-")),
                "위반법규": pick_col(row, ["violation", "법규위반", "violtn_cn"], "-"),
                "세부내용": pick_col(row, ["detail", "사고세부내용", "세부내용", "description"], "-"),
            })
        st.dataframe(pd.DataFrame(detail_rows), use_container_width=True, hide_index=True)

    latlon_route = [(lat, lon) for lon, lat in res["route_coords"]]
    fmap = folium.Map(location=[res["mid_lat"], res["mid_lon"]], zoom_start=13)
    folium.PolyLine(latlon_route, color="#1f77b4", weight=5, opacity=0.85).add_to(fmap)
    folium.Marker(latlon_route[0], tooltip=f"출발: {res['s_name']}", icon=folium.Icon(color="green")).add_to(fmap)
    folium.Marker(latlon_route[-1], tooltip=f"도착: {res['e_name']}", icon=folium.Icon(color="blue")).add_to(fmap)

    for _, row in matched.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        color = row.get("color", "#ff7f0e")
        level = row.get("level", "중")
        detail_text = row.get("detail_text", make_accident_detail_text(row))
        folium.CircleMarker(
            location=[geom.y, geom.x],
            radius=9 if level == "상" else 7,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.85,
            tooltip=detail_text,
            popup=folium.Popup(detail_text, max_width=280),
        ).add_to(fmap)

    st_folium(fmap, width="100%", height=460)