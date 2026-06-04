from crawler_mcp.crawler import _build_period, _clean_text, _format_site_datetime, _parse_detail_text


def test_clean_text_compacts_whitespace() -> None:
    assert _clean_text(" [POP-UP]\r\n  브랜드  ") == "[POP-UP] 브랜드"


def test_format_site_datetime() -> None:
    assert _format_site_datetime("20260605000000") == "2026-06-05"
    assert _format_site_datetime("") == ""


def test_build_period_uses_display_dates() -> None:
    item = {
        "expsEvntYn": {"value": "Y"},
        "expsEvntStartGbcd": {"value": "01"},
        "expsEvntStartDt": "20260605000000",
        "expsEvntEndGbcd": {"value": "02"},
        "expsEvntEndTxt": "소진 시",
    }
    assert _build_period(item) == "2026-06-05 ~ 소진 시"


def test_parse_detail_text_removes_images() -> None:
    html = """
    <div class="store_event_detail_wrap">
      <section class="shoppingInfo">
        <div class="mainImg"><img src="x.jpg" alt="이미지 설명"><span>이미지 사진</span></div>
        <section class="fixArea"><h2>제목<br>두번째 줄</h2></section>
        <section class="changeArea">
          <table class="info"><tr><th scope="row">장소</th><td>4층</td></tr></table>
          <p>추가 안내</p>
        </section>
      </section>
    </div>
    """
    parsed = _parse_detail_text(html)
    assert parsed["detail_fields"] == {"장소": "4층"}
    assert "이미지 설명" not in parsed["detail_text"]
    assert "제목 두번째 줄" in parsed["detail_text"]
    assert "장소: 4층" in parsed["detail_text"]
