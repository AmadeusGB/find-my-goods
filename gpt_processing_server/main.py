import asyncio
import base64
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

import aiohttp
import asyncpg
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from langdetect import DetectorFactory, LangDetectException, detect
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

DEFAULT_DATABASE_URL = "postgresql://find_my_goods:find_my_goods@127.0.0.1:8941/find_my_goods"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OPENAI_MODEL = "gpt-6.2-sol"
IMAGE_MODEL = "sentence-transformers/clip-ViT-B-32"
TEXT_MODEL = "sentence-transformers/clip-ViT-B-32-multilingual-v1"
PHOTOS_DIR = Path("photos")
IMAGE_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024
DetectorFactory.seed = 0
encoder_lock = Lock()


@asynccontextmanager
async def lifespan(app):
    load_dotenv()
    pool = await asyncpg.create_pool(os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL))
    try:
        logging.getLogger("uvicorn.error").info("Loading CLIP image and text encoders")
        await asyncio.to_thread(load_encoder, IMAGE_MODEL)
        await asyncio.to_thread(load_encoder, TEXT_MODEL)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=240)) as session:
            app.state.db_pool = pool
            app.state.vision_session = session
            yield
    finally:
        await pool.close()


app = FastAPI(lifespan=lifespan)


class UploadResponse(BaseModel):
    message: str
    filename: str
    image_id: UUID


class ImageVector(BaseModel):
    vector: list[float]


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1)
    max_images: int = 5


@lru_cache(maxsize=2)
def load_encoder(name):
    from sentence_transformers import SentenceTransformer
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    return SentenceTransformer(name, device=device)


def embed(name, value):
    # Limit memory use when multiple requests share the encoders.
    with encoder_lock:
        encoder = load_encoder(name)
        return encoder.encode([value], normalize_embeddings=True, show_progress_bar=False)[0].tolist()


def decode_photo(content):
    with Image.open(BytesIO(content), formats=list(IMAGE_EXTENSIONS)) as image:
        if getattr(image, "is_animated", False):
            raise ValueError("Animated images are unsupported")
        return IMAGE_EXTENSIONS[image.format], ImageOps.exif_transpose(image).convert("RGB")


@app.post("/api/upload", response_model=UploadResponse)
async def upload_photo(
    file: UploadFile = File(...),
    location: str = Form(...),
    timestamp: str = Form(...),
):
    try:
        captured_at = datetime.fromisoformat(timestamp)
        if captured_at.tzinfo is None:
            captured_at = captured_at.replace(tzinfo=timezone.utc)
    except ValueError as error:
        raise HTTPException(400, "Timestamp must be in ISO 8601 format") from error

    content = await file.read(MAX_IMAGE_BYTES + 1)
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Photo exceeds 10 MiB")
    try:
        extension, photo = await asyncio.to_thread(decode_photo, content)
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise HTTPException(400, "Expected a still JPEG, PNG or WebP photo") from error

    vector = await asyncio.to_thread(embed, IMAGE_MODEL, photo)
    image_id = uuid4()
    filename = f"{image_id}.{extension}"
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    path = PHOTOS_DIR / filename
    handle = path.open("xb")
    try:
        with handle:
            handle.write(content)
        async with app.state.db_pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO image_data
                    (image_id, s3_url, status, timestamp, utc_offset_seconds, location, vector)
                VALUES ($1, $2, 'completed', $3, $4, $5, $6)
                """,
                image_id,
                str(path),
                captured_at,
                int(captured_at.utcoffset().total_seconds()),
                location,
                json.dumps(vector),
            )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return {"message": "Photo uploaded and indexed", "filename": filename, "image_id": image_id}


@app.get("/api/image_vector/{image_id}", response_model=ImageVector)
async def get_image_vector(image_id: UUID):
    async with app.state.db_pool.acquire() as conn:
        stored = await conn.fetchval("SELECT vector FROM image_data WHERE image_id = $1", image_id)
    if stored is None:
        raise HTTPException(404, "Image vector not found")
    return {"vector": json.loads(stored)}


@app.get("/api/ping")
async def ping_pong():
    return {"message": "pong"}


async def get_relevant_photos(question, max_images, db_pool):
    vector = await asyncio.to_thread(embed, TEXT_MODEL, question)
    async with db_pool.acquire() as conn:
        return await conn.fetch(
            """
            SELECT image_id, s3_url, timestamp, utc_offset_seconds, location, vector <-> $1 AS distance
            FROM image_data
            WHERE status = 'completed'
            ORDER BY distance, id
            LIMIT $2
            """,
            json.dumps(vector),
            max_images,
        )


def image_data_url(path):
    content = Path(path).read_bytes()
    with Image.open(BytesIO(content)) as image:
        if image.format in IMAGE_EXTENSIONS:
            mime = Image.MIME[image.format]
        else:
            # Older camera clients could save formats outside the vision API's supported set.
            converted = BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(converted, format="JPEG")
            content, mime = converted.getvalue(), "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"


def vision_messages(question, selected):
    try:
        language = detect(question)
    except LangDetectException:
        language = "unknown"
    content = [
        {
            "type": "text",
            "text": (
                "Answer the user's question using only the supplied photos and their metadata. "
                "The photos are in capture order. For location questions, describe the visible "
                "surroundings and use the local capture time when relevant. Do not infer the "
                "current location from a past photo. If the item is not visible, say that you "
                "cannot locate it from these photos. Reply briefly in the language of the "
                f"question (detected language: {language})."
            ),
        }
    ]
    for photo in sorted(selected, key=lambda row: row["timestamp"]):
        capture_zone = timezone(timedelta(seconds=photo["utc_offset_seconds"]))
        captured_at = photo["timestamp"].astimezone(capture_zone).isoformat()
        content.extend(
            [
                {"type": "text", "text": f"Capture time: {captured_at}\nLocation: {photo['location']}"},
                {"type": "image_url", "image_url": {"url": image_data_url(photo["s3_url"])}},
            ]
        )
    content.append({"type": "text", "text": question})
    return [{"role": "user", "content": content}]


async def stream_model_response(response):
    try:
        async for chunk in response.content.iter_any():
            yield chunk
    except (aiohttp.ClientError, TimeoutError):
        yield b'\n\ndata: {"error":{"message":"Model stream interrupted"}}\n\n'
    finally:
        response.release()


@app.post("/api/ask")
async def ask(request: QuestionRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(400, "Question is empty")
    count = max(1, min(request.max_images, 5))
    selected = await get_relevant_photos(question, count, app.state.db_pool)
    if not selected:
        return {"message": "No relevant photos found"}

    messages = await asyncio.to_thread(vision_messages, question, selected)
    payload = {
        "model": os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL),
        "messages": messages,
        "stream": True,
    }
    key = os.getenv("OPENAI_API_KEY")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    base_url = os.getenv("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL).rstrip("/")
    try:
        response = await app.state.vision_session.post(
            f"{base_url}/chat/completions", headers=headers, json=payload
        )
    except (aiohttp.ClientError, TimeoutError) as error:
        raise HTTPException(502, "Could not reach the vision model service") from error
    if response.status != 200:
        response.release()
        raise HTTPException(502, f"Vision model service returned HTTP {response.status}")
    return StreamingResponse(stream_model_response(response), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8942)
