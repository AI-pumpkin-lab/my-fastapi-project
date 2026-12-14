import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response, status
from pydantic import BaseModel, Field

DB_PATH = Path(os.environ.get("DATA_DIR", "data")) / "todo.sqlite3"


@contextmanager
def database():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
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
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed INTEGER NOT NULL DEFAULT 0
            )
        """)
    yield


app = FastAPI(title="ToDo Service", lifespan=lifespan)


class ItemInput(BaseModel):
    title: str = Field(min_length=1)
    description: str | None = None
    completed: bool = False


class Item(ItemInput):
    id: int


def find_item(connection: sqlite3.Connection, item_id: int) -> Item:
    row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return Item.model_validate(dict(row))


@app.post("/items", status_code=status.HTTP_201_CREATED)
def create_item(item: ItemInput) -> Item:
    with database() as connection:
        cursor = connection.execute(
            "INSERT INTO items (title, description, completed) VALUES (?, ?, ?)",
            (item.title, item.description, item.completed),
        )
        return find_item(connection, cursor.lastrowid)


@app.get("/items")
def list_items() -> list[Item]:
    with database() as connection:
        rows = connection.execute("SELECT * FROM items ORDER BY id").fetchall()
        return [Item.model_validate(dict(row)) for row in rows]


@app.get("/items/{item_id}")
def get_item(item_id: int) -> Item:
    with database() as connection:
        return find_item(connection, item_id)


@app.put("/items/{item_id}")
def update_item(item_id: int, item: ItemInput) -> Item:
    with database() as connection:
        connection.execute(
            "UPDATE items SET title = ?, description = ?, completed = ? WHERE id = ?",
            (item.title, item.description, item.completed, item_id),
        )
        return find_item(connection, item_id)


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int) -> Response:
    with database() as connection:
        cursor = connection.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
