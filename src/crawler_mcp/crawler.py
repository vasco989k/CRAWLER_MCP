from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from bs4 import BeautifulSoup


BASE_URL = "https://www.ehyundai.com"
BRANCH_CD = "B00121000"
LIST_PAGE_PATH = "/newPortal/SN/SN_0101000.do"
CONTENTS_API_PATH = "/newPortal/SN/GetCmsContentsAJX.do"
DETAIL_PAGE_PATH = "/newPortal/SN/SN_0201000.do"
PAGE_SIZE = 100

CATEGORY_MAP = {
    "News": {"type_cd": "01", "site_category": "event", "label": "쇼핑뉴스"},
    "Appreciation": {"type_cd": "02", "site_category": "gift", "label": "사은행사"},
    "Event": {"type_cd": "03", "site_category": "culture", "label": "문화이벤트"},
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
    ),
    "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}


class CrawlError(RuntimeError):
    """Raised when Hyundai event data cannot be collected."""


@dataclass(frozen=True)
class CacheInfo:
    date: str
    path: str
    hit: bool


def default_cache_dir() -> Path:
    return Path(os.environ.get("HYUNDAI_CACHE_DIR", ".cache")).resolve()


def list_page_url(branch_cd: str = BRANCH_CD) -> str:
    return f"{BASE_URL}{LIST_PAGE_PATH}?branchCd={branch_cd}"


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\r", "\n")).strip()


def _dict_label(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if isinstance(value, dict):
        return _clean_text(value.get("label"))
    return _clean_text(value)


def _format_site_datetime(value: str | None) -> str:
    value = _clean_text(value)
    if not value:
        return ""
    try:
        return datetime.strptime(value[:8], "%Y%m%d").date().isoformat()
    except ValueError:
        return value


def _build_period(item: dict[str, Any]) -> str:
    start = _display_date(item, "Start")
    end = _display_date(item, "End")
    if start and end:
        return f"{start} ~ {end}"
    return start or end


def _display_date(item: dict[str, Any], bound: str) -> str:
    code = (item.get(f"expsEvnt{bound}Gbcd") or {}).get("value")
    if code == "02":
        return _clean_text(item.get(f"expsEvnt{bound}Txt"))
    if code == "01":
        return _format_site_datetime(item.get(f"expsEvnt{bound}Dt"))
    return ""


def _extract_mbl_dm_cd(html: str) -> str:
    match = re.search(r"var\s+curtMblDmCd\s*=\s*['\"]([^'\"]+)['\"]", html)
    if not match:
        raise CrawlError("Could not find curtMblDmCd on the Hyundai list page.")
    return match.group(1)


def _parse_detail_text(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one(".store_event_detail_wrap .shoppingInfo") or soup.select_one(
        ".store_event_detail_wrap"
    )
    if root is None:
        return {"detail_text": "", "detail_fields": {}}

    for tag in root.select("script, style, img, .mainImg, .p_productMark"):
        tag.decompose()

    fields: dict[str, str] = {}
    for row in root.select("table.info tr"):
        key_node = row.find("th")
        value_node = row.find("td")
        if not key_node or not value_node:
            continue
        key = _clean_text(key_node.get_text(" ", strip=True))
        value = _clean_text(value_node.get_text(" ", strip=True))
        if key and value:
            fields[key] = value

    title_node = root.select_one(".fixArea h2") or root.select_one("h2")
    title = _clean_text(title_node.get_text(" ", strip=True)) if title_node else ""

    chunks: list[str] = []
    if title:
        chunks.append(title)
    for key, value in fields.items():
        chunks.append(f"{key}: {value}")

    for selector in [".txtArea", ".changeArea p", ".changeArea li"]:
        for node in root.select(selector):
            text = _clean_text(node.get_text(" ", strip=True))
            if text and text not in chunks:
                chunks.append(text)

    return {"detail_text": "\n".join(chunks), "detail_fields": fields}


class HyundaiEventCrawler:
    def __init__(
        self,
        *,
        branch_cd: str = BRANCH_CD,
        cache_dir: Path | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.branch_cd = branch_cd
        self.cache_dir = cache_dir or default_cache_dir()
        self.timeout = timeout

    def get_events(self, *, force_refresh: bool = False) -> dict[str, Any]:
        today = date.today().isoformat()
        cache_path = self._cache_path(today)
        if not force_refresh and cache_path.exists():
            return self._read_cache(cache_path, hit=True)

        payload = self.scrape()
        payload["cache"] = CacheInfo(date=today, path=str(cache_path), hit=False).__dict__
        self._write_cache(cache_path, payload)
        self._delete_old_caches(today)
        return payload

    def scrape(self) -> dict[str, Any]:
        with httpx.Client(
            headers=HEADERS,
            follow_redirects=True,
            timeout=self.timeout,
        ) as client:
            list_html = self._get_text(client, list_page_url(self.branch_cd))
            mbl_dm_cd = _extract_mbl_dm_cd(list_html)

            result: dict[str, Any] = {
                "source": list_page_url(self.branch_cd),
                "branchCd": self.branch_cd,
                "collectedAt": datetime.now().isoformat(timespec="seconds"),
                "News": [],
                "Appreciation": [],
                "Event": [],
            }
            for key, meta in CATEGORY_MAP.items():
                result[key] = self._collect_category(
                    client=client,
                    mbl_dm_cd=mbl_dm_cd,
                    output_key=key,
                    type_cd=meta["type_cd"],
                    site_category=meta["site_category"],
                    label=meta["label"],
                )
            return result

    def _collect_category(
        self,
        *,
        client: httpx.Client,
        mbl_dm_cd: str,
        output_key: str,
        type_cd: str,
        site_category: str,
        label: str,
    ) -> list[dict[str, Any]]:
        items = self._fetch_category_items(client, mbl_dm_cd, type_cd)
        normalized: list[dict[str, Any]] = []
        for item in items:
            event_id = _clean_text(item.get("evntCrdCd"))
            detail_url = self._detail_url(event_id, site_category)
            detail = self._fetch_detail(client, detail_url)
            normalized.append(
                {
                    "id": event_id,
                    "category": output_key,
                    "categoryName": label,
                    "title": _clean_text(item.get("evntCrdNm")),
                    "period": _build_period(item),
                    "startDate": _format_site_datetime(item.get("evntStrtDt")),
                    "endDate": _format_site_datetime(item.get("evntEndDt")),
                    "floor": _dict_label(item, "evntFlrCd"),
                    "place": _clean_text(item.get("evntPlceNm")) or _dict_label(item, "evntPlceCd"),
                    "detailFields": detail["detail_fields"],
                    "detailText": detail["detail_text"],
                    "detailUrl": detail_url,
                }
            )
        return normalized

    def _fetch_category_items(
        self,
        client: httpx.Client,
        mbl_dm_cd: str,
        type_cd: str,
    ) -> list[dict[str, Any]]:
        param = (
            f"mblDmCd={mbl_dm_cd}&evntCrdTypeCd={type_cd}"
            f"&pageSize={PAGE_SIZE}&page=1"
        )
        query = urlencode({"apiID": "ifAppHdcms012", "param": param})
        url = f"{BASE_URL}{CONTENTS_API_PATH}?{query}"
        response = client.get(url, headers={"Referer": list_page_url(self.branch_cd)})
        response.raise_for_status()
        data = json.loads(response.content.decode("utf-8"))
        result = data.get("result") or {}
        if result.get("result") != "200":
            raise CrawlError(f"Hyundai API returned an error for type {type_cd}: {result}")
        items = result.get("items") or []
        if not isinstance(items, list):
            raise CrawlError(f"Hyundai API returned invalid items for type {type_cd}.")
        return items

    def _fetch_detail(self, client: httpx.Client, detail_url: str) -> dict[str, Any]:
        try:
            html = self._get_text(client, detail_url)
        except httpx.HTTPError:
            return {"detail_text": "", "detail_fields": {}}
        return _parse_detail_text(html)

    def _get_text(self, client: httpx.Client, url: str) -> str:
        response = client.get(url)
        response.raise_for_status()
        return response.content.decode("utf-8", errors="replace")

    def _detail_url(self, event_id: str, site_category: str) -> str:
        query = urlencode(
            {
                "evntCrdCd": event_id,
                "category": site_category,
                "page": "1",
                "branchCd": self.branch_cd,
            }
        )
        return f"{BASE_URL}{DETAIL_PAGE_PATH}?{query}"

    def _cache_path(self, today: str) -> Path:
        return self.cache_dir / f"hyundai_events_{today}.json"

    def _read_cache(self, path: Path, *, hit: bool) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
        payload["cache"] = CacheInfo(
            date=path.stem.replace("hyundai_events_", ""),
            path=str(path),
            hit=hit,
        ).__dict__
        return payload

    def _write_cache(self, path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)

    def _delete_old_caches(self, today: str) -> None:
        if not self.cache_dir.exists():
            return
        keep = f"hyundai_events_{today}.json"
        for path in self.cache_dir.glob("hyundai_events_*.json"):
            if path.name != keep:
                path.unlink(missing_ok=True)
