from __future__ import annotations

import argparse
import os
from typing import Any

from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from crawler_mcp.crawler import BRANCH_CD, CrawlError, HyundaiEventCrawler


def get_hyundai_events(force_refresh: bool = False) -> dict[str, Any]:
    """Return Hyundai Department Store event guidance data grouped by News, Appreciation, and Event."""
    crawler = HyundaiEventCrawler(branch_cd=BRANCH_CD)
    return crawler.get_events(force_refresh=force_refresh)


def create_mcp_server() -> FastMCP:
    server = FastMCP("crawler-mcp")
    server.tool()(get_hyundai_events)
    return server


mcp = create_mcp_server()


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "t", "yes", "y", "on"}


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


async def rest_get_hyundai_events(request: Request) -> JSONResponse:
    force_refresh = _parse_bool(request.query_params.get("force_refresh"))
    return await _rest_hyundai_events_response(force_refresh=force_refresh)


async def rest_post_hyundai_events(request: Request) -> JSONResponse:
    payload: dict[str, Any] = {}
    if request.headers.get("content-length") not in {None, "0"}:
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"error": "Request body must be valid JSON."}, status_code=400)
    force_refresh = _parse_bool(payload.get("force_refresh"))
    return await _rest_hyundai_events_response(force_refresh=force_refresh)


async def _rest_hyundai_events_response(*, force_refresh: bool) -> JSONResponse:
    try:
        crawler = HyundaiEventCrawler(branch_cd=BRANCH_CD)
        data = await run_in_threadpool(crawler.get_events, force_refresh=force_refresh)
    except CrawlError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)
    return JSONResponse(data)


def create_app(mcp_server: FastMCP | None = None) -> Starlette:
    active_mcp = mcp_server or create_mcp_server()
    settings = getattr(active_mcp, "settings", None)
    if settings is not None and getattr(settings, "transport_security", None):
        settings.transport_security.enable_dns_rebinding_protection = False

    mcp_app = active_mcp.streamable_http_app()
    return Starlette(
        routes=[
            Route("/health", health, methods=["GET"]),
            Route("/api/events", rest_get_hyundai_events, methods=["GET"]),
            Route("/api/events", rest_post_hyundai_events, methods=["POST"]),
            *mcp_app.routes,
        ],
        lifespan=mcp_app.router.lifespan_context,
    )


app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser(description="Hyundai event crawler MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http", "http"],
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

    if args.transport in {"http", "streamable-http"}:
        import uvicorn

        uvicorn.run(create_app(), host=args.host, port=args.port)
        return

    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
