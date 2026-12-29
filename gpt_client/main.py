import argparse
import json
import sys

import requests

API_URL = "http://127.0.0.1:8942/api/ask"


def parse_openai_stream(response):
    for line in response.iter_lines():
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            return
        event = json.loads(data)
        if "error" in event:
            raise RuntimeError(event["error"]["message"])
        choices = event.get("choices") or []
        if choices:
            text = choices[0].get("delta", {}).get("content")
            if text:
                print(text, end="", flush=True)
    raise RuntimeError("Model response ended before [DONE]")


def main(question, count):
    with requests.post(
        API_URL, json={"question": question, "max_images": count}, stream=True, timeout=250
    ) as response:
        response.raise_for_status()
        if response.headers.get("content-type", "").startswith("application/json"):
            print(response.json()["message"])
        else:
            parse_openai_stream(response)
            print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ask a question about captured photos.")
    parser.add_argument("question", help="The question to ask")
    parser.add_argument("--count", type=int, default=5, help="Maximum photos to use (1–5, default: 5)")
    args = parser.parse_args()
    try:
        main(args.question, args.count)
    except (requests.RequestException, RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
