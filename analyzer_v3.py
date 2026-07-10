import base64
import binascii
import json
import os
import time

from decord import VideoReader, cpu
import cv2
from openai import OpenAI

VLM_MODEL = "accounts/fireworks/models/qwen3p7-plus"
TEXT_MODEL = "accounts/fireworks/models/deepseek-v4-pro"
FIREWORKS_BASE_URL = "https://api.fireworks.ai/inference/v1"


def build_client() -> OpenAI:
    encoded_key = os.environ.get("ENCODED_API_KEY")
    if not encoded_key:
        raise RuntimeError("Set ENCODED_API_KEY before running the backend.")

    api_key = base64.b64decode(encoded_key).decode("utf-8")

    return OpenAI(api_key=api_key, base_url=FIREWORKS_BASE_URL)


_client: OpenAI | None = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = build_client()
    return _client


def _call_with_retry(fn, *args, retries=2, base_delay=2, **kwargs):
    last_err = None
    for attempt in range(retries + 1):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(base_delay * (2**attempt))
    raise last_err


def extract_frames(url: str, n: int = 6) -> list[str]:
    try:
        # Connects to the URL and pulls only the metadata index header
        vr = VideoReader(url, ctx=cpu(0))
        total_frames = len(vr)

        # Calculate evenly spaced indices
        step = max(1, total_frames // n)
        frame_indices = [i * step for i in range(n)]

        # Batch request: Fetches only the bytes needed for these specific frames
        # Handed back immediately as an in-memory NumPy RGB array
        frames = vr.get_batch(frame_indices).asnumpy()

    except Exception as e:
        print(f"❌ Decord stream failed: {e}")
        return None

    vlm_payload_images = []
    for frame in frames:
        # Decord extracts RGB. Convert to BGR so OpenCV can encode it correctly
        frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

        # OPTIONAL SPEED BOOST: Downscale frames to 720p or 512p if VLM allows.
        # It shrinks network payload size to the VLM endpoint significantly!
        # frame_bgr = cv2.resize(frame_bgr, (640, 360))

        # Encode natively to JPG inside RAM (No files written to your SSD)
        _, buffer = cv2.imencode(".jpg", frame_bgr)
        b64_image = base64.b64encode(buffer).decode("utf-8")
        vlm_payload_images.append(b64_image)
    return vlm_payload_images


def extract_frames_smart(url: str, n: int = 6) -> list[str]:
    return extract_frames(url, n)


def describe_video(encoded_frames: list[str]) -> str:
    content = []

    for frame in encoded_frames:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{frame}"},
            }
        )
    content.append(
        {
            "type": "text",
            "text": (
                "Describe this video's content factually and neutrally: subjects, "
                "setting, actions, notable objects, and mood. Output only valid JSON "
                'with the shape {"description": "..."}.'
            ),
        }
    )

    response = _call_with_retry(
        get_client().chat.completions.create,
        model=VLM_MODEL,
        messages=[{"role": "user", "content": content}],
        max_tokens=800,
        response_format={"type": "json_object"},
        reasoning_effort="none",
        timeout=20,  # hard cap per call
    )
    payload = json.loads(response.choices[0].message.content)
    description = payload.get("description", "")
    if not description:
        raise RuntimeError("Vision model returned an empty description.")
    return description


def generate_styles(description: str, styles: list[str]) -> dict[str, str]:
    prompt = f"""Video description: {description}

Write a one-to-two sentence caption for each style below, grounded strictly
in the facts above. Output only valid JSON with exactly these keys:
{json.dumps(styles)}

- formal: professional, objective, factual.
- sarcastic: dry, ironic, lightly mocking, still accurate.
- humorous_tech: funny, references tech/programming concepts, no jargon-for-jargon's-sake.
- humorous_non_tech: funny, everyday humor, zero technical jargon.
"""
    response = _call_with_retry(
        get_client().chat.completions.create,
        model=TEXT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=500,
        response_format={"type": "json_object"},
        reasoning_effort="none",
        service_tier="priority",
        timeout=15,
    )
    return json.loads(response.choices[0].message.content)


def build_fallback_caption(description: str) -> str:
    summary = description.strip()
    if not summary:
        return "Unable to process this clip."
    return f"A video showing {summary[:80]}"


def main() -> None:

    start_time = time.perf_counter()

    input_path = "/input/tasks.json"

    if not os.path.exists(input_path):
        input_path = "input/tasks.json"

    with open(input_path, "r", encoding="utf-8") as file_handle:
        tasks = json.load(file_handle)

    results = []
    print(f"Processing {len(tasks)} tasks from {input_path}")
    for task in tasks:
        task_id = task["task_id"]
        styles = task["styles"]
        try:
            frames = extract_frames(task["video_url"])
            print(f"Extracted {len(frames)} frames for task {task_id}")
            description = describe_video(frames)
            print(f"Generated description for task {task_id}")
            captions = generate_styles(description, styles)

            for style in styles:
                captions.setdefault(style, build_fallback_caption(description))
            print(f"Generated captions for task {task_id}")

            results.append({"task_id": task_id, "captions": captions})
        except Exception as e:
            print(f"Error occurred for task {task_id}: {e}")

            results.append(
                {
                    "task_id": task_id,
                    "captions": {
                        style: "Unable to process this clip." for style in styles
                    },
                }
            )

    os.makedirs("/output", exist_ok=True)

    output_path = "/output/results.json"

    if not os.path.exists(output_path):
        output_path = "output/results.json"

    with open(output_path, "w", encoding="utf-8") as file_handle:
        json.dump(results, file_handle, indent=2)

    end_time = time.perf_counter()
    execution_time = end_time - start_time
    print(f"Execution time: {execution_time} seconds")


if __name__ == "__main__":
    raise SystemExit(main())
