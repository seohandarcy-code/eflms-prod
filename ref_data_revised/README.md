# ref_data_revised — 시스템 계산 수정본 (2026-11-19, 이후 유형별 개정 반영)

`ref_data/`의 원본 계산 양식(`schema_eflms_####.py`)에 **EFLMS 시스템이 실제로 쓰는 계산 규칙**을 반영한 참고용 수정본이다.

- 원본(`ref_data/`)은 수정 금지 — 그대로 두고, 이 폴더에 같은 이름으로 복사한 뒤 고쳤다.
- 같은 입력이면 시스템 계산기(`backend/app/equipment_types/ef*_*.py`)와 **모든 계산 컬럼이 같다**. `backend/tests/test_reference_revised.py`가 유형마다 무작위 입력 300건 + 경계값 입력으로 대조한다. 시스템 계산을 바꾸면 이 폴더도 함께 고쳐야 테스트가 통과한다.
- 파일 구조(INPUT_COLUMNS → CALCULATED_COLUMNS → DISPLAY_COLUMNS, 맨 아래 엑셀 수식 대조 주석)는 원본 그대로다. 바꾼 줄에는 `# 시스템:` 주석이 있다.

| 파일 | 설비유형 | 시스템 계산기 |
|---|---|---|
| `schema_eflms.py` | EF1 변압기 | `ef1_transformer.py` |
| `schema_eflms_gis.py` | EF2 GIS | `ef2_gis.py` |
| `schema_eflms_cable.py` | EF3 초고압케이블 | `ef3_cable.py` |
| `schema_eflms_subaejeon.py` | EF4 수배전반 | `ef4_switchgear.py` |
| `schema_eflms_ups.py` | EF5 UPS | `ef5_ups.py` |
| `schema_eflms_vdp.py` | EF6 VDP | `ef6_vdp.py` |
| `schema_eflms_battery.py` | EF7 배터리 | `ef7_battery.py` |

## 공통 반영 사항 (모든 파일)

| 항목 | 원본 | 수정본(= 시스템) |
|---|---|---|
| 소수 첫째 자리 | 반올림 없음(또는 정수) | 감점 항목(`_minus`)과 `pof`·`cof`·`dof`·`total_score`를 계산 직후 소수 첫째 자리로 — 엑셀 `ROUND(값, 1)`처럼 5에서 올림(-0.25 → -0.3). 파일 위쪽 `round1()`, CALCULATED_COLUMNS 바로 뒤 `_apply_system_rounding()` |
| 합산 | — | 위에서부터 차례로 계산하므로 합계 감점 = 반올림된 항목 감점의 합(화면의 항목 감점을 더하면 축 감점과 정확히 맞음) |
| 운전년수 | `round(경과일/365, 1)` | `round1(경과일/365)`(엑셀식 반올림) |
| 경과연수 감점 | `-floor(운전년수)` | `-운전년수`(12.7년 → -12.7) |
| 감점 dtype | `int` | `float` |

## 설비유형별 반영 사항

| 유형 | 감점 | 원본 | 수정본 |
|---|---|---|---|
| EF1 변압기 | Furan 연평균 `furan_total_per_year` | 합계 ÷ 오늘까지의 운전년수(해가 갈수록 판정이 좋아짐, 설치 18일 이내 0으로 나눔) | 합계 ÷ **Furan 진단 시점 사용년수**(진단일 - 가동년월, 새 칸 `furan_diag_year`) — 날짜가 지나도 그대로. 진단일 ≤ 가동년월이면 평가 불가(감점 0) |
| EF1 변압기 | **변압기 로직 개정(2026-12-07, 사용자 수정본)** — 이 파일이 EF1 기준 | DGA 감점 POF 미합산, DGA O₂·N₂·변동 입력, 절연내력 측정값 6개 → 평균 계산, 보호요소 4개 이상 0 / 3개 −2 / 그 밖 −4 | 사용자 수정본(`schema_eflms_transformer_revised_1207.py`)을 이 파일로 옮김: **DGA 감점 POF 합산**, 절연유 `oil_type`(광유/식물유, 계산 안 씀)·진단일 3개(`dielec_str_te_time`·`acid_measure_time`·`moisture_diag_time`) 추가, 절연내력 평균 `dielec_str_te_avg` 직접 입력(20 이상 적합 그대로), O₂·N₂·변동 삭제, 보호요소 3개 이상 0 / 2개 −2 / 2개 미만 −4. 옮기며 바꾼 것: 산가도 진단일 이름 `acid_mesure_time` → `acid_measure_time`, DISPLAY_COLUMNS를 새 입력에 맞춤 |
| EF1 변압기 | **DGA 절연유·TCG 판정(2026-12-08, 사용자 수정)** | 광유 기준 하나, TCG는 계산만(판정에 안 씀), 절연유는 계산에 안 씀 | 가스별 기준을 절연유별 표 `DGA_LIMITS`(광유 = 이전 기준, 식물유 = 별도 기준·CO₂와 CO₂ ÷ CO 판정 없음) + `DGA_CO2_CO_RATIO`로(절연유 N/A면 광유). **TCG 보정**: 가스 판정 정상이면 TCG 100 이상 추적관리1·200 이상 추적관리2, 추적관리1·2면 TCG 200 이상 이상(`dga_gas_grade` → `dga_diag_cal`) |
| EF1 변압기 | **COF 등급 입력(2026-12-10, 사용자 수정본 `schema_eflms_revised_1210.py`를 이 파일로 옮김 — 그대로)** | 비상대응시간 가능/불가(불가 −6), 교체비용·교체기간은 1차전압으로 계산한 값(교체기간 감점은 교체비용 값을 읽음) | 비상대응시간 등급 A~G(−6~0), 교체비용 등급 A~E(−8~0)·교체시간 등급 A~D(−6~0) 입력, 전압 기반 계산값 삭제. 덧붙임(같은 날): DGA 7종(H2·C2H4·C2H6·CH4·C3H8·CO·CO2)·Furan 4종(5H2F·2FAL·2ACF·5M2F)·권선최고온도 int → float, 고밀도절연지 적용/미적용(미적용 −6) → 종류 KP −12 / TKP −6 / HDC 0 |
| EF2 GIS | 차단기·절연 상태 `cb_stat_minus`·`insul_stat_minus` | `round(…)` | 소수 그대로 |
| EF2 GIS | CB 동작특성 기준치 초과 `cb_op_char_over` | 입력 + 감점 -9 | **삭제**(2026-10-19 미사용 결정) |
| EF2 GIS | 전기적 감점 `gis_elec_minus` | 경과연수 미합산 | 경과연수 `age_minus` **합산**(2026-10-19) |
| EF2 GIS | 누적 차단 전류 `cum_trip_current` | `int` | `float`(실데이터에 소수값) |
| EF2 GIS | **GIS 로직 개정(2026-12-07, 사용자 수정본)** — 이 파일이 EF2 기준 | 차단기동작횟수 감점(기계적), 화재확산 A −6/B 0 | 사용자 개정본(`schema_eflms_gis_revised_1207.py`)을 이 파일로 옮김: 차단기동작횟수 삭제, 옥외부싱 자외선코로나진단(전기적 A −6/B −3/C 0)·차단기조작방식(DOF A −8/B −4/C 0)·O-Ring 재질강화(DOF A −4/B 0) 추가, 화재확산 A −6/B −3/C 0. 옮기며 다듬은 것: 화재확산 mock에 C 추가, `leak_str` 입력 라벨 "연간누기음강화"(원본 '가스기말강화'), DOF 합계의 `+ +` 오타 |
| EF2 GIS | 조작방식 `op_type` | 입력 칸(계산에 안 씀) | **삭제**(2026-12-10, Stage 29 — 실파일에서 빠짐, 점수 영향 없음) |
| EF3 케이블 | 고장률 `failure_rate_minus`, 용량 `risk_mva_minus` | `round(…)` | 소수 그대로 |
| EF3 케이블 | **횡전개 개정(2026-11-20)** — 입력·계산 전반 | `ref_data/` 원본은 옛 양식(손상률 입력, 측정값 구간, 케이블길이 비용, 회선수 신뢰도) | 이 파일이 EF3 기준 — 사용자 횡전개 수정본(진단결과 등급 감점, 온도기반손상률 계산값, 공동포설, 포설·종단 1·2 중 나쁜 값, 등급형 COF, N+x 신뢰도, 피뢰기누설전류 감점). `docs/DATA_DICTIONARY.md` EF3 절 |
| EF3 케이블 | 입력 보완(2026-11-23) — 최대부하 `max_load`, 포설·종단 빈칸 | 정수(`int`), 빈칸 규칙 없음 | `float`(소수 허용). 포설방법·종단접속함 1·2 빈칸은 계산식 그대로 0으로 보고 비교(둘 다 빈칸 = 0, 한쪽만 빈칸 = 다른 쪽 감점). N/A는 공통 규칙(한쪽이라도 N/A면 0) |
| EF3 케이블 | 온도가속계수(2026-11-24, 사용자 수정) | `1/(최고온도 + 298.15)` | `1/(최고온도 + 293.15)`(최고온도 + 20℃의 켈빈). `failure_rate_cal` 한 곳 — 같은 입력에서 손상률 감점이 약 절반 |
| EF3 케이블 | **케이블 로직 개정(2026-12-08, 사용자 수정본 `schema_eflms_cable_1202_revised.py`)** | GIS부하차단·부분방전 알람·이벤트 횟수 없음 | 입력 3개 추가(`load_break_num`·`pd_alarm_num`·`pd_event_num`) + 감점 3개(부하차단 10회 이상 −12 / 5회 이상 −6, 알람 횟수 × −1, 이벤트 횟수 × −5 — 상한 없음) POF 합산. 옮기며 이벤트 감점 줄에 잘못 복사된 `# 시스템:` 주석만 뺐다
| EF4 수배전반 | 차단기 상태 `cb_stat_minus`, 피해규모 `scale_dam_chk_minus` | `round(…)` | 소수 그대로 |
| EF5 UPS·EF6 VDP | 부품 고장확률 5종 `cb`·`cap`·`fan`·`igbt`·`board_stat_minus`, 전기실 온도 `elec_room_max_temp_minus` | `round(…)` | 소수 그대로 |
| EF5 UPS·EF6 VDP | 부하율·모듈 순환전류·모듈 전압차·소음 감점 | `int(…)` | 소수 그대로 |
| EF7 배터리 | (경과연수·소수 첫째 자리 공통 사항만) | | |

일부러 그대로 둔 것(시스템도 같음): EF5·EF6 차단기 교체 횟수 `int(운전년수/7.5)`(횟수), EF7 온도감소계수의 연차 번호 `int(운전년수)`(표 찾기 — 소수 부분은 보간), EF7 중간값 반올림(방전인덱스 `round(…, 3)`, 온도감소계수 `round(…, 1)`).

## 코드에 반영하지 않은 것 (시스템이 데이터를 다루는 방식 — 각 파일 머리말에도 적음)

- **값 없음(N/A)**: 입력파일의 `N/A`는 null로 저장되고, null을 읽는 감점은 0, 그 밖의 파생값은 null(`backend/app/equipment_types/na.py`). 수정본은 원본처럼 값이 다 있는 입력을 전제로 한다. 예외로 EF1 DGA 판정은 빈 가스를 기준을 넘지 않은 것으로 보고 있는 가스로 판정한다(CO₂/CO 비는 둘 다 있고 CO > 0일 때만, 8종 모두 비면 감점 0 — 2026-12-08, `ef1_transformer.dga_diag_cal`). TCG가 N/A(6종 중 하나라도 빔)면 TCG 보정 없이 가스 판정만 쓴다. 값이 다 있으면 `schema_eflms.py`의 `dga_diag_cal`과 결과가 같다.
- **계산 기준일**: 시스템은 기준일을 지정할 수 있다(기본 오늘 = 수정본의 `date.today()`).
- **임포트 허용값**: 원본 판정에 없는 값은 행 오류로 거부(`docs/DATA_DICTIONARY.md` 각 유형 절).
- **전압 0**: EF4~EF7은 원본에 전압 입력이 없어 시스템이 공통 `voltage`에 0을 채운다.
- **EF7 참고표**: 방전이력·온도감소계수 표는 시스템에서 DB 참고표로 관리(사업장별). 수정본은 원본처럼 파일 안의 표를 쓴다.

자세한 결정 배경은 `docs/DATA_DICTIONARY.md` "감점 소수 계산", 각 유형 절의 "원본 그대로 유지하는 판단".
