"""Build corpus/raw/documents.jsonl from corpus/sources.yaml.

Run from the repo root: uv run python -m matchmind.ingest
"""

from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx2
import yaml
from pydantic import AwareDatetime, BaseModel, Field

SOURCES_PATH = Path("corpus/sources.yaml")
DOCUMENTS_PATH = Path("corpus/raw/documents.jsonl")

# Wikimedia asks clients to identify themselves and give a way to reach them.
USER_AGENT = "matchmind/0.1 (https://github.com/ReccaFlames/matchmind)"


class Source(BaseModel):
    title: str
    url: str = Field(pattern=r"^https://[a-z-]+\.wikipedia\.org/wiki/.+$")
    licence: str


class Document(BaseModel):
    """One line of documents.jsonl, the format the retrieval layer reads."""

    id: str = Field(
        description=(
            "Wikipedia language and page ID, e.g. 'pl-5885532'. "
            "Stays the same if the page is renamed."
        )
    )
    title: str
    source_url: str
    licence: str
    fetched_at: AwareDatetime
    text: str = Field(min_length=1)


class _SourcesFile(BaseModel):
    sources: list[Source] = Field(min_length=1)


class _Page(BaseModel):
    title: str
    pageid: int | None = None  # absent if the page doesn't exist
    extract: str = ""


class _Query(BaseModel):
    pages: list[_Page] = Field(min_length=1)


class _ExtractResponse(BaseModel):
    query: _Query


def load_sources(path: Path = SOURCES_PATH) -> list[Source]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return _SourcesFile.model_validate(data).sources


def fetch_document(source: Source, client: httpx2.Client) -> Document:
    """Fetch one page as plain text. Raises if it is missing or has no text."""
    url = urlsplit(source.url)
    response = client.get(
        f"https://{url.netloc}/w/api.php",
        params={
            "action": "query",
            "prop": "extracts",
            "explaintext": "1",
            "redirects": "1",
            "format": "json",
            "formatversion": "2",
            # From the URL, not source.title, so text and source_url always match.
            "titles": unquote(url.path.removeprefix("/wiki/")),
        },
        headers={"User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    page = _ExtractResponse.model_validate_json(response.content).query.pages[0]
    if page.pageid is None:
        raise ValueError(f"Page not found: {source.url}")
    if not page.extract.strip():
        raise ValueError(f"Page has no text: {source.url}")

    language = url.netloc.split(".")[0]
    return Document(
        id=f"{language}-{page.pageid}",
        title=page.title,
        source_url=source.url,
        licence=source.licence,
        fetched_at=datetime.now(UTC),
        text=page.extract,
    )


def write_documents(documents: list[Document], path: Path = DOCUMENTS_PATH) -> None:
    """Replace the whole file, so re-running never duplicates documents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{document.model_dump_json()}\n" for document in documents]
    path.write_text("".join(lines), encoding="utf-8")


def ingest(
    client: httpx2.Client,
    sources_path: Path = SOURCES_PATH,
    documents_path: Path = DOCUMENTS_PATH,
) -> list[Document]:
    # Fetch everything before writing: a failure leaves the previous file intact.
    sources = load_sources(sources_path)
    documents = [fetch_document(source, client) for source in sources]
    write_documents(documents, documents_path)
    return documents


def main() -> None:
    with httpx2.Client(timeout=30.0) as client:
        documents = ingest(client)
    for document in documents:
        print(f"{document.id}  {len(document.text):>6} chars  {document.title}")
    print(f"Wrote {len(documents)} documents to {DOCUMENTS_PATH}")


if __name__ == "__main__":
    main()
