# frontend

Vue 3 + TypeScript + Vite + Pinia + Vue Router + Element Plus. 상위 저장소 규칙(계획 승인 필수 등)은 루트 `CLAUDE.md`를 따른다.

## 실행

로컬/운영 Node 버전을 22 LTS로 통일하기로 했음(`.nvmrc` 참고). 시스템에 다른 Node 버전이 이미 깔려 있어도 이 프로젝트에서는 22를 써야 함 — `nvm`(nvm-windows 등)으로 버전을 맞추는 걸 권장:

```bash
cd frontend
nvm install 22   # 최초 1회 (버전 관리자에 22가 없을 때만)
nvm use 22
npm install       # 최초 1회
cp .env.example .env
npm run dev
```

`nvm-windows` 사용 시 `nvm use`가 심볼릭 링크 생성을 위해 관리자 승인(UAC)을 요구할 수 있음 — Windows 개발자 모드를 켜두면 매번 승인 없이 동작함(설정 > 개인정보 및 보안 > 개발자용).

## 구조

- `src/router/` — vue-router
- `src/stores/` — Pinia 스토어
- `src/views/` — 화면 단위 컴포넌트 (`DashboardView.vue` 메인 대시보드, `GuideView.vue` — POF/COF/DOF 지표·판정기준 안내 `/guide`, `FacilityGuideView.vue` — 설비 안내 `/guide/facilities`. 두 안내 페이지는 `components/GuideTabs.vue` 머리글을 같이 쓰고, 폭 1160·카드·글자 크기 양식도 같게 맞춘다 — 한쪽을 바꾸면 다른 쪽도 확인)
- `src/api/client.ts` — axios 인스턴스, `VITE_API_BASE_URL` 사용
- `src/components/detail/` — 설비유형별 상세 본문(`Ef1DetailBody.vue` ~ `Ef7DetailBody.vue`). `EquipmentDetailPanel.vue`는 공통 헤더·점수·차트만 갖고, `type_detail.ef_code`로 본문을 고른다. 본문은 "원본 데이터 전체 보기" 펼침 영역만 맡고(요약 4줄은 2026-10-29 제거 — 패널 왼쪽 칸은 POF·COF·DOF 막대만), `raw-*` 클래스 스타일은 패널이 `:deep()`으로 입힌다.

## 설비유형 (Stage 8-5)

- 유형 목록과 감점 항목 라벨은 `/api/equipment-types`(스토어 `equipmentTypes`, `breakdownFor(ef_code)`)에서 온다 — `utils/scoreBreakdown.ts`에 라벨을 하드코딩하지 않는다. 근거 툴팁 문구만 유형별 맵(`EF1_EVIDENCE` ~ `EF7_EVIDENCE`)으로 둔다.
- 공통 표시(점검필요 순위, 상세 패널 헤더, 설비목록 카드·리스트)는 모든 유형에 있는 값만 쓴다 — 전압 대신 가동년월(`utils/formatDate.ts`의 `formatMonth`, 2026-10-29 Stage 10-0). 유형별 값(예: EF1 1차전압)은 각 `EfNDetailBody.vue`에 둔다.
- 새 설비유형을 붙일 때: `types/equipment.ts`에 `EfNTypeDetail` 추가(→ `TypeDetail` union), `components/detail/EfNDetailBody.vue`, `scoreBreakdown.ts`의 근거 맵, 패널 헤더 부제(`typeSubtitle`), 가이드의 계산 방법 설명(`utils/typeGuide.ts`의 `TYPE_GUIDES` — 없으면 가이드에 항목 목록만 나옴). 필터·KPI·분포도·가이드 항목 목록은 메타데이터로 자동 반영된다.
- 설비유형 표시는 "설비명 EF코드" 순서로 통일한다(2026-11-19, 지표 설명 "변압기 EF1" 기준) — 코드를 작게(12px·#8891a0) 따로 그릴 수 있는 곳은 이름 뒤에 작은 글자로(`MultiSelectFilter` 선택지의 `sub`), 기본 선택 상자처럼 글자 하나만 되는 곳은 `utils/formatValue.ts`의 `typeLabel(이름, 코드)`. "EF1 · 변압기"처럼 코드를 앞에 두지 않는다.
- 세 축 한글 이름(설비상태·고장영향성·고장예방력)은 `utils/formatValue.ts`의 `AXIS_NAME` 하나만 쓴다(2026-11-19). 표기는 화면 전체 "POF(설비상태)" 형식(영어 약자 + 괄호 한글, 띄어쓰기 없음)으로 통일 — 3D 분포도 축 이름, 점검필요 순위 칸 머리 "POF(설비상태) 85.0"(괄호 부분은 작은 회색), 선택 설비 패널 막대 이름(한 줄)·차트 제목·시뮬레이터 결과 막대·"원본 데이터" 묶음 제목 "POF(설비상태) 구성". 설비목록 카드·리스트 표와 분포도 마우스 정보창은 자리가 없어 약자만. 3D 분포도 시작 크기·위치는 아래 "분포도" 항목(`RiskScatterChart.vue`).
- 시작 화면 필터는 사업장 H1 · 설비유형 수배전반(EF4) — `stores/equipment.ts`의 `START_FACTORY_FILTERS`/`START_EQUIPMENT_TYPE_FILTERS`(2026-11-19). 첫 로드에서만: 데이터에 없는 사업장은 빼고, 남는 게 없으면 "전체"가 아니라 데이터가 있는 사업장을 모두 체크(A안). 그 뒤 다시 불러올 때는 사용자 선택을 덮어쓰지 않는다(`startApplied`). 페이지 이동 후 돌아오면 선택 유지, 새로고침하면 시작 필터로.
- 진단 이력(Stage 24-1, 2026-12-08부터 가운데 팝업): `EquipmentDetailPanel.vue`가 팝업 상태를 provide(`utils/diagnosisHistoryContext.ts` — 한 번에 한 묶음, `switchTo`로 팝업 머리의 묶음 탭 전환, 닫으면 연 칩·값 줄로 포커스 복귀, 설비가 바뀌거나 원본 데이터를 접으면 닫힘). 팝업은 `DiagnosisHistory.vue`가 body로 Teleport(✕·Esc·바깥 클릭, 휴대폰 폭 전체 화면, 점수 시뮬레이터 팝업과 같은 모양) — 테스트 `DiagnosisHistory.test.ts`(jsdom에 없는 ResizeObserver는 테스트에서 채움). `Ef1/2/3DetailBody.vue`의 진단일 줄은 `DiagnosisChip`(이력 N건), 묶음 값 줄은 `DiagnosisField`(누르면 그 칸 탭으로 열림, 이력이 없으면 일반 줄). 팝업 본문 `DiagnosisHistory.vue`(표 + 탭 — 표는 항목 × 진단일, `utils/diagnosisChart.ts` `buildHistoryTable`; 표 칸은 flex 안이라 `min-width: 0`이 있어야 가로 스크롤이 된다) → `DiagnosisTrendChart.vue`(SVG, 좌표는 `utils/diagnosisChart.ts` `buildTrend`, 값·진단일 글씨 위치도 거기서 정해 테스트가 겹침을 확인). 마지막 탭은 감점이면 막대, EF3 POF처럼 점수면 꺾은선(`scoreIsDeduction`). 감점 기준선·감점 값은 API `charts` 그대로 — 프론트에 기준값을 두지 않는다. 빈 진단 항목(Stage 30): 항목 그래프는 값이 있는 진단일만(`buildTrend`의 `hasValue`, 감점 탭은 전부), 이력 표 빈 칸 "—", `DiagnosisField`는 묶음 `carried`가 있으면 값 옆 "(날짜 값)". 관리자 임포트 결과의 `history_notes`는 `utils/dataAdmin.ts` `historyNotesOf`로 "진단 이력" 안내. 진단 이력 전용 파일(Stage 24-2): `DataImportPanel.vue` 대상 라디오에 "진단 이력 · 묶음"(`targets`의 `history_groups`, 라디오 값 `history:<key>` → API `history` 파라미터, `table`은 빈 값) — 고르면 교체·행 편집을 막고(붙여넣기 추가·갱신만), 미리보기에 `최근` 표(그 설비 최근 진단이 되는 줄), 결과 `kind: "history"`(`applyLines`). 내려받기 표 "진단 이력" 열. 테스트 `DataImportPanel.test.ts`.
- 계산식 상세 페이지(`views/FormulaGuideView.vue` `/guide/formulas?type=`, Stage 22-11): 내용은 백엔드 `FORMULA_DOCS`(API `fetchFormulaDocs`)를 그대로 그린다 — 수식은 `components/MathTex.vue`(KaTeX, 글꼴 번들), 표 문구는 `utils/formulaDocs.ts`(구간 `gt` 초과·`ge` 이상). 수식·구간 값을 프론트에 하드코딩하지 않는다. `typeGuide.ts`에는 축별 요약 문구만 둔다(옛 `formulas` 블록은 없앰).
- 화면 라벨은 원본(`ref_data`) 라벨 표현을 따른다 — 원본에 없는 용어(예: 계산식 이름)를 라벨에 덧붙이지 않는다. 계산식 설명은 가이드(`typeGuide.ts`)에 둔다(2026-10-19, GIS 라벨의 "(와이블)" 제거).
- 점수는 원본 공식대로 음수가 될 수 있다 — 막대·분포도는 표시만 0~100으로 자른다.
- 점수 지표(POF·COF·DOF, 감점 항목, 종합점수)는 모든 유형에서 소수 첫째 자리로 보여준다(Stage 13-0) — `utils/formatValue.ts`의 `formatScore()`, 원본 데이터 보기의 감점 칸은 `na(…, { digits: 1 })`.
- 유형별 입력값·파생값은 null(입력파일 N/A)일 수 있다(Stage 11) — 상세 본문·근거 툴팁·부제는 값을 `utils/formatValue.ts`의 `na()`로 감싸 "N/A"로 보여준다. null에 `toFixed`/`toLocaleString`을 직접 걸지 않는다(타입이 `number | null`이라 vue-tsc가 잡는다).

## 설비 안내·사진 (Stage 17)

- 설비 설명 문구는 `utils/facilityInfo.ts`(`FACILITY_INFO`, EF 코드 키) 한 곳 — 이름은 `ef_name`(API)을 쓰고 여기 두지 않는다. 사진은 `assets/facilities/` **파일 이름 규칙**으로 연결한다(2026-12-17, `import.meta.glob` + `pickPhotos` — 운영 사진은 파일만 바꿔 넣어 교체, 절차는 그 폴더 `README.md`): 정지 사진 `ef<N>.png|jpg|jpeg|webp`(표·계통도, 둘 이상이면 이 순서로 하나) + 선택 `ef<N>.anim.webp`(움직이는 사진 기본 — 대시보드 "선택한 설비" 카드·안내 페이지 상세 카드) / `ef<N>.anim.gif`(WebP를 못 쓰는 브라우저용). 움직이는 사진이 없으면 정지 사진만, 사진이 하나도 없으면 아이콘·이름만(`hasPhoto`). 고르는 규칙은 `components/FacilityImage.vue` 한 곳(움직임 줄이기 설정 → 정지 사진, 받는 동안 정지 사진 배경) — 화면에서 `<img>`로 직접 넣지 않는다. 원본은 `design/elec_fac_img`(git 제외), 아래 이름표를 잘라낸 496×366 가공본만 둔다.
- 대시보드 "선택한 설비" 카드(`SelectedFacilityCard.vue`)의 숫자는 `store.equipmentList`(사업장 필터 적용) 기준 — KPI와 같아야 한다. 안내 페이지 현황은 `store.allEquipment`(전체 사업장).
- 정보가 없는 유형도 깨지지 않는다(카드 아이콘, 안내 페이지 이름·항목만). 계통도(`FacilityFlowDiagram.vue`)는 7개 유형 고정 배치라 새 유형은 배치를 직접 추가해야 나온다.
- "이 시스템이 보는 항목"은 `breakdownFor(code).pof` 라벨 — 문구로 하드코딩하지 않는다.

## 점수 시뮬레이터 (Stage 19)

- 메인 화면 분포도 제목 `?` 옆 "시뮬레이터" 버튼(계산기 아이콘, 2026-11-19 `#` 뺌) → `components/ScoreSimulatorDialog.vue`(Teleport 팝업, 시안 A). API `api/simulator.ts`(`/api/simulator/*`, 대시보드와 같은 권한, DB 쓰기 없음), 순수 함수 `utils/simulator.ts`.
- 입력 칸·허용값·N/A 가능 여부는 서버 양식(`form.columns`)을 그대로 따른다 — 화면에 칸을 하드코딩하지 않는다. 사업장 목록도 서버가 주는 `sites`(그 유형 설비가 있고 사업장별 참고표에도 행이 있는 곳)만 쓴다.
- 메인 화면 사업장 필터 선택지도 코드에 고정하지 않는다 — 스토어 `factoryCodes`(받아 둔 전체 설비에 있는 사업장)에서 만든다. 다시 불러온 데이터에 없는 사업장은 `load()`가 선택에서 뺀다.
- 계산은 "계산하기" 버튼으로만(자동 계산 없음). "원래 점수"는 시작값을 같은 기준일(오늘)로 계산한 `baseline`.

## 로그인·역할 (Stage 16-1)

- 화면 위 맨 오른쪽 로그인 카드는 `components/UserBadge.vue`(메인·관리자 화면 공통, 2026-11-19 시안 D) — 동그라미(이름 첫 글자)·"이름님 / 역할"·로그아웃 아이콘 버튼(aria-label·title "로그아웃"), 역할 글자색은 관리자 청록·등록 사용자 파랑·일반 사용자 회색. 표시 규칙은 `utils/userBadge.ts`의 `badgeView`(`ROLE_LABEL`), 이름이 없는 로컬 비밀번호 로그인은 열쇠 아이콘 + "관리자 / 비밀번호 로그인". 메인 화면은 그 왼쪽에 사업장·설비유형 2단 요약 `components/FilterSummaryBox.vue`(행마다 한 줄, 사업장 4곳·설비유형 3개 넘으면 "외 N", 마우스를 올리면 전체 목록 — `utils/filterSummary.ts`). 로그인 전이고 서버가 SSO 모드가 아니면 `VITE_PREVIEW_USER` 이름으로 일반 사용자 미리보기만 그린다(세션·권한 없음, 로그아웃은 동작 안 함). 서버 인증 방식은 `App.vue`가 `auth.authMode`에 채운다.
- `stores/auth.ts`가 세션(토큰·역할 `admin`/`user`/`general`·이름)을 들고 **탭 단위 `sessionStorage`**에 보관한다(새로고침 유지, 탭 닫으면 사라짐). getter `isAdmin`(모든 관리자 탭)·`isRegistered`(테이블 조회).
- SSO 콜백 프래그먼트(`#token=…&role=…&name=…` / `#error=코드&detail=…`)는 `main.ts`가 앱 시작 때 `consumeCallbackHash()`로 한 번 읽고, 라우터 첫 이동이 끝난 뒤 `router.replace`로 주소창에서 지운다(`history.replaceState`로 먼저 지우면 vue-router가 해시를 되살린다) — 화면마다 따로 읽지 않는다. 오류 문구는 `auth.ssoError`.
- `api/client.ts`의 `installAuthInterceptors()`가 모든 요청에 토큰을 싣고, 보낸 토큰이 401이면 세션을 지운다(→ 로그인 화면).
- `App.vue`: `auth-config`의 `dashboard_login_required`(AUTH_MODE=sso)이고 미로그인이면 `/admin` 외 화면 대신 `LoginGate.vue`를 보여준다. SSO 버튼은 `ssoLoginUrl(현재 경로)`로 돌아올 화면을 넘긴다.
- 관리자 화면 탭: 테이블 조회 / 데이터 입력(`DataImportPanel.vue` — 입력 방법 붙여넣기(붙여넣기 → 검증 → 입력값 미리보기 → 확정) 또는 행 편집(`DataRowEditor.vue`, Stage 18 — 지금 데이터를 표로 고치고 고친·추가 행만 같은 `/import` 추가·갱신으로, 순수 함수 `utils/rowEditor.ts`), 내려받기. 데이터 입력 탭은 `KeepAlive`라 다른 탭에 다녀와도 내용 유지) / 접근 권한 관리 — 뒤의 둘은 admin만. 테이블 조회는 admin이면 `SqlQueryPanel.vue`(SQL 입력창 + 결과 그리드, Stage 16-5), 등록 사용자는 테이블을 눌러 보는 페이지 조회. general 역할은 "조회 전용 계정" 안내만 본다.
- 붙여넣기 파싱은 `utils/pasteData.ts`(백엔드와 같은 규칙 — 빈 줄은 건너뛰되 줄 번호 유지, 서버 오류 `row_number`와 미리보기 행이 맞아야 함). SQL 화면 순수 함수는 `utils/sqlResult.ts`. 데이터 입력 탭 내려받기 카드 맨 위에 전체 DB .sql 버튼(`downloadFullSqlDump`, Stage 16-8). 데이터 입력 탭 맨 위는 "점수 갱신" 카드(`ScoreRefreshCard.vue`, Stage 21-1 — 마지막 갱신 결과·실패 유형·최근 기록, "지금 갱신" → `POST /api/admin/score-refresh`, 표시 규칙 `utils/scoreRefresh.ts`. 21-1b: 서버 자동 갱신 켜짐/꺼짐 표시, DB가 최신 버전이 아니면 빨간 업그레이드 안내 + 버튼 막음, 실행 구분 `startup` "서버 시작"·`daily` "자동").
- 5개년 POF 예측 분포(Stage 26-2, 2026-12-08 시안 수정안 A): `DashboardView.vue` 점검필요 카드(`risk-panel`) 맨 아래 `components/ProjectionDistribution.vue` — 펼침 버튼·상자는 설비 상세 "원본 데이터 전체 보기"(`.raw-toggle`·`.raw-group`·`.raw-title`)와 같은 모양(바꾸면 둘 다). 처음 펼칠 때 `fetchProjectionSummary`, `version`(store.allEquipment)이 바뀌면 다시 받음. 필터는 `equipmentIds`(store.equipmentList). 계산은 `utils/projectionDistribution.ts`(연도별 수·묶음 표·목록·표 표시 조건). 목록에서 설비를 누르면 `selectFromProjection`이 선택하고 상세 화면 앞 `detail-anchor`로 스크롤. 테스트 `ProjectionDistribution.test.ts`·`projectionDistribution.test.ts`.
- 분포도(Stage 28, 2026-12-09 안 B): `RiskScatterChart.vue` 위 탭 3D / POF·COF 평면 / POF·DOF 평면(`utils/riskPlane.ts`의 `CHART_VIEWS`, 마지막 탭 localStorage `eflms.riskChartView`). 3D는 x=COF · y=DOF · z=POF — 경계 상자는 [POF, COF, DOF]로 계산하고 그릴 때만 축을 옮긴다. 평면은 Plotly 2D(같은 gl3d 묶음에 들어 있음), 탭을 바꾸면 그림을 지우고 새로 그린다(`drawPlot`). 판정 기준 숫자(60/40, 완화 50/30, 완화 조건 COF·DOF 60 초과)는 `riskPlane.ts` 한 곳 — 백엔드 `classify_status`를 바꾸면 같이 바꾼다. 평면의 빈 점 = 안 보이는 축 60 이하(완화 미적용). 3D 시작 크기는 상자 배율 `aspectratio`로 정한다(2026-12-17 — 직교 투영은 칸 높이에 맞춰 그려서 center→eye 거리로는 크기가 안 바뀐다): 칸 폭 560px 이상이면 `SCENE_RATIO_MAX` 1.2, 좁으면 폭에 비례해 줄임(`sceneRatio`, `currentLayout`에서 계산). 3D 범례는 그림 안 오른쪽 위(`legend` x 1·xanchor right) — 기본 위치(바깥 오른쪽)면 Plotly가 범례 폭만큼 3D 영역을 줄여 그림이 왼쪽으로 쏠리고 키우면 잘린다. 보는 각도는 center→eye (-0.75,-1.28,0.75), 좌우 위치는 center와 eye를 같은 만큼 옮겨 맞춘다(각도 유지) — 화면 오른쪽 = COF+·DOF− 방향. 분포도 칸(`DashboardView.vue` `.risk-body`)은 최소 580px, 왼쪽 분포도 칸 내용(탭·차트·설명)이 길면 늘어난다 — 오른쪽 점검필요 순위 칸은 `contain: size`라 칸 높이를 늘리지 않고 그 안에서만 스크롤(2026-12-17, 고정 580px일 땐 평면 탭 설명이 아래 5개년 예측 버튼과 겹쳤다). 평면 보기는 두 축 범위(-4~104)·눈금 길이가 같다(`scaleanchor` x · `scaleratio` 1, `constrain: domain` — 칸 가운데 정사각형, 칸 높이는 3D와 같은 480px). 평면 그래프 안 파란 구역 글씨는 "완화 구역" 한 단어(2026-12-17 A안 — 뜻은 Plotly 글씨 `hovertext` 마우스 설명과 아래 속 찬 점/빈 점 설명에만, 아래 안내 줄은 "점선 = 완화 기준"). 평면 보기는 차트 아래 `.fill-legend`로 속 찬 점/빈 점 뜻을, 마우스 올림 카드는 `isRelaxed`로 적용 기준을 보여준다. 선택 강조(`trace.selected`)에는 색을 넣지 않는다 — 상태색이 판정 구분이라 덮으면 안 된다. 평면은 고른 점 위에 `buildSelectionRing`(hoverinfo skip 고리 2개)을 덧그린다. 3D 경계 테두리는 `riskPlane.ts` `boundarySegments`가 정상·교체검토·즉시교체 입체를 격자(POF 0/30/40/50/60/100 × COF·DOF 0/60/100) 칸으로 보고 꺾이는 모서리만 한 칸 길이 조각으로 뽑는다. 같은 조각은 정상 > 교체검토 > 즉시교체 하나에만 넣는다 — 길이가 다른 선을 겹쳐 그리면 3D에서 각도마다 앞에 보이는 색이 바뀐다. 판정 기준 숫자를 바꾸면 격자도 그 숫자로 따라간다.
- 5개년 예측 분포 상태 변화(2026-12-17): 기둥 위 숫자 = 그 해 판정이 앞 해와 달라진 설비 수(`utils/projectionDistribution.ts` `transitions`·`changeCounts` — 악화·개선 구분, 한 해 두 단계여도 1, 올해 칸은 "–"), 오른쪽 끝 = 5년 합(변화 횟수). 숫자는 기둥 위 별도 줄(`.proj-change-row`, 점선으로 기둥과 구분) — 왼쪽 줄 이름 "상태 변화 설비(전년 대비)", 오른쪽 "5년 합", 제목 옆 "기둥 위 숫자는 전년 대비 상태가 바뀐 설비 수"(A안). 목록 위 연도 단추("2031년까지"·연도별)와 기둥 위 숫자로 변화 연도 `changeYear`를 고르면 `pickItems(..., changeYear)`가 그 해에 바뀌는 설비(악화 먼저). 칸 선택(`cell`)과 변화 연도는 함께 고르지 않는다(하나를 고르면 다른 하나를 푼다), 표 줄(묶음)은 둘 다와 함께 — 연도 단추 숫자도 묶음 기준. "2031년까지" 목록은 한 대 한 줄이라 두 번 바뀌는 설비가 있으면 합계 > 목록 수(제목 옆 "두 번 이상 바뀌는 설비 k대"). 목록 "바뀌는 해" 칸은 그 해(또는 첫) 변화 "2028년 · 악화 / 교체검토→즉시교체".
- 5개년 예측 분포 표(Stage 28 덧붙임): 숫자 기준은 `ProjectionDistribution.vue`의 `metric`(상태 배열, 기본 `DEFAULT_METRIC` = 교체검토+즉시교체)의 합. `CellPick`은 `{ year, statuses }` — 기둥 칸 클릭은 그 상태 하나로 `metric`까지 맞추고, 단추를 바꾸면 고른 칸의 상태도 따라 바뀐다. 다시 펼치면 기본값으로 돌아가고 고른 칸은 지운다.
- 설비 목록 정렬(Stage 26-1, 2026-12-08 안 B): `DashboardView.vue` 목록 위 "정렬" 기준 선택 상자(`utils/equipmentSort.ts`의 `SORT_FIELDS` — 설비명·종합점수·POF·COF·DOF, 2026-12-17 설비명을 맨 위로) + 방향 버튼(낮은순/높은순, 설비명은 오름/내림차순, `dirLabel`). 정렬은 `sortEquipment`(같은 값이면 종합점수 낮은순 → 설비명). 설비명은 `compareName`으로 숫자를 크기로 비교(eqp2 < eqp10). 카드·리스트에 `sortField`를 넘겨 그 값을 진하게. 정렬 상태는 저장하지 않는다(새로고침하면 `DEFAULT_SORT` 설비명 오름차순, 2026-12-17). 아래 "선택된 설비" 처음 값은 목록 정렬과 무관하게 가장 시급한 설비(`store.equipmentList[0]`).
- EF1 DGA(Stage 25-3, 2026-12-08): 판정 기준이 절연유별이라 원본 데이터 DGA 묶음에 "절연유(판정 기준)"(비면 "N/A(광유 기준)"), 감점 근거 툴팁 "절연유 · TCG · 판정". 그래프 기준선은 API가 그 설비 절연유 기준으로 주므로 화면은 그대로 그린다.
- EF4 수배전반 개정(Stage 32, 2026-12-16): 원본 데이터 보기에 부품열화 4칸 + 종합, 장기미조작, 판넬구분·판넬 등급, 설비교체기간(개월, `score_detail.replace_time_chk` — 입력이 아니라 계산값), 부품단종여부구분·등급, 스펙강화 FAN·조명등 감점 따로. 부하율은 퍼센트 값 그대로 `%`(전에는 비율 ×100). 공급신뢰도는 `utils/scoreBreakdown.ts`의 `reliabilityLabel`(A → "N+N (A)", B → "N+1 (B)", C → "미적용 (C)") — 상세 본문과 근거 툴팁이 같이 쓴다. 부품열화 근거는 종합 + 불량인 칸 이름(`ef4PartThermal`).
- EF1 원본 데이터 보기 Furan 묶음에 "진단 시점 사용년수"(`furan_diag_year`, null이면 N/A = 평가 불가), 근거 툴팁은 "Furan 총량 · 진단 시 사용 N년(연 X) · 판정"(2026-11-19).
- EF3 원본 데이터 보기(Stage 22, 2026-11-20): POF 구성에 안전공사최근진단일·진단결과 4종·온도기반손상률(계산값)·피뢰기, COF에 공동포설·포설/종단 "1 / 2"(감점은 나쁜 값), 계산에 안 쓰는 측정값(PD신호·이론치·누설전류 등)은 "진단 측정값(점수 계산에 안 씀)" 묶음. 3고조파누설전류는 응답 필드 `third_har_leak_curr`. 포설·종단은 빈칸(빈 문자열 = 구간 없음, Stage 22-8)일 수 있어 `utils/formatValue.ts`의 `naOrBlank()`로 `(빈칸)`/`N/A`를 구분해 보여준다. 양식 칸에 `allow_blank`가 있으면 행 편집·시뮬레이터 선택 목록의 빈 항목이 `(빈칸)`(아니면 `(선택)`).
- 선택 설비 패널의 "5개년 POF(설비상태) 예측"(`ScoreProjectionChart.vue`, Stage 21-2)은 서버 `projection`을 그대로 그린다 — 점 색은 그 해 판정, ▲는 직전 해보다 POF 상승, 마우스를 올리면 그 해 POF·판정·바뀐 감점 항목과 오른 이유(`utils/projection.ts`). 제목 ⓘ에 가정 설명(`PROJECTION_NOTE`). "연 -1점 단순 가정"은 없앴다.
- 관리자 "변경 이력" 탭(`ChangeHistoryPanel.vue`, Stage 21-4 — admin만): 변경 목록 → 행별 바뀌기 전후 값(`utils/changeHistory.ts`) → 되돌리기(화면 안 확인 → 실행, 브라우저 대화상자 없음). 데이터 입력 미리보기·행 편집에는 값이 같은 행을 "변경 없음"으로(반영 안 함, `actionCountsOf`의 `same`), 행 편집 반영은 `source: "row_edit"`로 보낸다.
- 메인 화면 KPI 다섯째 칸은 "점수 기준일"(요약 API `score_as_of`~`score_as_of_latest`, 설비마다 다르면 범위) + 캡션 두 줄: "자동 갱신 11-19 00:05"/"수동 갱신 …"(`score_refreshed_at`·`score_refresh_trigger` — startup/daily/schedule = 자동, Stage 21-1c, `utils/scoreRefresh.ts`의 `refreshCaption`) / "진단 데이터 최근 반영일 YYYY-MM-DD"(`data_updated_on`, 날짜는 줄바꿈 안 함). 칸에 마우스를 올리면 자동 갱신 설명(`refreshTooltip`). 점수는 매일 갱신되고 진단 데이터 날짜는 입력·수정 때만 바뀐다(Stage 21-1). `last_updated`는 쓰지 않는다.

## 컨벤션

- `design/Main.dc.html`은 최초 승인 방향(Direction A)을 담은 2026-09-14 시점 목업이며, 그 이후 화면은 목업 갱신 없이 코드에서 직접 반복 개선해왔다(이력은 `docs/ROADMAP.md` 참고). 현재 화면의 정본은 실제 구현 코드(`src/views/`, `src/components/`)다.
- 시크릿/환경별 값은 `.env`로만 주입한다.
