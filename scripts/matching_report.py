from __future__ import annotations

import argparse
import json
from typing import Any
from urllib.parse import urlencode

import httpx

from crawler_mcp.crawler import (
    BASE_URL,
    CATEGORY_MAP,
    CONTENTS_API_PATH,
    HEADERS,
    PAGE_SIZE,
    HyundaiEventCrawler,
    _build_period,
    _clean_text,
    _dict_label,
    _extract_mbl_dm_cd,
    _format_site_datetime,
    list_page_url,
)


def _homepage_category_items(client: httpx.Client, mbl_dm_cd: str, type_cd: str) -> list[dict[str, Any]]:
    param = f"mblDmCd={mbl_dm_cd}&evntCrdTypeCd={type_cd}&pageSize={PAGE_SIZE}&page=1"
    url = f"{BASE_URL}{CONTENTS_API_PATH}?{urlencode({'apiID': 'ifAppHdcms012', 'param': param})}"
    response = client.get(url, headers={"Referer": list_page_url()})
    response.raise_for_status()
    payload = json.loads(response.content.decode("utf-8"))
    return payload["result"].get("items") or []


def _normalize_homepage_item(item: dict[str, Any]) -> dict[str, str]:
    return {
        "id": _clean_text(item.get("evntCrdCd")),
        "title": _clean_text(item.get("evntCrdNm")),
        "period": _build_period(item),
        "startDate": _format_site_datetime(item.get("evntStrtDt")),
        "endDate": _format_site_datetime(item.get("evntEndDt")),
        "floor": _dict_label(item, "evntFlrCd"),
        "place": _clean_text(item.get("evntPlceNm")) or _dict_label(item, "evntPlceCd"),
    }


def build_report(*, force_refresh: bool) -> dict[str, Any]:
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=30.0) as client:
        html = client.get(list_page_url()).text
        mbl_dm_cd = _extract_mbl_dm_cd(html)
        homepage = {
            key: [
                _normalize_homepage_item(item)
                for item in _homepage_category_items(client, mbl_dm_cd, meta["type_cd"])
            ]
            for key, meta in CATEGORY_MAP.items()
        }

    crawler_result = HyundaiEventCrawler(timeout=30).get_events(force_refresh=force_refresh)

    categories: dict[str, Any] = {}
    for key in CATEGORY_MAP:
        homepage_items = homepage[key]
        crawler_items = crawler_result[key]
        homepage_by_id = {item["id"]: item for item in homepage_items}
        crawler_by_id = {item["id"]: item for item in crawler_items}
        common_ids = sorted(set(homepage_by_id) & set(crawler_by_id))
        field_mismatches: list[dict[str, str]] = []
        for event_id in common_ids:
            expected = homepage_by_id[event_id]
            actual = crawler_by_id[event_id]
            for field in ["title", "period", "startDate", "endDate", "floor", "place"]:
                if expected.get(field, "") != _clean_text(actual.get(field)):
                    field_mismatches.append(
                        {
                            "id": event_id,
                            "field": field,
                            "homepage": expected.get(field, ""),
                            "crawler": _clean_text(actual.get(field)),
                        }
                    )

        categories[key] = {
            "homepage_count": len(homepage_items),
            "crawler_count": len(crawler_items),
            "missing_in_crawler": sorted(set(homepage_by_id) - set(crawler_by_id)),
            "extra_in_crawler": sorted(set(crawler_by_id) - set(homepage_by_id)),
            "field_mismatches": field_mismatches,
            "matched": (
                len(homepage_items) == len(crawler_items)
                and not field_mismatches
                and set(homepage_by_id) == set(crawler_by_id)
            ),
        }

    return {
        "source": list_page_url(),
        "cache": crawler_result.get("cache"),
        "categories": categories,
        "matched": all(category["matched"] for category in categories.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Hyundai homepage API data with crawler output.")
    parser.add_argument("--force-refresh", action="store_true", help="Ignore today's crawler cache.")
    args = parser.parse_args()
    print(json.dumps(build_report(force_refresh=args.force_refresh), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
