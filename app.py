# Minimal MVP web app.
#
# One page: submit a twitter handle, get back whatever Findings
# pipeline.run() produced, plus a debug log of what each scraper/analyzer
# actually did. No auth, no database, no job queue yet -- each request runs
# the pipeline synchronously and renders the result. See SYSTEM_DESIGN.md for
# where this goes once it's past MVP.
#
# The debug log below is captured *after the run completes*, not streamed
# live -- true real-time streaming would need an async job + SSE/websocket,
# which is more than this MVP needs yet.

import logging

from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

import pipeline

load_dotenv()

app = FastAPI(title="Satella")
templates = Jinja2Templates(directory="templates")


class _ListLogHandler(logging.Handler):
    """Captures formatted log records into a plain list for the duration of
    one request, so they can be rendered in the response instead of only
    going to stdout."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[str] = []
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(self.format(record))


def _run_pipeline_with_debug_log(
    handle: str,
    gelbooru_tag: str | None = None,
    pixiv_id: str | None = None,
    pixiv_username: str | None = None,
    etsy_shop: str | None = None,
) -> tuple[object, list[str]]:
    """Runs pipeline.run() while capturing every log record it (and the
    scrapers/analyzers it calls) emits.

    Not thread-safe for concurrent requests -- fine for local MVP use where
    one person is testing one handle at a time. Attaching to the root logger
    means anything logged anywhere during the run gets captured, without
    needing every module to be wired into a shared logger by hand.
    """
    handler = _ListLogHandler()
    root_logger = logging.getLogger()
    previous_level = root_logger.level
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.DEBUG)

    try:
        dossier = pipeline.run(
            twitter_handle=handle,
            gelbooru_tag=gelbooru_tag,
            pixiv_id=pixiv_id,
            pixiv_username=pixiv_username,
            etsy_shop=etsy_shop,
        )
    finally:
        root_logger.removeHandler(handler)
        root_logger.setLevel(previous_level)

    return dossier, handler.records


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "index.html", {
            "handle": None,
            "gelbooru_tag": None,
            "pixiv_id": None,
            "pixiv_username": None,
            "etsy_shop": None,
            "dossier": None,
            "error": None,
            "debug_log": None
        }
    )


@app.post("/analyze", response_class=HTMLResponse)
def analyze(
    request: Request,
    handle: str = Form(...),
    gelbooru_tag: str = Form(None),
    pixiv_id: str = Form(None),
    pixiv_username: str = Form(None),
    etsy_shop: str = Form(None),
) -> HTMLResponse:
    cleaned_handle = handle.strip().lstrip("@")
    error = None
    dossier = None
    debug_log: list[str] = []

    if not cleaned_handle:
        error = "Enter a twitter handle first."
    else:
        try:
            dossier, debug_log = _run_pipeline_with_debug_log(
                cleaned_handle,
                gelbooru_tag=gelbooru_tag or None,
                pixiv_id=pixiv_id or None,
                pixiv_username=pixiv_username or None,
                etsy_shop=etsy_shop or None,
            )
        except Exception as exc:  # pipeline scrapers already fail soft; this is a last resort
            error = f"Something went wrong while looking that handle up: {exc}"

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "handle": cleaned_handle,
            "gelbooru_tag": gelbooru_tag,
            "pixiv_id": pixiv_id,
            "pixiv_username": pixiv_username,
            "etsy_shop": etsy_shop,
            "dossier": dossier,
            "error": error,
            "debug_log": debug_log,
        },
    )
