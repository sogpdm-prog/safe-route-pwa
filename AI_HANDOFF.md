# AI_HANDOFF.md — 안전경로 내비 브리핑 앱 수정 가이드

1. `[SECTION 1]`~`[SECTION 6]` 주석 구조를 유지하세요.
2. API 키는 하드코딩하거나 저장하지 말고 `get_api_key()` 흐름을 유지하세요.
3. API 키 입력 옆 설명 팝오버(`st.popover`)와 샘플 체험 모드를 제거하지 마세요.
4. `st.session_state["result"]` 구조를 하위 호환되게 유지하세요.
5. `st.cache_data`에는 해시 가능한 값만 전달하고, 기상청 `serviceKey`는 `unquote` 처리를 유지하세요.
