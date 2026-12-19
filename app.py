import io
import math
import urllib.parse
from datetime import datetime
import requests
import streamlit as st
import folium
from streamlit_folium import st_folium
from gtts import gTTS

# ---------------------------------------------------------
# 0. 기본 페이지 설정 & 다크모드 커스텀 CSS
# ---------------------------------------------------------
st.set_page_config(
    page_title="RouteGuard | 안전경로 내비 브리핑",
    page_icon="🛡️",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
    .stApp { background-color: #0b1120; color: #e2e8f0; }
    .rg-header {
        display: flex; align-items: center; gap: 10px;
        margin-bottom: 12px;
    }
    .rg-badge {
        background: #1e293b; color: #38bdf8; font-size: 12px;
        padding: 2px 8px; border-radius: 6px; border: 1px solid #334155;
    }
    .rg-card {
        background: #131c31; border: 1px solid #23304c;
        border-radius: 14px; padding: 16px; margin-bottom: 14px;
    }
    .rg-step-bar {
        display: flex; justify-content: space-between;
        font-size: 12px; margin-bottom: 16px; color: #64748b;
    }
    .rg-step-active { color: #38bdf8; font-weight: 700; }
    .rg-step-done { color: #22c55e; font-weight: 600; }
    .rg-status-ok {
        background: rgba(34,197,94,0.12); color: #4ade80;
        border: 1px solid rgba(34,197,94,0.4);
        padding: 8px 12px; border-radius: 8px; font-size: 13px; margin: 8px 0;
    }
    .rg-status-warn {
        background: rgba(245,158,11,0.12); color: #fbbf24;
        border: 1px solid rgba(245,158,11,0.4);
        padding: 8px 12px; border-radius: 8px; font-size: 13px; margin: 8px 0;
    }
    .rg-weather-banner {
        background: linear-gradient(90deg, rgba(14,165,233,0.16), rgba(30,41,59,0.9));
        border: 1px solid rgba(56,189,248,0.45);
        border-radius: 12px; padding: 12px 14px; margin-bottom: 12px;
        display: flex; justify-content: space-between; align-items: center;
        flex-wrap: wrap; gap: 8px; font-size: 13px;
    }
    .rg-weather-pill {
        background: rgba(245,158,11,0.18); color: #fbbf24;
        border: 1px solid rgba(245,158,11,0.45);
        padding: 3px 10px; border-radius: 999px; font-size: 11px; font-weight: 700;
    }
    .rg-summary-bar {
        background: rgba(245,158,11,0.12); border: 1px solid rgba(245,158,11,0.4);
        color: #fde68a; border-radius: 10px; padding: 10px 12px;
        font-size: 13px; margin: 12px 0; font-weight: 600;
    }
    .rg-accident-card {
        background: #0f172a; border-left: 4px solid #dc2626;
        padding: 12px; border-radius: 10px; margin-bottom: 10px; font-size: 13px;
    }
    .rg-accident-mid { border-left-color: #f59e0b; }
    .rg-accident-low { border-left-color: #38bdf8; }
    .rg-tag {
        display: inline-block; padding: 2px 8px; border-radius: 999px;
        font-size: 11px; font-weight: 600; margin-right: 6px; margin-top: 4px;
    }
    .rg-tag-high { background: rgba(220,38,38,0.2); color: #fca5a5; border: 1px solid rgba(220,38,38,0.45); }
    .rg-tag-mid { background: rgba(245,158,11,0.2); color: #fcd34d; border: 1px solid rgba(245,158,11,0.45); }
    .rg-tag-w { background: rgba(56,189,248,0.16); color: #7dd3fc; border: 1px solid rgba(56,189,248,0.4); }
    .rg-legend {
        background: rgba(15, 23, 42, 0.9); border: 1px solid #334155;
        padding: 8px 12px; border-radius: 8px; font-size: 12px;
        display: flex; gap: 14px; margin-top: 8px; flex-wrap: wrap;
    }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------
# 1. 세션 상태 초기화 (보안 원칙: 키는 서버/파일에 저장 금지)
# ---------------------------------------------------------
defaults = {
    "step": 1,
    "demo_mode": False,
    "tmap_key": "",
    "tmap_ok": False,
    "kma_key": "",
    "kma_ok": False,
    "taas_key": "",
    "taas_ok": False,
    "origin": {"name": "홍천군청", "lat": 37.6970, "lon": 127.8887},
    "dest": {"name": "춘천시청", "lat": 37.8813, "lon": 127.7298},
    "origin_candidates": [],
    "dest_candidates": [],
    "pin_target": "출발지",
    "route_mode": "안전 우선 경로",
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

# ---------------------------------------------------------
# 2. 샘플 데이터 & 공공데이터(TAAS) 상수
# ---------------------------------------------------------
SAMPLE_ACCIDENTS = [
    {
        "지점": "학곡사거리 교차로",
        "연도": "2025",
        "유형": "차대보행자 (우회전)",
        "심각도": "중상",
        "건수": 3,
        "위반법규": "신호위반 / 보행자 보호 의무 위반",
        "세부내용": "야간 우회전 시 횡단보도 보행자 미발견으로 충돌 위험 높음 (중상 1건, 경상 2건)",
        "lat": 37.8385,
        "lon": 127.7422,
    },
    {
        "지점": "춘천순환로 횡단보도",
        "연도": "2024",
        "유형": "차대보행자 (횡단중)",
        "심각도": "중상",
        "건수": 2,
        "위반법규": "보행자 보호 의무 위반",
        "세부내용": "보행자 무단횡단 및 야간 시야 취약 구간",
        "lat": 37.8570,
        "lon": 127.7340,
    },
    {
        "지점": "중앙로 진입 교차로",
        "연도": "2023",
        "유형": "차대차 (측면충돌)",
        "심각도": "경상",
        "건수": 2,
        "위반법규": "안전운전 불이행",
        "세부내용": "우천 시 노면 미끄럼 및 급정거로 인한 추돌/측면충돌 다발",
        "lat": 37.8732,
        "lon": 127.7285,
    },
]

TAAS_SIDO_GUGUN = {
    "홍천": ("51", "51720"),
    "춘천": ("51", "51110"),
    "원주": ("51", "51130"),
    "강릉": ("51", "51150"),
    "서울": ("11", "11680"),
}

TAAS_ENDPOINTS = {
    "일반다발": "https://apis.data.go.kr/B552061/frequentzoneLg/getRestFrequentzoneLg",
    "결빙다발": "https://apis.data.go.kr/B552061/frequentzoneFreezing/getRestFrequentzoneFreezing",
}

# ---------------------------------------------------------
# 3. API 검증 · 기상 위험 평가 · 검색 · 경로 · TTS 유틸 함수
# ---------------------------------------------------------
def _resolve_region_codes(origin: dict, dest: dict):
    text = f"{origin.get('name', '')} {dest.get('name', '')}"
    for key, codes in TAAS_SIDO_GUGUN.items():
        if key in text:
            return codes
    return ("51", "51720")


def _extract_taas_items(payload: dict):
    items = payload.get("items", {}).get("item", [])
    if isinstance(items, dict):
        return [items]
    if isinstance(items, list):
        return items
    return []


def verify_tmap_key(app_key: str):
    key = app_key.strip()
    if len(key) < 10:
        return False, "키 형식이 너무 짧습니다. TMAP AppKey를 다시 확인해 주세요."
    url = "https://apis.openapi.sk.com/tmap/pois"
    headers = {"appKey": key, "Accept": "application/json"}
    params = {"version": 1, "searchKeyword": "홍천군청", "count": 1}
    try:
        r = requests.get(url, headers=headers, params=params, timeout=7)
        if r.status_code == 200:
            return True, "인증 완료 (TMAP POI/경로 연결 성공)"
        if r.status_code in (401, 403):
            return False, f"인증 실패 (HTTP {r.status_code}): 키가 틀렸거나 API 사용 권한이 없습니다."
        if r.status_code == 429:
            return False, "호출 한도 초과 (HTTP 429): 일일 트래픽을 확인해 주세요."
        return False, f"응답 오류 (HTTP {r.status_code}): 잠시 후 다시 시도해 주세요."
    except requests.exceptions.Timeout:
        return False, "연결 시간 초과(Timeout): 네트워크 상태를 확인해 주세요."
    except Exception as e:
        return False, f"네트워크 오류: {e}"


def verify_kma_key(service_key: str):
    key = service_key.strip()
    if len(key) < 15:
        return False, "키 형식이 너무 짧습니다. 공공데이터포털 ServiceKey를 확인해 주세요."
    decoded_key = urllib.parse.unquote(key)
    url = "http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst"
    now = datetime.now()
    params = {
        "serviceKey": decoded_key,
        "pageNo": 1,
        "numOfRows": 1,
        "dataType": "JSON",
        "base_date": now.strftime("%Y%m%d"),
        "base_time": f"{now.hour:02d}00",
        "nx": 68,
        "ny": 130,
    }
    try:
        r = requests.get(url, params=params, timeout=8)
        if r.status_code == 200:
            if "SERVICE_KEY_IS_NOT_REGISTERED_ERROR" in r.text:
                return False, "등록되지 않은 ServiceKey입니다. (활용신청 상태 확인 필요)"
            return True, "인증 완료 (기상청 초단기실황 연결 성공)"
        if r.status_code in (401, 403):
            return False, f"인증 실패 (HTTP {r.status_code}): 기상청 API 키 또는 활용신청 상태를 확인하세요."
        return False, f"응답 오류 (HTTP {r.status_code})"
    except Exception as e:
        return False, f"연결 오류: {e}"


def verify_taas_key(service_key: str):
    key = service_key.strip()
    if len(key) < 10:
        return False, "TAAS 인증키 형식이 올바르지 않습니다."
    decoded_key = urllib.parse.unquote(key)
    for year in ("2025", "2024", "2023"):
        params = {
            "serviceKey": decoded_key,
            "searchYearCd": year,
            "siDo": "51",
            "guGun": "51720",
            "type": "json",
            "numOfRows": 10,
            "pageNo": 1,
        }
        try:
            r = requests.get(TAAS_ENDPOINTS["일반다발"], params=params, timeout=8)
            if r.status_code != 200:
                continue
            if "SERVICE_KEY_IS_NOT_REGISTERED_ERROR" in r.text:
                return False, "등록되지 않은 ServiceKey입니다. 공공데이터포털 활용신청·승인 상태를 확인하세요."
            data = r.json()
            header = data.get("header", {})
            if str(header.get("resultCode", "")) in ("00", "000", ""):
                return True, f"인증 완료 (TAAS {year}년 기준 연결 성공)"
        except Exception:
            continue
    return False, "TAAS 응답을 확인하지 못했습니다. 키·트래픽·시도/시군구 코드를 확인해 주세요."


def fetch_kma_weather_summary(service_key: str, demo_mode: bool = False):
    """KMA 초단기실황 조회 (미인증/데모/오류 시 폴백 반환)"""
    if demo_mode or not st.session_state.kma_ok or not service_key.strip():
        return {
            "source": "샘플 기상",
            "pty": 1,
            "temp": 3.5,
            "wind": 4.2,
            "label": "강수(가랑비) · 3.5℃ · 노면 젖음 및 미끄럼 위험",
            "weight": 1.35,
        }

    decoded_key = urllib.parse.unquote(service_key.strip())
    now = datetime.now()
    url = "http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst"
    params = {
        "serviceKey": decoded_key,
        "pageNo": 1,
        "numOfRows": 20,
        "dataType": "JSON",
        "base_date": now.strftime("%Y%m%d"),
        "base_time": f"{now.hour:02d}00",
        "nx": 68,
        "ny": 130,
    }
    try:
        r = requests.get(url, params=params, timeout=8)
        items = r.json().get("response", {}).get("body", {}).get("items", {}).get("item", [])
        obs = {it.get("category"): it.get("obsrValue") for it in items}
        pty = int(float(obs.get("PTY", 0) or 0))
        temp = float(obs.get("T1H", 0) or 0)
        wind = float(obs.get("WSD", 0) or 0)

        weight = 1.0
        cond = "맑음/정상"
        if pty in (2, 3, 6, 7) or temp <= 0:
            weight = 1.6
            cond = "적설·결빙 위험"
        elif pty in (1, 5):
            weight = 1.35
            cond = "강수·노면 젖음"
        elif wind >= 9.0:
            weight = 1.25
            cond = "강풍 주의"

        return {
            "source": "기상청 실황",
            "pty": pty,
            "temp": temp,
            "wind": wind,
            "label": f"{cond} · {temp:.1f}℃ · 풍속 {wind:.1f}m/s",
            "weight": weight,
        }
    except Exception:
        return {
            "source": "기상 폴백",
            "pty": 0,
            "temp": 5.0,
            "wind": 2.0,
            "label": "기상 조회 실패 (기본 가중치 x1.00 적용)",
            "weight": 1.0,
        }


def apply_weather_risk(accidents: list, weather: dict):
    """사고 심각도에 기상 가중치를 결합해 등급·버퍼 반경·색상을 산출"""
    w = weather["weight"]
    evaluated = []
    for acc in accidents:
        item = dict(acc)
        base_score = 2.0 if acc["심각도"] == "중상" else 1.0
        risk_score = round(base_score * w, 2)
        item["기상가중점수"] = risk_score
        item["버퍼반경_m"] = int(650 * min(max(w, 1.0), 1.7))
        if risk_score >= 2.4:
            item["평가등급"] = "최고위험"
            item["색상"] = "#dc2626"
            item["카드클래스"] = ""
            item["태그클래스"] = "rg-tag-high"
        elif risk_score >= 1.5:
            item["평가등급"] = "주의상향"
            item["색상"] = "#f59e0b"
            item["카드클래스"] = " rg-accident-mid"
            item["태그클래스"] = "rg-tag-mid"
        else:
            item["평가등급"] = "보통"
            item["색상"] = "#38bdf8"
            item["카드클래스"] = " rg-accident-low"
            item["태그클래스"] = "rg-tag-w"
        item["기상코멘트"] = f"{weather['label']} 반영 (가중치 x{w:.2f})"
        evaluated.append(item)
    return evaluated


def fetch_taas_accidents(service_key: str, origin: dict, dest: dict, include_freezing: bool = True):
    decoded_key = urllib.parse.unquote(service_key.strip())
    sido, gugun = _resolve_region_codes(origin, dest)
    converted = []

    sources = [("일반다발", TAAS_ENDPOINTS["일반다발"], "다발지역")]
    if include_freezing:
        sources.append(("결빙다발", TAAS_ENDPOINTS["결빙다발"], "결빙/노면위험"))

    for label, url, accident_type in sources:
        for year in ("2025", "2024", "2023"):
            params = {
                "serviceKey": decoded_key,
                "searchYearCd": year,
                "siDo": sido,
                "guGun": gugun,
                "type": "json",
                "numOfRows": 20,
                "pageNo": 1,
            }
            try:
                r = requests.get(url, params=params, timeout=8)
                if r.status_code != 200:
                    continue
                items = _extract_taas_items(r.json())
                if not items:
                    continue
                for row in items:
                    lat = row.get("lat")
                    lon = row.get("lot") or row.get("lon")
                    if lat is None or lon is None:
                        continue
                    deaths = int(row.get("dth_dnv_cnt") or 0)
                    serious = int(row.get("se_dnv_cnt") or 0)
                    minor = int(row.get("sl_dnv_cnt") or 0)
                    total = int(row.get("occrrnc_cnt") or (deaths + serious + minor) or 1)
                    severity = "중상" if (deaths > 0 or serious > 0) else "경상"
                    spot_name = row.get("spot_nm") or f"{label} 지점"
                    converted.append({
                        "지점": spot_name,
                        "연도": str(row.get("search_yr") or year),
                        "유형": f"{accident_type} ({row.get('sido_sgg_nm', '')})".strip(),
                        "심각도": severity,
                        "건수": total,
                        "위반법규": "TAAS 다발지역 집계 (법규 상세 미제공)",
                        "세부내용": f"발생 {total}건 · 사망 {deaths} · 중상 {serious} · 경상 {minor}",
                        "lat": float(lat),
                        "lon": float(lon),
                    })
                break
            except Exception:
                continue

    return converted


def get_active_accidents():
    if not st.session_state.demo_mode and st.session_state.taas_ok and st.session_state.taas_key:
        live = fetch_taas_accidents(
            st.session_state.taas_key,
            st.session_state.origin,
            st.session_state.dest,
            include_freezing=True,
        )
        if live:
            return live, "TAAS 실데이터"
    return SAMPLE_ACCIDENTS, "샘플 데이터(폴백)"


def search_poi(keyword: str, app_key: str):
    kw = keyword.strip()
    if not kw:
        return []
    if st.session_state.tmap_ok and app_key:
        url = "https://apis.openapi.sk.com/tmap/pois"
        headers = {"appKey": app_key, "Accept": "application/json"}
        params = {"version": 1, "searchKeyword": kw, "count": 5}
        try:
            r = requests.get(url, headers=headers, params=params, timeout=7)
            if r.status_code == 200:
                pois = r.json().get("searchPoiInfo", {}).get("pois", {}).get("poi", [])
                results = []
                for p in pois:
                    addr = f"{p.get('upperAddrName','')} {p.get('middleAddrName','')} {p.get('lowerAddrName','')}".strip()
                    results.append({
                        "name": p.get("name", kw),
                        "addr": addr,
                        "lat": float(p.get("noorLat")),
                        "lon": float(p.get("noorLon")),
                    })
                if results:
                    return results
        except Exception:
            pass

    fallback = [
        {"name": "홍천군청", "addr": "강원 홍천군 홍천읍 석화로 93", "lat": 37.6970, "lon": 127.8887},
        {"name": "춘천시청", "addr": "강원 춘천시 시청길 11", "lat": 37.8813, "lon": 127.7298},
        {"name": "춘천역 경춘선", "addr": "강원 춘천시 근화동", "lat": 37.8851, "lon": 127.7172},
        {"name": "원주시청", "addr": "강원 원주시 시청로 1", "lat": 37.3422, "lon": 127.9202},
        {"name": "홍천터미널", "addr": "강원 홍천군 홍천읍 홍천로 307", "lat": 37.6914, "lon": 127.8832},
    ]
    matched = [f for f in fallback if kw in f["name"] or kw in f["addr"]]
    return matched if matched else fallback[:3]


def fetch_route_coords(origin, dest, app_key: str):
    if st.session_state.tmap_ok and app_key:
        url = "https://apis.openapi.sk.com/tmap/routes?version=1"
        headers = {"appKey": app_key, "Content-Type": "application/json"}
        payload = {
            "startX": origin["lon"],
            "startY": origin["lat"],
            "endX": dest["lon"],
            "endY": dest["lat"],
            "reqCoordType": "WGS84GEO",
            "resCoordType": "WGS84GEO",
            "searchOption": "0" if st.session_state.route_mode == "최단 시간 경로" else "2",
        }
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=8)
            if r.status_code == 200:
                coords = []
                for feat in r.json().get("features", []):
                    geom = feat.get("geometry", {})
                    if geom.get("type") == "LineString":
                        for lon, lat in geom.get("coordinates", []):
                            coords.append([lat, lon])
                if coords:
                    return coords
        except Exception:
            pass

    steps = 20
    pts = []
    for i in range(steps + 1):
        t = i / steps
        lat = origin["lat"] + (dest["lat"] - origin["lat"]) * t + 0.008 * math.sin(math.pi * t)
        lon = origin["lon"] + (dest["lon"] - origin["lon"]) * t
        pts.append([lat, lon])
    return pts


def make_tts_bytes(text: str):
    fp = io.BytesIO()
    tts = gTTS(text=text, lang="ko")
    tts.write_to_fp(fp)
    fp.seek(0)
    return fp.read()


# ---------------------------------------------------------
# 4. 공통 헤더 & 단계 진행 바
# ---------------------------------------------------------
st.markdown("""
<div class="rg-header">
    <h2 style="margin:0;">🛡️ RouteGuard</h2>
    <span class="rg-badge">PWA</span>
</div>
""", unsafe_allow_html=True)

steps_labels = ["1. TMAP Key", "2. KMA·TAAS", "3. Route Setup", "4. Briefing"]
bar_html = '<div class="rg-step-bar">'
for idx, label in enumerate(steps_labels, start=1):
    if idx < st.session_state.step:
        cls = "rg-step-done"
        label = f"✓ {label}"
    elif idx == st.session_state.step:
        cls = "rg-step-active"
    else:
        cls = ""
    bar_html += f'<span class="{cls}">{label}</span>'
bar_html += "</div>"
st.markdown(bar_html, unsafe_allow_html=True)


# ---------------------------------------------------------
# STEP 1: TMAP AppKey 인증
# ---------------------------------------------------------
if st.session_state.step == 1:
    st.markdown("### Verify TMAP API Key")
    st.caption("실시간 경로 탐색 및 출발·목적지 POI 검색을 위해 TMAP AppKey를 먼저 인증합니다.")

    st.markdown('<div class="rg-card">', unsafe_allow_html=True)
    col_title, col_info = st.columns([4, 1])
    with col_title:
        st.markdown("**TMAP AppKey Verification**")
    with col_info:
        with st.popover("ℹ️ 설명"):
            st.write("입력하신 API 키는 서버나 코드에 저장되지 않으며, 현재 브라우저 세션 내에서만 안전하게 사용됩니다.")

    tmap_input = st.text_input(
        "TMAP AppKey",
        value=st.session_state.tmap_key,
        type="password",
        placeholder="TMAP AppKey를 입력하세요",
    )
    st.session_state.tmap_key = tmap_input

    if st.session_state.tmap_ok:
        st.markdown('<div class="rg-status-ok">✅ 인증 완료 (Connected)</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="rg-status-warn">⚠️ 연결 확인 필요 (Unverified — Ready to test)</div>', unsafe_allow_html=True)

    if st.button("🔑 Verify Key (연결 테스트)", type="primary", use_container_width=True):
        with st.spinner("TMAP API 키 확인 중..."):
            ok, msg = verify_tmap_key(tmap_input)
            st.session_state.tmap_ok = ok
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)
    st.markdown("[TMAP Open API 포털에서 키 발급받기 ↗](https://openapi.sk.com/)")
    st.markdown("</div>", unsafe_allow_html=True)

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        if st.button("⚡ 샘플 체험 모드로 시작", use_container_width=True):
            st.session_state.demo_mode = True
            st.session_state.step = 3
            st.rerun()
    with c2:
        if st.button("Continue to Step 2 →", disabled=not st.session_state.tmap_ok, use_container_width=True):
            st.session_state.demo_mode = False
            st.session_state.step = 2
            st.rerun()


# ---------------------------------------------------------
# STEP 2: KMA (기상청) & TAAS (도로교통공단) 인증
# ---------------------------------------------------------
elif st.session_state.step == 2:
    st.markdown("### Verify Weather & Accident APIs")
    st.caption("기상 특보·실황(KMA) 및 최근 3개년 교통사고 정보(TAAS)를 연결합니다.")

    st.markdown('<div class="rg-card">', unsafe_allow_html=True)
    ck1, ck2 = st.columns([4, 1])
    with ck1:
        st.markdown("**기상청 특보·단기예보 (KMA Key)**")
    with ck2:
        with st.popover("ℹ️ 설명"):
            st.write("공공데이터포털의 일반 인증키(Encoding 또는 Decoding)를 입력하세요. 실시간 강수·적설·결빙 가중치 평가에 반영됩니다.")
    kma_input = st.text_input("ServiceKey (KMA)", value=st.session_state.kma_key, type="password")
    st.session_state.kma_key = kma_input
    if st.session_state.kma_ok:
        st.markdown('<div class="rg-status-ok">✅ 인증 완료 (Connected)</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="rg-status-warn">⚠️ 미인증 (건너뛰기 시 샘플 기상 가중치 적용)</div>', unsafe_allow_html=True)
    if st.button("Verify KMA Key", use_container_width=True):
        with st.spinner("기상청 API 키 확인 중..."):
            ok, msg = verify_kma_key(kma_input)
            st.session_state.kma_ok = ok
            st.success(msg) if ok else st.error(msg)
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rg-card">', unsafe_allow_html=True)
    ct1, ct2 = st.columns([4, 1])
    with ct1:
        st.markdown("**도로교통공단 교통사고분석 (TAAS Key)**")
    with ct2:
        with st.popover("ℹ️ 발급안내"):
            st.write(
                "1. 공공데이터포털(data.go.kr) 로그인\n"
                "2. TAAS 다발지역 API 활용신청\n"
                "3. 발급된 ServiceKey 입력\n"
                "※ 미인증 시 내장 샘플 사고 데이터로 진행됩니다."
            )
    taas_input = st.text_input("TAAS 인증키 (ServiceKey)", value=st.session_state.taas_key, type="password")
    st.session_state.taas_key = taas_input
    if st.session_state.taas_ok:
        st.markdown('<div class="rg-status-ok">✅ 인증 완료 (Connected)</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="rg-status-warn">⚠️ 미인증 (건너뛰기 시 샘플 사고 데이터 사용)</div>', unsafe_allow_html=True)
    if st.button("Verify TAAS Key", use_container_width=True):
        with st.spinner("TAAS API 키 확인 중..."):
            ok, msg = verify_taas_key(taas_input)
            st.session_state.taas_ok = ok
            st.success(msg) if ok else st.error(msg)
    st.markdown("[공공데이터포털 TAAS 활용신청 안내 ↗](https://www.data.go.kr/)")
    st.markdown("</div>", unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        if st.button("← Step 1", use_container_width=True):
            st.session_state.step = 1
            st.rerun()
    with c2:
        if st.button("Continue to Step 3 →", type="primary", use_container_width=True):
            st.session_state.step = 3
            st.rerun()


# ---------------------------------------------------------
# STEP 3: 경로 설정 (검색 + 후보 선택 + GPS + 핀 찍기)
# ---------------------------------------------------------
elif st.session_state.step == 3:
    st.markdown("### Set Your Route")
    st.caption("출발지·목적지를 검색해 후보에서 선택하거나, 지도를 탭해 직접 핀을 찍을 수 있습니다.")

    with st.form("route_search_form"):
        o_kw = st.text_input("출발지 검색 (Origin)", value=st.session_state.origin["name"])
        d_kw = st.text_input("목적지 검색 (Destination)", value=st.session_state.dest["name"])
        submitted = st.form_submit_button("🔍 위치 후보 검색", use_container_width=True)
        if submitted:
            st.session_state.origin_candidates = search_poi(o_kw, st.session_state.tmap_key)
            st.session_state.dest_candidates = search_poi(d_kw, st.session_state.tmap_key)

    col_gps, col_pin = st.columns(2)
    with col_gps:
        if st.button("📍 현위치(GPS) 출발지 설정", use_container_width=True):
            try:
                from streamlit_js_eval import get_geolocation
                loc = get_geolocation()
                if loc and "coords" in loc:
                    st.session_state.origin = {
                        "name": "현위치 (GPS)",
                        "lat": loc["coords"]["latitude"],
                        "lon": loc["coords"]["longitude"],
                    }
                    st.success("현위치 좌표가 출발지로 설정되었습니다.")
                else:
                    st.info("브라우저 위치 권한을 허용한 뒤 다시 눌러 주세요.")
            except ImportError:
                st.info("실제 GPS 연동은 `pip install streamlit-js-eval` 후 활성화됩니다.")
    with col_pin:
        st.session_state.pin_target = st.radio(
            "지도 클릭 시 지정 대상",
            ["출발지", "목적지"],
            horizontal=True,
            label_visibility="collapsed",
        )

    if st.session_state.origin_candidates:
        o_choice = st.selectbox(
            "출발지 후보 선택",
            options=range(len(st.session_state.origin_candidates)),
            format_func=lambda i: f"{st.session_state.origin_candidates[i]['name']} ({st.session_state.origin_candidates[i]['addr']})",
        )
        st.session_state.origin = st.session_state.origin_candidates[o_choice]

    if st.session_state.dest_candidates:
        d_choice = st.selectbox(
            "목적지 후보 선택",
            options=range(len(st.session_state.dest_candidates)),
            format_func=lambda i: f"{st.session_state.dest_candidates[i]['name']} ({st.session_state.dest_candidates[i]['addr']})",
        )
        st.session_state.dest = st.session_state.dest_candidates[d_choice]

    center_lat = (st.session_state.origin["lat"] + st.session_state.dest["lat"]) / 2
    center_lon = (st.session_state.origin["lon"] + st.session_state.dest["lon"]) / 2
    m = folium.Map(location=[center_lat, center_lon], zoom_start=11, tiles="CartoDB dark_matter")
    folium.Marker(
        [st.session_state.origin["lat"], st.session_state.origin["lon"]],
        tooltip=f"출발: {st.session_state.origin['name']}",
        icon=folium.Icon(color="green", icon="play"),
    ).add_to(m)
    folium.Marker(
        [st.session_state.dest["lat"], st.session_state.dest["lon"]],
        tooltip=f"도착: {st.session_state.dest['name']}",
        icon=folium.Icon(color="red", icon="flag"),
    ).add_to(m)

    map_data = st_folium(m, height=300, use_container_width=True)
    if map_data and map_data.get("last_clicked"):
        clat = round(map_data["last_clicked"]["lat"], 5)
        clon = round(map_data["last_clicked"]["lng"], 5)
        if st.session_state.pin_target == "출발지":
            st.session_state.origin = {"name": f"핀 지정 ({clat}, {clon})", "lat": clat, "lon": clon}
        else:
            st.session_state.dest = {"name": f"핀 지정 ({clat}, {clon})", "lat": clat, "lon": clon}
        st.toast(f"{st.session_state.pin_target} 좌표가 핀으로 업데이트되었습니다!")

    st.session_state.route_mode = st.radio(
        "경로 탐색 옵션",
        ["안전 우선 경로", "최단 시간 경로"],
        horizontal=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        if st.button("← 이전 단계", use_container_width=True):
            st.session_state.step = 1 if st.session_state.demo_mode else 2
            st.rerun()
    with c2:
        if st.button("🛡️ 브리핑 생성 (Generate Briefing)", type="primary", use_container_width=True):
            st.session_state.step = 4
            st.rerun()


# ---------------------------------------------------------
# STEP 4: 기상 가중 안전경로 브리핑 & 버퍼/범례 & TTS
# ---------------------------------------------------------
elif st.session_state.step == 4:
    st.markdown("### Safety Briefing")
    accidents_raw, data_source_label = get_active_accidents()
    weather = fetch_kma_weather_summary(st.session_state.kma_key, st.session_state.demo_mode)
    accidents = apply_weather_risk(accidents_raw, weather)

    # 상단 기상 실황 배너
    st.markdown(f"""
    <div class="rg-weather-banner">
        <div>
            <b>🌧️ {weather['source']}:</b> {weather['label']}<br>
            <span style="color:#7dd3fc;">(기상 가중치 x{weather['weight']:.2f} 적용)</span>
        </div>
        <span class="rg-weather-pill">기상 가중 반영</span>
    </div>
    """, unsafe_allow_html=True)

    st.caption(
        f"출발: **{st.session_state.origin['name']}** → 도착: **{st.session_state.dest['name']}** "
        f"| `{data_source_label}` + `{weather['source']}`"
    )

    route_pts = fetch_route_coords(st.session_state.origin, st.session_state.dest, st.session_state.tmap_key)
    mid_lat = (st.session_state.origin["lat"] + st.session_state.dest["lat"]) / 2
    mid_lon = (st.session_state.origin["lon"] + st.session_state.dest["lon"]) / 2

    m = folium.Map(location=[mid_lat, mid_lon], zoom_start=11, tiles="CartoDB dark_matter")
    folium.PolyLine(route_pts, color="#38bdf8", weight=5, opacity=0.9, tooltip="안전경로").add_to(m)

    folium.Marker(
        [st.session_state.origin["lat"], st.session_state.origin["lon"]],
        tooltip=f"출발: {st.session_state.origin['name']}",
        icon=folium.Icon(color="green", icon="play"),
    ).add_to(m)
    folium.Marker(
        [st.session_state.dest["lat"], st.session_state.dest["lon"]],
        tooltip=f"도착: {st.session_state.dest['name']}",
        icon=folium.Icon(color="blue", icon="flag"),
    ).add_to(m)

    for acc in accidents:
        popup_html = (
            f"<b>{acc['지점']}</b> ({acc['연도']})<br>"
            f"등급: <b>{acc['평가등급']}</b> (가중점수 {acc['기상가중점수']})<br>"
            f"유형: {acc['유형']}<br>"
            f"심각도: {acc['심각도']} ({acc['건수']}건)<br>"
            f"위반: {acc['위반법규']}<br>"
            f"기상: {acc['기상코멘트']}<br>"
            f"세부: {acc['세부내용']}"
        )
        folium.Circle(
            location=[acc["lat"], acc["lon"]],
            radius=acc["버퍼반경_m"],
            color=acc["색상"],
            fill=True,
            fill_opacity=0.25,
            tooltip=f"⚠️ {acc['지점']} ({acc['평가등급']} · x{weather['weight']:.2f})",
            popup=folium.Popup(popup_html, max_width=270),
        ).add_to(m)

    st_folium(m, height=340, use_container_width=True)
    st.markdown("""
    <div class="rg-legend">
        <span><span style="color:#dc2626;">●</span> 최고위험(기상가중)</span>
        <span><span style="color:#f59e0b;">●</span> 주의상향</span>
        <span><span style="color:#38bdf8;">━</span> 추천 안전경로</span>
    </div>
    """, unsafe_allow_html=True)

    high_cnt = sum(1 for a in accidents if a["평가등급"] == "최고위험")
    mid_cnt = sum(1 for a in accidents if a["평가등급"] == "주의상향")
    total_cases = sum(int(a.get("건수", 1)) for a in accidents)

    st.markdown("#### 🔊 안전 브리핑 음성 안내")
    first_acc = accidents[0]
    tts_text = (
        f"출발지 {st.session_state.origin['name']}에서 목적지 {st.session_state.dest['name']}까지 "
        f"현재 기상 조건은 {weather['label']}이며, 가중치 {weather['weight']:.2f}배가 반영되었습니다. "
        f"최고위험 {high_cnt}개소, 주의상향 {mid_cnt}개소를 포함해 총 {len(accidents)}개 위험 구간이 감지되었습니다. "
        f"첫 번째 주의 지점은 {first_acc['지점']}로, {first_acc['세부내용']}입니다. "
        f"제동거리를 넉넉히 확보하고 서행 운전하시기 바랍니다."
    )
    if st.button("▶️ 음성 브리핑 생성 및 재생", use_container_width=True):
        with st.spinner("음성 생성 중..."):
            audio_bytes = make_tts_bytes(tts_text)
            st.audio(audio_bytes, format="audio/mp3")

    st.markdown(f"""
    <div class="rg-summary-bar">
        ⚠️ 기상 가중 위험 평가: 최고위험 {high_cnt}개소, 주의상향 {mid_cnt}개소 감지 (최근 3년 {total_cases}건)
    </div>
    """, unsafe_allow_html=True)

    for acc in accidents:
        st.markdown(f"""
        <div class="rg-accident-card{acc['카드클래스']}">
            <b>📍 {acc['지점']} ({acc['연도']} · {acc['건수']}건)</b><br>
            <span class="rg-tag {acc['태그클래스']}">● {acc['평가등급']}</span>
            <span class="rg-tag rg-tag-w">기상 가중 x{weather['weight']:.2f}</span><br>
            유형: {acc['유형']} | 심각도: {acc['심각도']}<br>
            위반법규: {acc['위반법규']}<br>
            기상 분석: {acc['기상코멘트']}<br>
            세부내용: {acc['세부내용']}
        </div>
        """, unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        if st.button("🔄 경로 재탐색 (Re-route)", use_container_width=True):
            st.session_state.step = 3
            st.rerun()
    with c2:
        if st.button("🔑 API 키 재설정", use_container_width=True):
            st.session_state.step = 1
            st.rerun()
