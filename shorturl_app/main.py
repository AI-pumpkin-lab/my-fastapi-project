import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl

DB_PATH = Path(os.environ.get("DATA_DIR", "data")) / "shorturl.sqlite3"


@contextmanager
def database():
    connection = sqlite3.connect(DB_PATH)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS links (
                short_id TEXT PRIMARY KEY NOT NULL,
                full_url TEXT NOT NULL
            )
        """)
    yield


app = FastAPI(title="Short URL Service", lifespan=lifespan)


class URLInput(BaseModel):
    url: HttpUrl


class LinkInfo(BaseModel):
    short_id: str
    full_url: str


class CreatedLink(LinkInfo):
    short_url: str


def find_url(short_id: str) -> str:
    with database() as connection:
        row = connection.execute(
            "SELECT full_url FROM links WHERE short_id = ?", (short_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return row[0]


@app.post("/shorten", status_code=status.HTTP_201_CREATED)
def shorten_url(data: URLInput, request: Request) -> CreatedLink:
    full_url = str(data.url)
    with database() as connection:
        for _ in range(5):
            short_id = secrets.token_hex(4)
            cursor = connection.execute(
                "INSERT INTO links (short_id, full_url) VALUES (?, ?) "
                "ON CONFLICT(short_id) DO NOTHING",
                (short_id, full_url),
            )
            if cursor.rowcount == 1:
                return CreatedLink(
                    short_id=short_id,
                    full_url=full_url,
                    short_url=str(request.url_for("redirect_to_url", short_id=short_id)),
                )
    raise HTTPException(status_code=503, detail="Could not allocate a short ID")


@app.get("/stats/{short_id}")
def get_link_info(short_id: str) -> LinkInfo:
    return LinkInfo(short_id=short_id, full_url=find_url(short_id))


@app.get("/{short_id}", response_class=RedirectResponse, status_code=307)
def redirect_to_url(short_id: str) -> RedirectResponse:
    return RedirectResponse(find_url(short_id))
