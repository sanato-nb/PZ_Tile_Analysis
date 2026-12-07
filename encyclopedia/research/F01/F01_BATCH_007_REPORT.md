# F01-007 통신·전기·조리 설비 원본 외형 연구

원본 기준 `f1f8fdce9824d3634037486def88fa59943a324e`, 직전 연구 커밋 `37ec18725c604d4a428636dede27245a2747fa6e`.

## 범위와 검증
- D04 P1의 appliances_com_01 65개, appliances_cooking_01 12개 전량: 77개 고유 키. F01-001~006 708개와 중복 0. D01/D03 키 및 D03 행 위치 77개 일치.
- 고정 원본 PNG 2개 직접 표시, CRC 및 RGBA 디코딩, 77개 비투명 크롭 SHA256·알파 경계·픽셀수 기록. D03 shard 2,000행 SHA256/gzip CRC 검사 성공. 소형 부품 6개 원본 크롭 별도 시각 확인.
- D01 전체 지도 원장 배치 합계 45,806건(통신/전기 45,003, 조리 803). 이전 원장 재사용이며 전체 지도 신규 재스캔 아님.
- 실제 원본 TMX 3개, CSV 레이어 76개 직접 읽음. 선택 고유 키 65개, 배치 127건, D01 대표 좌표 직접 일치 50개. 읽기 오류 0개.

## 외형 및 원본 정의
- 무전기: 회색/녹색/목상자형 송수신기와 소형 휴대 무전기 외형을 나눔. 원본 Radio, Walkie Talkie, 그룹명, Facing과 signal 값을 출처별로 보존. CustomName=CustomName 같은 플레이스홀더는 원문 그대로 보존하며 전원 ON/OFF로 단정하지 않음.
- appliances_com_01/28,29,30,36,37,38: 원형 반사판과 지주 등 분할 부품. 동일 원본 GroupName=appliances_com_01_38, Facing=S; 위쪽의 3성분 SpriteGridPos와 아래쪽 2성분 값을 그대로 보존. 세 번째 성분의 의미 및 완성 조립 미확정.
- /44,45,47: 삼각대 장착 카메라형 장비, 원본 Imekagi / HK533p. /54 CeroSec Terminal. /73,75~79 CRT형 Desktop Computer, /84,86 Cinema Projector. 화면색 차이는 시각 정보만 기록.
- /137,140: 둥근 조명 헤드와 브래킷, LightRadius=60 및 streetlight 원문. /143 갈색 수직 지주, Material=Log. /97,121,167은 원본 크롭 재확인 후에도 검은 파편·띠·가는 곡선으로만 보이므로 정체 미확인 유지.
- 조리기기: Grey Oven /4, Antique Oven /17,19, Large Modern Oven /48,49, Coffee X-press /59, Bake-O-Matic Industrial /66, Brown/Metal Dishwasher /74,75,76,77,79. /48과 /49는 원본 Facing=W, SpriteGridPos=0,1 및 0,0. 원문 container와 Material은 실제 물성·엔진 동작을 뜻한다고 단정하지 않음.

## 실제 TMX 범위
| 지도 | 선택 고유 키 | 배치 | 레이어 |
|---|---:|---:|---:|
| 58_0.tmx | 43 | 43 | 2 |
| 59_0.tmx | 22 | 22 | 2 |
| 50_5.tmx | 12 | 62 | 72 |

지도별 중복 키가 있을 수 있어 전체 고유 키는 65개. 인접 배치 증거는 JSON에 보존하되 완성 가구 설치 규칙으로 승격하지 않는다. B/C 장면 및 한 배치 제거 렌더는 미실시.

## 누적
708 + 77 = **785 / 15,967 (4.92%)**, P1 잔여 **15,182**. 이번 77개 중 정체 보류 3개, 나머지 74개 시각적 후보이며 신규 공식 정체 인증 0. 모든 과거 관찰·원장·main·기존 DB는 수정하지 않음. [키별 근거](batch_007_direct_observations.json).
