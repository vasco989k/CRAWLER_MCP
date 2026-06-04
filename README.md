# Crawler MCP

Python 기반 MCP 서버입니다. 현대백화점 압구정본점 행사안내 페이지에서 `쇼핑뉴스`, `사은행사`, `문화이벤트` 항목을 수집하고, 이미지 URL/이미지 자체는 제외한 텍스트 정보만 JSON으로 제공합니다.

GitHub 저장소:

```text
https://github.com/vasco989k/CRAWLER_MCP
```

대상 URL:

```text
https://www.ehyundai.com/newPortal/SN/SN_0101000.do?branchCd=B00121000
```

## 수집 결과

MCP 도구 `get_hyundai_events`는 아래 키로 데이터를 반환합니다.

```json
{
  "News": [],
  "Appreciation": [],
  "Event": []
}
```

각 아이템은 `id`, `categoryName`, `title`, `period`, `startDate`, `endDate`, `floor`, `place`, `detailFields`, `detailText`, `detailUrl`을 포함합니다. 이미지 경로(`imgPath`, `imgPath2`)는 결과에 포함하지 않습니다.

## 캐시 정책

요청 시마다 크롤링하지 않습니다.

- 당일 캐시 파일이 있으면 즉시 반환합니다.
- 당일 캐시 파일이 없으면 새로 수집한 뒤 `.cache/hyundai_events_YYYY-MM-DD.json`에 저장하고 반환합니다.
- 새 당일 캐시를 만들 때 이전 날짜 캐시는 삭제합니다.
- Render 배포에서는 `HYUNDAI_CACHE_DIR=/tmp/crawler-mcp-cache`를 사용합니다. Render의 파일시스템은 영구 저장소가 아니므로 “당일 결과만 있으면 됨” 요구와 맞습니다.

## 로컬 실행

```bash
py -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
python -m crawler_mcp.server
```

기본 실행은 MCP 표준 입출력(`stdio`) 모드입니다.

HTTP 기반 MCP 서버로 실행하려면:

```bash
python -m crawler_mcp.server --transport streamable-http --host 0.0.0.0 --port 8000
```

MCP와 REST API를 함께 실행하려면 `http` 또는 `streamable-http` transport를 사용합니다.

```bash
python -m crawler_mcp.server --transport http --host 0.0.0.0 --port 8000
```

## MCP 도구

### `get_hyundai_events`

인자:

- `force_refresh`: `true`이면 당일 캐시가 있어도 다시 수집합니다. 기본값은 `false`입니다.

반환:

- `News`: 쇼핑뉴스 목록
- `Appreciation`: 사은행사 목록
- `Event`: 문화이벤트 목록
- `cache`: 캐시 날짜, 경로, 캐시 히트 여부
- `source`, `branchCd`, `collectedAt`

## REST API

`--transport http` 또는 `--transport streamable-http`로 실행하면 기존 MCP 엔드포인트 `/mcp`와 함께 REST 엔드포인트도 사용할 수 있습니다.

### `GET /api/events`

```bash
curl -X GET "http://127.0.0.1:8000/api/events?force_refresh=false" \
  -H "Accept: application/json"
```

### `POST /api/events`

```bash
curl -X POST "http://127.0.0.1:8000/api/events" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -d '{
    "force_refresh": false
  }'
```

### `GET /health`

```bash
curl -X GET "http://127.0.0.1:8000/health" \
  -H "Accept: application/json"
```

## Render 배포

`render.yaml`을 포함했습니다.

원클릭 배포:

```text
https://render.com/deploy?repo=https://github.com/vasco989k/CRAWLER_MCP
```

수동 배포:

1. Render에서 `New +` → `Blueprint`를 선택합니다.
2. GitHub 저장소 `vasco989k/CRAWLER_MCP`를 연결합니다.
3. Render가 `render.yaml`을 읽어 빌드/시작 명령을 자동 구성합니다.

시작 명령:

```bash
python -m crawler_mcp.server --transport http --host 0.0.0.0 --port $PORT
```

## 테스트

```bash
pip install -e ".[dev]"
pytest
```

홈페이지가 호출하는 원본 행사 API와 MCP 크롤링 결과를 비교하려면:

```bash
python scripts/matching_report.py --force-refresh
```

비교 항목은 카테고리별 건수, 아이템 ID, 제목, 기간, 시작일, 종료일, 층, 장소입니다.
