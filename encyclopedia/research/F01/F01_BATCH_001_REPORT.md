# F01-001 — 원본 타일 직접 관찰 및 근거 연결 (진행 중)
2026-12-07 | 기준 main f1f8fdce9824d3634037486def88fa59943a324e
Actions 47820568190 success, 결과 99794904c594014da2901495f36cfd45ccc80024. 기존 main/DB 미변경.

## 실제 연구
D04 P1 중 지도에서 사용되며 안전 일반 격자에서 알파가 존재하는 키 97개 선정. industry_railroad_01 23, d_plants_1 19, fixtures_windows_curtains_01 55. 원본 PNG 3장 직접 표시 및 해당 슬롯 육안 관찰; 기존 v31 신규 접촉시트 범위 80키, 이전 개별 관찰 범위 17키. 새 정보는 기존 관찰의 대체가 아니라 별도 관찰. 97키의 원본 SHA 및 크롭 좌표, 알파 존재/경계, 원시 RGBA SHA256, D03 원문 참조 및 D01 지도 집계 연결 검증 성공. 기존 정체/재질 속성 등 원문 유지. 새 부분근거 상태 변화 T02 42, T05 97, T06 97, T07 53, T08 97, T10 95 (총481 영역; 실제 충분한 답 판정이 아님). 지도 배치 합계 201981건(철도175776, 식생17772, 커튼8433). 실제 객체 수 아님. 원격 결과 JSONL 97행 재열람, 중복0.
 
## 원본 속성 및 대표 지도 추가 대조
- industry_railroad_01/0,1: 원본 RenderLayer=Floor, exterior 빈 값 속성 존재. 지도 7_27.tmx Git blob 050693becf7b13b08dbabb904b5c151a44c049fd 실제 XML 재열람, firstgid 9097, FloorOverlay 레이어 인덱스1, level0. 로컬 x192,193,194, y0~4에서 매 행 0,1,2 순서 반복(15개 타일 기록). 이는 레일-침목-레일 3열 배치의 실제 사례이며 전체 궤도 규칙이나 모든 다른 변형의 조립 증명 아님.
- d_plants_1/0: 원본 BlocksPlacement, MoveWithWind, canBeRemoved 빈 값 존재 및 WindType=2. /64는 해당 원본 정의에 속성 없음. 런타임 동작/식물 종 미확정.
- fixtures_windows_curtains_01/58: CustomName=Curtain, Facing=S, IsClosedState 빈 값 존재, MaterialType=Fabric, MoveType=WindowObject, attachedN, curtainN. /60: CustomName=Curtain, Facing=E, GroupName=Beige, MoveType=WindowObject, attachedW, curtainW, IsClosedState 미기재. 양쪽 패치 원본 CurtainSound=Short. 실제 시각적 닫힘/열림의 근거를 제공하되 두 키의 방향이 다르므로 직접 개폐 대응쌍으로 확정하지 않음.
 
## 한계 및 재개
직접 시트 관찰의 해상도와 격자/마스크 영향으로 정밀 픽셀별 사물 분리 미수행. 시각 재질·방향은 후보. 일부 비슷한 슬롯은 공통 외형 설명을 재사용했으며 실제 동일성 및 변형 대응 확정하지 않음. 신규 공식 인증 0. F01 부분 진행: D04 P1 15967개 중 이번 97개 신규 관찰(0.607%); P1의 잔여 15870개는 이번 묶음 미처리, P0/P2/P3/P4/P5도 별도 유지. 전체 계획 작업 수행률 19/33=57.6% 그대로. 다음 F01 묶음은 사용 빈도 높은 지붕/상업 시설 또는 철도 나머지 슬롯을 원본 관찰하고 중복·상충·특수 키 별도 구분. 기존 C04 계약 정합, C05 원격 이관, v31 상세 원문 원격 통합 여전히 미완료.