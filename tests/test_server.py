import asyncio
import base64
import json
import os
from contextlib import nullcontext
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import asyncpg
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from gpt_client import main as cli
from gpt_processing_server import main as server

SCHEMA = (Path(__file__).resolve().parents[1] / "sql" / "init.sql").read_text()
CAPTURE_TIME = "2026-06-29T13:40:19.123456-07:00"
ANSWER = '茶几上，书的右边。\n"Right next to the book."'


@pytest.fixture(scope="module")
def database_url():
    admin_url = os.environ.get("TEST_DATABASE_URL", server.DEFAULT_DATABASE_URL)
    db_name = f"fmg_test_{uuid4().hex}"
    test_url = urlsplit(admin_url)._replace(path=f"/{db_name}").geturl()

    async def create_database():
        conn = await asyncpg.connect(admin_url)
        try:
            await conn.execute(f"CREATE DATABASE {db_name}")
        finally:
            await conn.close()

    async def drop_database():
        conn = await asyncpg.connect(admin_url)
        try:
            await conn.execute(f"DROP DATABASE {db_name}")
        finally:
            await conn.close()

    asyncio.run(create_database())
    try:
        yield test_url
    finally:
        asyncio.run(drop_database())


@pytest.fixture
def client(database_url, monkeypatch, tmp_path):
    async def initialize():
        conn = await asyncpg.connect(database_url)
        try:
            await conn.execute("DROP TABLE IF EXISTS image_data CASCADE")
            await conn.execute(SCHEMA)
        finally:
            await conn.close()

    asyncio.run(initialize())
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr(server, "PHOTOS_DIR", tmp_path / "photos")
    monkeypatch.setattr(server, "load_encoder", lambda name: None)

    def fake_embed(model, value):
        if model == server.TEXT_MODEL:
            return [1.0] + [0.0] * 511
        red, green, blue = value.getpixel((0, 0))
        return [red / 255, green / 255, blue / 255] + [0.0] * 509

    monkeypatch.setattr(server, "embed", fake_embed)
    with TestClient(server.app) as test_client:
        yield test_client


def photo_bytes(color, format="PNG"):
    buffer = BytesIO()
    Image.new("RGB", (16, 16), color).save(buffer, format)
    return buffer.getvalue()


def upload(client, content, filename="photo.png", timestamp=CAPTURE_TIME, location="living room"):
    return client.post(
        "/api/upload",
        files={"file": (filename, content)},
        data={"location": location, "timestamp": timestamp},
    )


def test_upload_indexes_photo_and_keeps_capture_time(client):
    response = upload(client, photo_bytes("red"))
    assert response.status_code == 200
    image_id = response.json()["image_id"]
    assert (server.PHOTOS_DIR / response.json()["filename"]).is_file()
    vector_response = client.get(f"/api/image_vector/{image_id}")
    assert vector_response.status_code == 200
    assert vector_response.json()["vector"] == [1.0] + [0.0] * 511

    async def read_row():
        return await server.app.state.db_pool.fetchrow(
            "SELECT timestamp, utc_offset_seconds, created_at, status FROM image_data WHERE image_id = $1",
            image_id,
        )

    row = client.portal.call(read_row)
    expected = datetime.fromisoformat(CAPTURE_TIME)
    assert row["timestamp"] == expected.astimezone(timezone.utc)
    assert row["utc_offset_seconds"] == -7 * 3600
    assert row["created_at"] != row["timestamp"]
    assert row["status"] == "completed"
    assert client.get(f"/api/image_vector/{uuid4()}").status_code == 404


def test_client_supplied_names_cannot_choose_paths_or_overwrite(client):
    outside = server.PHOTOS_DIR.parent / "outside.png"
    first = photo_bytes("red")
    second = photo_bytes("blue")
    files = [
        upload(client, first, "../outside.png"),
        upload(client, first, "same.png"),
        upload(client, second, "same.png"),
    ]
    assert all(response.status_code == 200 for response in files)
    names = [response.json()["filename"] for response in files]
    assert len(set(names)) == 3
    assert not outside.exists()
    assert sorted(path.name for path in server.PHOTOS_DIR.iterdir()) == sorted(names)
    assert (server.PHOTOS_DIR / names[1]).read_bytes() == first
    assert (server.PHOTOS_DIR / names[2]).read_bytes() == second


def test_invalid_timestamp_and_image_do_not_leave_files(client):
    assert upload(client, photo_bytes("red"), timestamp="2026-ish").status_code == 400
    assert upload(client, b"not an image").status_code == 400
    assert not server.PHOTOS_DIR.exists()


def test_ask_and_count_send_only_the_selected_photos(client, monkeypatch, capsys):
    photos = [
        (photo_bytes("blue"), "study", CAPTURE_TIME),
        (photo_bytes("red", format="WEBP"), "living room", CAPTURE_TIME),
        (photo_bytes((245, 0, 0)), "kitchen", "2026-06-29T08:12:00-07:00"),
    ]
    for content, location, timestamp in photos:
        assert upload(client, content, location=location, timestamp=timestamp).status_code == 200
    forwarded = []

    class ModelResponse:
        status = 200

        def __init__(self):
            self.content = self
            self.released = False

        async def iter_any(self):
            event = {"choices": [{"delta": {"content": ANSWER}}]}
            blob = f"data: {json.dumps(event)}\r\n\r\ndata: [DONE]\r\n\r\n".encode()
            yield blob[:19]
            yield blob[19:]

        def release(self):
            self.released = True

    async def post_model(url, *, headers, json):
        forwarded.append((url, headers, json))
        return ModelResponse()

    def post_app(url, *, json, stream, timeout):
        assert url == cli.API_URL
        with client.stream("POST", "/api/ask", json=json) as response:
            body = response.read()

        class CliResponse:
            headers = response.headers

            def raise_for_status(self):
                response.raise_for_status()

            def iter_lines(self):
                yield from body.splitlines()

        return nullcontext(CliResponse())

    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8943/v1/")
    monkeypatch.setenv("OPENAI_MODEL", "test-vision")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(server.app.state.vision_session, "post", post_model)
    monkeypatch.setattr(cli.requests, "post", post_app)

    cli.main("我的红杯子在哪里？", 1)
    assert capsys.readouterr().out == ANSWER + "\n"
    assert len(forwarded) == 1
    url, headers, payload = forwarded[0]
    assert url == "http://127.0.0.1:8943/v1/chat/completions"
    assert headers == {}
    assert payload["model"] == "test-vision"
    parts = payload["messages"][0]["content"]
    images = [part["image_url"]["url"] for part in parts if part["type"] == "image_url"]
    assert images == ["data:image/webp;base64," + base64.b64encode(photos[1][0]).decode()]
    texts = [part["text"] for part in parts if part["type"] == "text"]
    assert f"Capture time: {CAPTURE_TIME}\nLocation: living room" in texts
    assert texts[-1] == "我的红杯子在哪里？"

    cli.main("Where is my red mug?", 2)
    assert capsys.readouterr().out == ANSWER + "\n"
    parts = forwarded[1][2]["messages"][0]["content"]
    images = [part["image_url"]["url"] for part in parts if part["type"] == "image_url"]
    assert images == [
        "data:image/png;base64," + base64.b64encode(photos[2][0]).decode(),
        "data:image/webp;base64," + base64.b64encode(photos[1][0]).decode(),
    ]


def test_no_photos_returns_without_calling_model(client, monkeypatch):
    async def unexpected_request(*args, **kwargs):
        pytest.fail("The vision model should not be called")

    monkeypatch.setattr(server.app.state.vision_session, "post", unexpected_request)
    response = client.post("/api/ask", json={"question": "Where is my red mug?"})
    assert response.json() == {"message": "No relevant photos found"}


def test_upgrades_existing_partition_without_losing_photo(database_url):
    async def upgrade():
        conn = await asyncpg.connect(database_url)
        try:
            await conn.execute("""
                CREATE EXTENSION IF NOT EXISTS vector;
                DROP TABLE IF EXISTS image_data CASCADE;
                CREATE TABLE image_data (
                    id SERIAL, image_id UUID NOT NULL, s3_url TEXT NOT NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'pending', timestamp TIMESTAMPTZ NOT NULL,
                    location TEXT NOT NULL, vector vector(512) NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (id, timestamp)
                ) PARTITION BY RANGE (timestamp);
                CREATE TABLE image_data_2024 PARTITION OF image_data
                    FOR VALUES FROM ('2024-01-01') TO ('2025-01-01');
                CREATE OR REPLACE FUNCTION set_consistent_timestamps() RETURNS trigger AS $$
                    BEGIN NEW.timestamp = CURRENT_TIMESTAMP; RETURN NEW; END;
                $$ LANGUAGE plpgsql;
                CREATE TRIGGER ensure_consistent_timestamps BEFORE INSERT ON image_data
                    FOR EACH ROW EXECUTE FUNCTION set_consistent_timestamps();
            """)
            await conn.execute("ALTER TABLE image_data DISABLE TRIGGER ensure_consistent_timestamps")
            insert = (
                "INSERT INTO image_data (image_id, s3_url, status, timestamp, location, vector) "
                "VALUES ($1, $2, 'completed', $3, $4, $5)"
            )
            old = datetime.fromisoformat("2024-08-01T10:00:00+00:00")
            new = datetime.fromisoformat(CAPTURE_TIME)
            vector = json.dumps([1.0] + [0.0] * 511)
            await conn.execute(insert, uuid4(), "photos/old.webp", old, "study", vector)
            await conn.execute("ALTER TABLE image_data ENABLE TRIGGER ensure_consistent_timestamps")
            await conn.execute(SCHEMA)
            await conn.execute(SCHEMA)
            await conn.execute(insert, uuid4(), "photos/new.webp", new, "kitchen", vector)
            rows = await conn.fetch("SELECT timestamp, s3_url FROM image_data ORDER BY timestamp")
            assert [(row["timestamp"], row["s3_url"]) for row in rows] == [
                (old, "photos/old.webp"), (new, "photos/new.webp")
            ]
        finally:
            await conn.close()

    asyncio.run(upgrade())
