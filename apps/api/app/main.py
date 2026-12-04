import os
import time
from contextlib import asynccontextmanager
from decimal import Decimal

import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from psycopg.rows import dict_row

VERSION = os.getenv("APP_VERSION", "v1.0.0")
DATABASE_URL = os.environ["DATABASE_URL"]


def connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    for attempt in range(30):
        try:
            with connect() as conn:
                conn.execute("""CREATE TABLE IF NOT EXISTS products (
                    id BIGSERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    price NUMERIC(10,2) NOT NULL CHECK (price >= 0),
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )""")
            break
        except psycopg.OperationalError:
            if attempt == 29:
                raise
            time.sleep(2)
    yield


app = FastAPI(title="Andes Market API", version=VERSION, lifespan=lifespan)


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    price: Decimal = Field(ge=Decimal("0"))


@app.get("/api/health")
def health():
    return {"status": "ok", "version": VERSION}


@app.get("/api/products")
def list_products():
    try:
        with connect() as conn:
            return conn.execute(
                "SELECT id, name, description, price, created_at FROM products ORDER BY id"
            ).fetchall()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


@app.post("/api/products", status_code=201)
def create_product(product: ProductIn):
    try:
        with connect() as conn:
            row = conn.execute(
                "INSERT INTO products (name, description, price) VALUES (%s, %s, %s) "
                "RETURNING id, name, description, price, created_at",
                (product.name, product.description, product.price),
            ).fetchone()
            return row
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
