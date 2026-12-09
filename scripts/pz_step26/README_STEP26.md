# 좀보이드 백과사전 V3.1 · 2-6 기존 이미지 연결

## Windows에서 열기

1. `PZ_Encyclopedia_V3_1_Step26_Overlay.zip`을 새 폴더에 풉니다. `app.py`와 `data/encyclopedia.sqlite`가 같은 백과사전 폴더 아래에 있어야 합니다.
2. `PZ_Encyclopedia_V3_1_Step26_Visual_Evidence.zip`을 같은 폴더에 풉니다. 원본 아틀라스 ZIP을 가지고 있다면 같은 위치에 풉니다. 아틀라스 ZIP 없이 설치할 때는 해당 폴더에서 `python install_step26_atlases.py`를 실행합니다. 설치기는 기존 GitHub 원본 커밋에서 PNG를 받아 SHA-256을 검사합니다. 최종 위치는 `assets/step26/atlas/`와 `assets/step26/visual/`입니다.
3. Windows에서 `시작.bat`을 실행합니다. Python 3.10 이상에서 `python app.py`로도 열 수 있습니다.
4. 타일이나 가구를 검색하면 상세 화면의 이미지 패널에 원본 셀과 기존 이미지가 표시됩니다. 왼쪽의 **기존 시각 연구 자료**에서 접촉 시트, 방향·조립 비교, 맵 장면과 경고 자료를 찾아볼 수 있습니다.

로컬과 개인 자료 설치용입니다. 아틀라스 ZIP을 검사하며 설치하려면 `python install_step26_atlases.py --source-zip PZ_Encyclopedia_V3_1_Step26_Image_Assets.zip`를 사용합니다. 설치 확인 명령은 `python install_step26_atlases.py --verify-only`입니다. 설치 후 열람에는 인터넷 연결과 Pillow가 필요하지 않습니다. 위키 이미지 URL은 출처 레코드에 남아 있으며 로컬 패키지에 내려받은 것으로 집계하지 않습니다.

## 수록 기준

- v259 원장과 정확한 경로를 사용하고, 고정 Git 원본 blob과 PNG 해상도·알파·셀 좌표를 검사합니다. 확보한 파일에는 SHA-256도 기록합니다. Drive 동명 파일은 각각 확인합니다.
- 투명한 원본 셀은 픽셀이 투명하다는 뜻으로 표시합니다. v259의 Local ID 미확정 696셀, 원본 셀 미연결 타일 14,382개, 원본 타일 미연결 가구 11개는 원장을 유지합니다.
- 원장에는 128×256 이외 셀 크기가 적용된 아틀라스가 35개입니다. 33개는 대형 계열이고 2개는 루트의 64×128 셀 아틀라스입니다.
- 가구 이미지에 위키 직접 참조, 원본 정의 그룹, 간접 그룹 확장을 각각 표시합니다. 기존 조립·방향·맵 이미지는 연구의 출처와 판정 범위를 유지합니다. 전체 접촉 시트 참조는 시트에 실린 범위로 표시합니다.
- 파일은 확보했지만 항목과 대응하는 근거가 부족한 자료는 자료 목록에서 열 수 있습니다. 파일 미확보 및 항목 미연결 원장과 SHA-256 목록은 `STEP_2_6_*.json` 또는 `*.jsonl`에 있습니다.

## 다시 만들기

GitHub 작업 브랜치의 `scripts/pz_step26/`에 아래 도구가 있습니다. 개인 작업 공간에 Python 3.10 이상과 Pillow를 설치합니다. `browser_step26.py`를 실행하려면 Playwright와 Chromium도 필요합니다.

- 2-5 Overlay ZIP을 `step25/`에 풉니다. v259와 v39 원본 ZIP에서 각각 SQLite를 풉니다.
- `tiles-tree.json`에는 v259 고정 트리 `4b24399011335591bd3e9c5a5efa825441e5f678`의 GitHub Git Trees API 응답을 저장합니다. `python fetch_repository_atlases.py tiles-tree.json git-originals`로 기존 저장소에서 PNG를 받을 수 있습니다.
- Drive 원본을 쓸 때는 `--atlas-root`와 `--drive-inventory`를 사용합니다. 원장은 `path`, `id`, `url`, `size`를 포함합니다. Drive 폴더 직속 PNG 경로는 `root/`를 붙입니다. 동일 경로에 파일이 여러 개면 원본 폴더의 상위에 `duplicates/<Drive 파일 ID>.png`로 개별 저장합니다.
- 기존 시각 자료를 포함하려면, v31 체크포인트를 `visual/v31/`에, v39 후속 자료 ZIP 4개를 `visual/<각 ZIP의 이름>/`에, GitHub 시각 자료를 `visual/git/<GitHub 원본 경로>/`에 풉니다. v39 커밋의 `analysis`와 v259 커밋의 `review` 전체 서브트리 JSON을 받아 다음 명령을 실행합니다.

```text
python prepare_visual_plan.py --visual-root visual --analysis-tree analysis-tree.json --review-tree review-tree.json --v39 B42_FURNITURE_V39.sqlite
python link_images.py --base step25 --v259 PZ_v259_all_png_tile_definitions.sqlite --v39 B42_FURNITURE_V39.sqlite --tiles-tree tiles-tree.json --atlas-root git-originals --git-atlases git-originals --visual-plan visual/plan.json --framework PZ_Encyclopedia_V3_1_Framework --output step26 --assets private-assets
python patch_viewer.py step26
python validate_images.py --base step25 --output step26 --assets private-assets --v259 PZ_v259_all_png_tile_definitions.sqlite --tiles-tree tiles-tree.json
```

`private-assets/assets`를 새 백과사전의 `step26/` 아래에 배치합니다. GitHub Actions는 공개 저장소에 이미 있는 입력으로 원본 아틀라스·가구 스프라이트 연결과 SQLite 보존을 점검하고, 보고서 JSON만 업로드합니다. 개인 시각 자료 패키지와 실제 브라우저 시험은 별도 결과에 기록합니다.
