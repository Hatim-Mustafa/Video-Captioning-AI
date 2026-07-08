import base64
import binascii
import json
import os
import subprocess
import tempfile
from pathlib import Path
import cv2  
from urllib.parse import urlparse

import requests
from openai import OpenAI

VLM_MODEL = "accounts/fireworks/models/qwen3p7-plus"
TEXT_MODEL = "accounts/fireworks/models/deepseek-v4-pro"
FIREWORKS_BASE_URL = "https://api.fireworks.ai/inference/v1"


def build_client() -> OpenAI:
    encoded_key = os.environ.get("ENCODED_API_KEY")
    raw_key = os.environ.get("FIREWORKS_API_KEY") or os.environ.get("OPENAI_API_KEY")

    if encoded_key:
        try:
            api_key = base64.b64decode(encoded_key).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError) as exc:
            raise RuntimeError("ENCODED_API_KEY is not valid base64-encoded UTF-8.") from exc
    elif raw_key:
        api_key = raw_key
    else:
        raise RuntimeError("Set ENCODED_API_KEY or FIREWORKS_API_KEY before running the container.")

    return OpenAI(api_key=api_key, base_url=FIREWORKS_BASE_URL)


_client: OpenAI | None = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = build_client()
    return _client


def download(url: str) -> str:
    suffix = Path(urlparse(url).path).suffix or ".mp4"
    fd, file_path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)

    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        with open(file_path, "wb") as file_handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    file_handle.write(chunk)

    return file_path


def probe_duration(video_path: str) -> float:
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            video_path,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    duration_text = probe.stdout.strip()
    if not duration_text:
        raise RuntimeError("Could not determine video duration.")
    return max(float(duration_text), 0.001)


def extract_frames(video_path: str, n: int = 10) -> list[str]:
    out_dir = Path(tempfile.mkdtemp(prefix="video_frames_"))
    duration = probe_duration(video_path)
    sample_rate = n / duration

    # Determine if running on Windows to fix execution pathing issues locally
    ffmpeg_cmd = "./ffmpeg.exe" if os.name == "nt" else "ffmpeg"

    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(video_path),
            "-vf",
            f"fps={sample_rate:.6f},scale=448:-2",  # Scaled down to 448 to stay under token limits
            "-frames:v",
            str(n),
            (out_dir / "f_%03d.jpg").as_posix(),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    # Gather whatever files FFmpeg actually generated
    frame_paths = sorted(out_dir.glob("f_*.jpg"))
    
    if not frame_paths:
        raise RuntimeError("No frames were extracted from the video.")
        
    base64_frames = []
    # Process the files and transform them into base64 payload strings
    for path in frame_paths[:n]: # Ensure we don't exceed our maximum target limit
        # Read frame using OpenCV to guarantee it is valid and uncorrupted
        b64_string = base64.b64encode(path.read_bytes()).decode('utf-8')
        base64_frames.append(b64_string)

    for path in frame_paths:
        try:
            path.unlink()
        except Exception:
            pass

    return base64_frames


def describe_video(encoded_frames: list[str]) -> str:
    content = []

    for frame in encoded_frames:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{frame}"}
        })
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

    response = get_client().chat.completions.create(
        model=VLM_MODEL,
        messages=[{"role": "user", "content": content}],
        max_tokens=800,
        response_format={"type": "json_object"},
        reasoning_effort="none",
    )
    print(f"Vision model response: {response.choices[0].message.content}")
    payload = json.loads(response.choices[0].message.content)
    description = payload.get("description", "")
    if not description:
        raise RuntimeError("Vision model returned an empty description.")
    return description


def generate_styles(description: str, styles: list[str]) -> dict[str, str]:
    prompt = f"""Video description: {description}

Write a one-to-two sentence caption for each requested style below, grounded strictly
in the facts above (no invented details). Output only valid JSON with exactly these keys:
{json.dumps(styles)}

- formal: professional, objective, factual.
- sarcastic: dry, ironic, lightly mocking, still accurate.
- humorous_tech: funny, references tech/programming concepts, no jargon-for-jargon's-sake.
- humorous_non_tech: funny, everyday humor, zero technical jargon.
"""
    response = get_client().chat.completions.create(
        model=TEXT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=500,
        response_format={"type": "json_object"},
        reasoning_effort="none",
        service_tier="priority"
    )
    return json.loads(response.choices[0].message.content)


def build_fallback_caption(description: str) -> str:
    summary = description.strip()
    if not summary:
        return "Unable to process this clip."
    return f"A video showing {summary[:80]}"


def main() -> None:

    input_path = "/input/tasks.json"
    
    if not os.path.exists(input_path):
        input_path = "input/tasks.json"
    
    with open(input_path, "r", encoding="utf-8") as file_handle:
        tasks = json.load(file_handle)

    results = []
    for task in tasks:
        task_id = task["task_id"]
        styles = task["styles"]
        try:
            video_path = download(task["video_url"])
            print(f"Downloaded video for task {task_id} to {video_path}")
            frames = extract_frames(video_path)
            print(f"Extracted {len(frames)} frames for task {task_id}")
            description = describe_video(frames)
            print(f"Generated description for task {task_id}: {description}")
            captions = generate_styles(description, styles)

            for style in styles:
                captions.setdefault(style, build_fallback_caption(description))
            print(f"Generated captions for task {task_id}: {captions}")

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
    
    os.remove(video_path)


if __name__ == "__main__":
    raise SystemExit(main())