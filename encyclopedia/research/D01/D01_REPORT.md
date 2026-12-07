# D01 — B42 타일 대상 원장 (1차 실행)

- 기준 main: f1f8fdce9824d3634037486def88fa59943a324e
- 상태: PARTIAL — 정의 및 PNG 파일/지도 목록 전수 확보, 전체 지도 내용 스캔 미완료.
- B42 7개 .tiles와 Tiles/ 2개 별도 .tiles의 원본 바이너리(tdef) 전수 파싱. 헤더·슬롯·속성 수·끝 위치 검사. 출처별 슬롯 및 속성 존재 비트맵 보존. 7개 묶음과 별도 정의 2개를 임의로 병합 확정하지 않음. 동일 이름 키는 비교용으로만 중복 제거.
- v31 로컬 CSV의 전체 고유 키를 체크섬(Adler32)과 이름 집합 검증 후 교차대조. 시각 관찰의 새 인증 없음.
- PNG 406 파일/405 basename, 정의 키와 파일 이름 일치만 기록. PNG 전체 픽셀/슬롯 직접 판독 아님. 대형 스프라이트는 별도.
- 지도 목록 4914개, 4066 고유 Git blob, 12개 blob 직접 분석. 849개 동일 내용 파일의 0_0.tmx는 타일 레이어 0, 동일 SHA 범위만 확장. 전체 지도 객체/TBX 분석 아님. 미조사 셀에서 미발견으로 확정 금지.
- 기존 v255/보류/사용자 판정 유지, 원본과 main 미변경. 이번 작업은 연구 대상 열거이며 지식 추출 완료 아님.

## 교차대조
```json
{
  "canonical_slots": 61418,
  "canonical_propertyful": 35477,
  "canonical_no_properties": 25941,
  "all_slots": 62162,
  "all_propertyful": 35477,
  "all_no_properties": 26685,
  "history_keys": 33643,
  "history_in_canonical": 33422,
  "history_in_all": 33640,
  "all_def_no_history": 28522,
  "canonical_def_no_history": 27996,
  "union_all_sources": 62165,
  "old_only_outside_all": [
    "camping_03 (ayrton orio's conflicted copy 2025-09-10)/19",
    "jumbo_tree_01/0",
    "overlay_graffiti_wall_02/2"
  ],
  "png_names": 405,
  "definition_slots_with_named_png": 47780,
  "definition_sets_without_named_png": 115
}
```

## TMX 조사
```json
{
  "map_inventory_files": 4914,
  "scanned_blobs": 12,
  "failed": 0,
  "covered_cells": 860,
  "remaining": 4054,
  "layers": 267,
  "placements_direct": 1298597,
  "placements_equivalent_scope": 1298597,
  "flagged": 0,
  "unique": 7424,
  "new_vs_old": 46,
  "old_overlap": 7378,
  "old_plus_sample": 10088,
  "new_with_v31": 46,
  "new_without_v31": 0,
  "used_in_canonical": 7422,
  "used_not_all": [
    "jumbo_tree_01/0",
    "camping_03 (ayrton orio's conflicted copy 2025-09-10)/19"
  ],
  "old_not_all": [
    "camping_03 (ayrton orio's conflicted copy 2025-09-10)/19",
    "jumbo_tree_01/0",
    "overlay_graffiti_wall_02/2"
  ]
}
```

## 결과 파일과 원격 blob
- source_inventory.json: 79a8d08e98051d4b17c0c0456ee25e70e1aaf0d3
- v31_key_crosswalk.json: c9ecb2f1d0e0eb422ad3d6d8bb9b766f09c2b85f
- map_file_inventory.json: 7fbe06ce9429a6288e0d0a07cfa6632e8db7dab8
- map_sample_scan.json: f5654d2f68ed64ac6bc010cc11ab4f87ef9ba147

## 다음 작업
D01 남은 지도 4054개 파일 내용 파싱. 동일 blob은 한 번만 처리하고 셀별 대응을 유지한다. GitHub Actions 또는 로컬 저장소 일괄 실행을 활용할 수 있다. 전체 지도 스캔 이후 원본 정의/PNG/기존 연구와 교차대조해 최종 대상 집합 확정. 기존 지식 추출 D02는 완료된 원장 범위부터 병행 가능. 기존 v258 물리 SQLite 및 로즈우드 ZIP의 직접 열람은 별도 보류. 현재 보고는 전체 B42 게임 자산의 완전성을 독립 증명한 것이 아니다.
