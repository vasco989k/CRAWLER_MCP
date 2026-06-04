from __future__ import annotations

import argparse
import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from crawler_mcp.crawler import BRANCH_CD, HyundaiEventCrawler


mcp = FastMCP("crawler-mcp")


@mcp.tool()
def get_hyundai_events(force_refresh: bool = False) -> dict[str, Any]:
    """Return Hyundai Department Store event guidance data grouped by News, Appreciation, and Event."""
    crawler = HyundaiEventCrawler(branch_cd=BRANCH_CD)
    return crawler.get_events(force_refresh=force_refresh)


def main() -> None:
    parser = argparse.ArgumentParser(description="Hyundai event crawler MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default=os.environ.get("MCP_TRANSPORT", "stdio"),
    )
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()

    settings = getattr(mcp, "settings", None)
    if settings is not None:
        settings.host = args.host
        settings.port = args.port
        if args.transport != "stdio" and getattr(settings, "transport_security", None):
            settings.transport_security.enable_dns_rebinding_protection = False

    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
