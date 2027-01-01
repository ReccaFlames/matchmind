from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import httpx2
import pytest
from pydantic import ValidationError

from matchmind.ingest import Document, Source, fetch_document, ingest, load_sources

PL_TITLE = "Ekstraklasa w piłce nożnej (2025/2026)"
PL_URL = (
    "https://pl.wikipedia.org/wiki/"
    "Ekstraklasa_w_pi%C5%82ce_no%C5%BCnej_(2025/2026)"
)
EN_TITLE = "2025–26 Premier League"
EN_URL = "https://en.wikipedia.org/wiki/2025%E2%80%9326_Premier_League"
LICENCE = "CC BY-SA 4.0"

SOURCE = Source(title=PL_TITLE, url=PL_URL, licence=LICENCE)
PAGE = {"pageid": 5885532, "ns": 0, "title": PL_TITLE, "extract": "Mistrz: Lech."}

SOURCES_YAML = f"""
sources:
  - title: "{PL_TITLE}"
    url: "{PL_URL}"
    licence: "{LICENCE}"
  - title: "{EN_TITLE}"
    url: "{EN_URL}"
    licence: "{LICENCE}"
"""


def page_response(page: dict) -> httpx2.Response:
    return httpx2.Response(200, json={"query": {"pages": [page]}})


def both_pages(request: httpx2.Request) -> httpx2.Response:
    if request.url.host == "pl.wikipedia.org":
        return page_response(PAGE)
    return page_response(
        {"pageid": 77711894, "ns": 0, "title": EN_TITLE, "extract": "Line 1\nLine 2"}
    )


def mock_client(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> httpx2.Client:
    return httpx2.Client(transport=httpx2.MockTransport(handler))


@pytest.fixture
def sources_path(tmp_path: Path) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(SOURCES_YAML, encoding="utf-8")
    return path


def test_repo_sources_file_is_valid() -> None:
    path = Path(__file__).parents[1] / "corpus" / "sources.yaml"

    assert load_sources(path)


def test_rejects_non_wikipedia_url() -> None:
    with pytest.raises(ValidationError):
        Source(title="x", url="https://example.com/wiki/x", licence=LICENCE)


def test_fetches_page_as_document() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return page_response(PAGE)

    with mock_client(handler) as client:
        document = fetch_document(SOURCE, client)

    assert document.id == "pl-5885532"
    assert document.title == PL_TITLE
    assert document.source_url == PL_URL
    assert document.licence == LICENCE
    assert document.fetched_at.utcoffset() == timedelta(0)
    assert document.text == "Mistrz: Lech."

    [request] = requests
    assert request.url.host == "pl.wikipedia.org"
    assert request.url.path == "/w/api.php"
    assert request.url.params["titles"] == "Ekstraklasa_w_piłce_nożnej_(2025/2026)"
    assert request.url.params["explaintext"] == "1"
    assert "github.com/ReccaFlames/matchmind" in request.headers["User-Agent"]


@pytest.mark.parametrize(
    ("page", "message"),
    [
        ({"ns": 0, "title": PL_TITLE, "missing": True}, "Page not found"),
        (PAGE | {"extract": ""}, "Page has no text"),
    ],
)
def test_rejects_page_without_text(page: dict, message: str) -> None:
    with mock_client(lambda _: page_response(page)) as client:
        with pytest.raises(ValueError, match=message):
            fetch_document(SOURCE, client)


def test_rerun_overwrites_file(sources_path: Path, tmp_path: Path) -> None:
    output = tmp_path / "raw" / "documents.jsonl"

    with mock_client(both_pages) as client:
        ingest(client, sources_path, output)
        documents = ingest(client, sources_path, output)

    lines = output.read_text(encoding="utf-8").splitlines()
    assert [Document.model_validate_json(line) for line in lines] == documents
    assert [document.id for document in documents] == ["pl-5885532", "en-77711894"]


def test_failure_keeps_previous_file(sources_path: Path, tmp_path: Path) -> None:
    output = tmp_path / "documents.jsonl"
    output.write_text("previous\n", encoding="utf-8")

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "en.wikipedia.org":
            return httpx2.Response(503)
        return both_pages(request)

    with mock_client(handler) as client:
        with pytest.raises(httpx2.HTTPStatusError):
            ingest(client, sources_path, output)

    assert output.read_text(encoding="utf-8") == "previous\n"
