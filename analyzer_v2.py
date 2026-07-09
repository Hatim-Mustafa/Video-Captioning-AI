import base64
import binascii
import json
import os
import subprocess
import tempfile
import time
from typing import List
from pathlib import Path
from openai import OpenAI

# Configuration Constants
VLM_MODEL = "accounts/fireworks/models/qwen3p7-plus"
TEXT_MODEL = "accounts/fireworks/models/deepseek-v4-pro"
FIREWORKS_BASE_URL = "https://api.fireworks.ai/inference/v1"

# Optimize: Reduce frames for faster processing
MAX_FRAMES = 10  # Reduced from 10 to 6
FRAME_RESOLUTION = "320:-2"  # Reduced from 448 to 320

def build_client() -> OpenAI:
    """Handles secure API key extraction and builds the client."""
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
        raise RuntimeError("Set ENCODED_API_KEY or FIREWORKS_API_KEY before running the script.")

    return OpenAI(api_key=api_key, base_url=FIREWORKS_BASE_URL)

_client: OpenAI | None = None

def get_client() -> OpenAI:
    """Singleton pattern to reuse the network connection across multiple worker threads."""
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
                time.sleep(base_delay * (2 ** attempt))
    raise last_err


def extract_frames_smart(url: str, n: int = 6) -> List[str]:
    """Guarantee exactly n frames - simplest approach"""
    
    out_dir = Path(tempfile.mkdtemp(prefix="video_frames_"))
    
    try:
        # Get duration
        probe = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                url
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=5
        )
        duration = max(float(probe.stdout.strip()), 1.0)
        
        # Calculate fps to get exactly n frames
        fps = n / duration
        
        # Use ffmpeg with exact fps to guarantee n frames
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-i", url,
            "-vf", f"fps={fps:.6f},scale=320:-2",
            "-frames:v", str(n),
            "-vframes", str(n),
            "-y",
            (out_dir / "f_%03d.jpg").as_posix(),
        ]
        
        subprocess.run(cmd, check=True, capture_output=True, timeout=15)
        
        frame_paths = sorted(out_dir.glob("f_*.jpg"))
        
        # Pad if necessary
        # while len(frame_paths) < n and frame_paths:
        #     last_path = frame_paths[-1]
        #     new_path = out_dir / f"pad_{len(frame_paths):03d}.jpg"
        #     import shutil
        #     shutil.copy(last_path, new_path)
        #     frame_paths.append(new_path)
        
        # Convert to base64
        base64_frames = []
        for path in frame_paths[:n]:
            with open(path, "rb") as f:
                base64_frames.append(base64.b64encode(f.read()).decode("utf-8"))
            path.unlink()
        
        # Cleanup
        for path in out_dir.glob("*.jpg"):
            try:
                path.unlink()
            except:
                pass
        try:
            out_dir.rmdir()
        except:
            pass
        
        return base64_frames
        
    except Exception as e:
        # Cleanup
        for path in out_dir.glob("*.jpg"):
            try:
                path.unlink()
            except:
                pass
        try:
            out_dir.rmdir()
        except:
            pass
        raise RuntimeError(f"Smart extraction failed: {e}")

# def describe_video_parallel(encoded_frames: List[str]) -> str:
#     """Optimized description with parallel processing capability"""
#     if not encoded_frames:
#         return "Unable to process video frames."
    
#     # Build content with reduced token overhead
#     content = []
#     for frame in encoded_frames:
#         content.append({
#             "type": "image_url",
#             "image_url": {"url": f"data:image/jpeg;base64,{frame}"}
#         })
    
#     # Shorter, more efficient prompt
#     content.append({
#         "type": "text",
#         "text": (
#             "Describe this video: subjects, setting, actions, objects, mood. "
#             "Output JSON: {\"description\": \"...\"}. Focus on key visual elements only."
#         ),
#     })
    
#     try:
#         response = get_client().chat.completions.create(
#             model=VLM_MODEL,
#             messages=[{"role": "user", "content": content}],
#             max_tokens=700,  # Reduced from 800
#             response_format={"type": "json_object"},
#             timeout=10,  # Reduced from 20
#             temperature=0.1,  # Lower temperature for faster responses
#             reasoning_effort="none",
#         )
        
#         payload = json.loads(response.choices[0].message.content)
#         description = payload.get("description", "")
#         if not description:
#             raise RuntimeError("Vision model returned empty description")
#         return description
#     except Exception as e:
#         print(f"Vision model error: {e}")
#         return "A video scene"

# def generate_styles_parallel(description: str, styles: List[str]) -> Dict[str, str]:
#     """Generate all styles in one call with optimized prompt"""
    
#     # Pre-define style instructions for faster processing
#     style_map = {
#         "formal": "professional, objective, factual",
#         "sarcastic": "dry, ironic, lightly mocking",
#         "humorous_tech": "funny with tech/programming references",
#         "humorous_non_tech": "funny everyday humor, no tech jargon"
#     }
    
#     style_instructions = ", ".join([f"{s}: {style_map.get(s, s)}" for s in styles])
    
#     prompt = f"""Video: {description[:200]}

# Create 1-2 sentence captions for: {style_instructions}
# Output only JSON with exactly these keys: {json.dumps(styles)}
# Keep captions concise and factual. No invented details."""
    
#     try:
#         response = get_client().chat.completions.create(
#             model=TEXT_MODEL,
#             messages=[{"role": "user", "content": prompt}],
#             max_tokens=500,  # Reduced from 500
#             response_format={"type": "json_object"},
#             timeout=10,  # Reduced from 15
#             temperature=0.1,  # Lower temperature for consistency
#             reasoning_effort="none",
#         )
        
#         captions = json.loads(response.choices[0].message.content)
        
#         # Ensure all styles are present
#         for style in styles:
#             if style not in captions or not captions[style]:
#                 captions[style] = f"A video showing {description[:60]}"
        
#         return captions
#     except Exception as e:
#         print(f"Text model error: {e}")
#         # Return fallback captions
#         return {style: f"Video scene: {description[:60]}..." for style in styles}

# def process_task(task: Dict) -> Dict:
#     """Process a single task with optimizations"""
#     task_id = task["task_id"]
#     styles = task["styles"]
    
#     try:
#         # Step 2: Extract frames (reduced count)
#         frames = extract_frames_smart(task["video_url"], MAX_FRAMES)
#         print(f"Task {task_id}: Extracted {len(frames)} frames")
        
#         # Step 3: Get description (optimized)
#         description = describe_video_parallel(frames)
#         print(f"Task {task_id}: Description generated")
#         # Step 4: Generate all styles (optimized)
#         captions = generate_styles_parallel(description, styles)
#         print(f"Task {task_id}: Captions generated")
#         return {"task_id": task_id, "captions": captions}
        
#     except Exception as e:
#         print(f"Error processing task {task_id}: {e}")
#         return {
#             "task_id": task_id,
#             "captions": {style: "Video processing error" for style in styles}
#         }

# def main() -> None:
#     start_time = time.perf_counter()
    
#     # Read tasks
#     input_path = "/input/tasks.json"
#     if not os.path.exists(input_path):
#         input_path = "input/tasks.json"
    
#     with open(input_path, "r", encoding="utf-8") as file_handle:
#         tasks = json.load(file_handle)
    
#     print(f"Processing {len(tasks)} tasks")
    
#     # Process tasks in parallel for multiple videos
#     results = []
#     if len(tasks) > 1:
#         with concurrent.futures.ThreadPoolExecutor(max_workers=len(tasks)) as executor:
#             future_results = list(executor.map(process_task, tasks))
#             results = future_results
#     else:
#         # Single task, process directly
#         results.append(process_task(tasks[0]))
    
#     # Write results
#     os.makedirs("/output", exist_ok=True)
#     output_path = "/output/results.json"
#     if not os.path.exists(output_path):
#         output_path = "output/results.json"
    
#     with open(output_path, "w", encoding="utf-8") as file_handle:
#         json.dump(results, file_handle, indent=2)
    
#     end_time = time.perf_counter()
#     print(f"Execution time: {end_time - start_time:.2f} seconds")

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
            frames = extract_frames_smart(task["video_url"])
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
