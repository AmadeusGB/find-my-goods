# find-my-goods

[简体中文](README_ZH.md)

Can’t remember where you left something? Ask in plain words. A vision model looks through photos from your home cameras and tells you where it saw the thing, and when.

[![Someone asks “Where is my red mug?” Four demo photos follow: the mug is in the kitchen at 08:12, the living room at 13:40 and the study at 21:05. It is not visible in the study photo from 21:28. The model’s recorded answer is below.](demo/hero.webp)](demo/run.md)

## Quick start

Use Python 3.12 and Docker with the Compose plugin. Run the commands from the project root in Bash or Zsh. Before starting the server, copy `.env.template` to `.env` and fill in `OPENAI_API_KEY`, or configure your own vision endpoint as described below.

```sh
python3.12 -m venv .venv
source .venv/bin/activate && python -m pip install -r requirements.txt
docker compose up -d --wait
python gpt_processing_server/main.py
```

Wait for `Application startup complete`. On the first start the server downloads about 1.2 GB of CLIP model files. In a second terminal, with the virtual environment activated, start a camera connected to this computer. Try device `0` first and press **q** in the preview to quit. It runs for 10 minutes by default; pass `--duration` in seconds for longer.

```sh
python camera_client/main.py --device 0 --mode photo --location "living room"
```

After a photo uploads, ask in this or a third terminal with the virtual environment activated.

```sh
python gpt_client/main.py "Where is my red mug?" --count 3
```

You can also [upload the six AI-generated demo photos](demo/run.md#repeat-the-demo) without a camera. The [recorded demo](demo/run.md) has the actual answers and the rankings for English and Chinese questions.

## How it works

1. `camera_client` takes photos on a timer or when it detects motion. It skips captures that are too similar to the last saved frame.
2. `gpt_processing_server` saves the photo locally and records its capture time, room label and 512-number CLIP embedding in PostgreSQL with pgvector. [Image encoder](https://huggingface.co/sentence-transformers/clip-ViT-B-32)
3. `gpt_client` sends a text question. A multilingual CLIP text model encodes it in the same space. The server selects up to five photos and sends them in capture order to the vision model with their capture times, room labels and the question. [Text encoder](https://huggingface.co/sentence-transformers/clip-ViT-B-32-multilingual-v1)

## Configuration

| Setting | Default | Purpose |
| --- | --- | --- |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Base URL of the vision service. |
| `OPENAI_MODEL` | `gpt-6.2-sol` | Vision model ID. See the [OpenAI model page](https://developers.openai.com/api/docs/models/gpt-6.2-sol). |
| `OPENAI_API_KEY` | Unset | Required by the OpenAI service. Keyless endpoints can leave it unset. |
| `DATABASE_URL` | Local Compose database at `127.0.0.1:8941` | PostgreSQL URL. See [database setup and upgrades](sql/README.md). |
| `--count` | 5 | Maximum photos per answer. The server clamps it to 1–5. |

A local vision service needs an OpenAI-compatible `/chat/completions` endpoint that accepts base64 images and streams server-sent events. The app appends `/chat/completions` to the configured base URL.

See the [camera options](camera_client/README.md) for timing, motion and recording. Uploads accept still JPEG, PNG and WebP images up to 10 MiB each. Include a time-zone offset in the ISO 8601 capture time. Offset-free times are treated as UTC.

## Data and limits

Photos are stored on your own machine. When you ask a question, the selected photos, their capture times and room labels, and the question go to your configured vision service. Photos are sent as the original files, so any metadata in photos you upload yourself, such as a GPS position, goes with them.

The application listens on `127.0.0.1:8942` by default and has no login. Keep it off the public internet.

An answer is based on the photos that were captured and retrieved. Small objects can be missed, similar frames can be skipped, and the model can make mistakes. Photos are selected by how well they match the question, not by how recent they are, so with many photos the latest one may not be selected. If you mention a time, the vision model looks for it among the selected photos.

The project supports text questions. Voice input, inventory tracking and automatic alerts or reports are outside its scope.

[Bin Guo’s project notes](https://guobin.wanliline.com/en/projects/find-my-goods/) explain the difference between a last sighting and a confirmed current location.

## Tests and license

With the Compose database running, install the test dependencies and run:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Tests create a disposable database and use stand-ins for both models. No API key, camera or model download is needed. To use another PostgreSQL instance, set `TEST_DATABASE_URL` to a pgvector-enabled instance with permission to create a database.

Use `docker compose down` to stop the database. The named data volume persists. The code is licensed under the [MIT License](LICENSE).
