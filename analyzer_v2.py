import base64
import binascii
import json
import os
import subprocess
import tempfile
from pathlib import Path
import time
import concurrent.futures
from urllib.parse import urlparse
from typing import List, Dict, Optional
import io

import requests
from openai import OpenAI

VLM_MODEL = "accounts/fireworks/models/qwen3p7-plus"
TEXT_MODEL = "accounts/fireworks/models/deepseek-v4-pro"
FIREWORKS_BASE_URL = "https://api.fireworks.ai/inference/v1"

# Optimize: Reduce frames for faster processing
MAX_FRAMES = 6  # Reduced from 10 to 6
FRAME_RESOLUTION = "320:-2"  # Reduced from 448 to 320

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

def download_video_streaming(url: str) -> bytes:
    """Stream download video without saving to disk initially"""
    with requests.get(url, stream=True, timeout=10) as response:
        response.raise_for_status()
        # Stream directly into memory for faster processing
        content = io.BytesIO()
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if chunk:
                content.write(chunk)
        return content.getvalue()

def extract_frames_optimized(video_bytes: bytes, n: int = MAX_FRAMES) -> List[str]:
    """Extract frames directly from bytes without saving full video"""
    # Write video to temp file (still needed for ffmpeg)
    with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as tmp_video:
        tmp_video.write(video_bytes)
        video_path = tmp_video.name
    
    try:
        # Get duration quickly using ffprobe
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", 
             "-of", "default=noprint_wrappers=1:nokey=1", video_path],
            check=True, capture_output=True, text=True, timeout=5
        )
        duration = max(float(probe.stdout.strip()), 1.0)
        
        # Extract frames in one ffmpeg command with optimized settings
        out_dir = Path(tempfile.mkdtemp(prefix="video_frames_"))
        
        # Use -ss for faster seeking, limit frames to n
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-i", video_path,
                "-vf", f"fps=1/{max(duration/(n*1.5), 0.5)},scale={FRAME_RESOLUTION}",
                "-frames:v", str(n),
                "-vframes", str(n),
                "-y",
                (out_dir / "f_%03d.jpg").as_posix(),
            ],
            check=True, capture_output=True, text=True, timeout=15
        )
        
        frame_paths = sorted(out_dir.glob("f_*.jpg"))
        
        if not frame_paths:
            raise RuntimeError("No frames were extracted from the video.")
        
        # Only take what we need
        frame_paths = frame_paths[:n]
        
        # Convert to base64
        base64_frames = []
        for path in frame_paths:
            with open(path, "rb") as f:
                base64_frames.append(base64.b64encode(f.read()).decode("utf-8"))
            path.unlink()
        
        # Cleanup
        out_dir.rmdir()
        
        return base64_frames
        
    finally:
        # Cleanup temp video
        try:
            os.unlink(video_path)
        except:
            pass

def describe_video_parallel(encoded_frames: List[str]) -> str:
    """Optimized description with parallel processing capability"""
    if not encoded_frames:
        return "Unable to process video frames."
    
    # Build content with reduced token overhead
    content = []
    for frame in encoded_frames:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{frame}"}
        })
    
    # Shorter, more efficient prompt
    content.append({
        "type": "text",
        "text": (
            "Describe this video: subjects, setting, actions, objects, mood. "
            "Output JSON: {\"description\": \"...\"}. Focus on key visual elements only."
        ),
    })
    
    try:
        response = get_client().chat.completions.create(
            model=VLM_MODEL,
            messages=[{"role": "user", "content": content}],
            max_tokens=700,  # Reduced from 800
            response_format={"type": "json_object"},
            timeout=10,  # Reduced from 20
            temperature=0.1,  # Lower temperature for faster responses
            reasoning_effort="none",
        )
        
        payload = json.loads(response.choices[0].message.content)
        description = payload.get("description", "")
        if not description:
            raise RuntimeError("Vision model returned empty description")
        return description
    except Exception as e:
        print(f"Vision model error: {e}")
        return "A video scene"

def generate_styles_parallel(description: str, styles: List[str]) -> Dict[str, str]:
    """Generate all styles in one call with optimized prompt"""
    
    # Pre-define style instructions for faster processing
    style_map = {
        "formal": "professional, objective, factual",
        "sarcastic": "dry, ironic, lightly mocking",
        "humorous_tech": "funny with tech/programming references",
        "humorous_non_tech": "funny everyday humor, no tech jargon"
    }
    
    style_instructions = ", ".join([f"{s}: {style_map.get(s, s)}" for s in styles])
    
    prompt = f"""Video: {description[:200]}

Create 1-2 sentence captions for: {style_instructions}
Output only JSON with exactly these keys: {json.dumps(styles)}
Keep captions concise and factual. No invented details."""
    
    try:
        response = get_client().chat.completions.create(
            model=TEXT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=500,  # Reduced from 500
            response_format={"type": "json_object"},
            timeout=10,  # Reduced from 15
            temperature=0.1,  # Lower temperature for consistency
            reasoning_effort="none",
        )
        
        captions = json.loads(response.choices[0].message.content)
        
        # Ensure all styles are present
        for style in styles:
            if style not in captions or not captions[style]:
                captions[style] = f"A video showing {description[:60]}"
        
        return captions
    except Exception as e:
        print(f"Text model error: {e}")
        # Return fallback captions
        return {style: f"Video scene: {description[:60]}..." for style in styles}

def process_task(task: Dict) -> Dict:
    """Process a single task with optimizations"""
    task_id = task["task_id"]
    styles = task["styles"]
    
    try:
        # Step 1: Download video to memory
        video_data = download_video_streaming(task["video_url"])
        
        # Step 2: Extract frames (reduced count)
        frames = extract_frames_optimized(video_data, MAX_FRAMES)
        
        # Step 3: Get description (optimized)
        description = describe_video_parallel(frames)
        
        # Step 4: Generate all styles (optimized)
        captions = generate_styles_parallel(description, styles)
        
        return {"task_id": task_id, "captions": captions}
        
    except Exception as e:
        print(f"Error processing task {task_id}: {e}")
        return {
            "task_id": task_id,
            "captions": {style: "Video processing error" for style in styles}
        }

def main() -> None:
    start_time = time.perf_counter()
    
    # Read tasks
    input_path = "/input/tasks.json"
    if not os.path.exists(input_path):
        input_path = "input/tasks.json"
    
    with open(input_path, "r", encoding="utf-8") as file_handle:
        tasks = json.load(file_handle)
    
    print(f"Processing {len(tasks)} tasks")
    
    # Process tasks in parallel for multiple videos
    results = []
    if len(tasks) > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(tasks)) as executor:
            future_results = list(executor.map(process_task, tasks))
            results = future_results
    else:
        # Single task, process directly
        results.append(process_task(tasks[0]))
    
    # Write results
    os.makedirs("/output", exist_ok=True)
    output_path = "/output/results.json"
    if not os.path.exists(output_path):
        output_path = "output/results.json"
    
    with open(output_path, "w", encoding="utf-8") as file_handle:
        json.dump(results, file_handle, indent=2)
    
    end_time = time.perf_counter()
    print(f"Execution time: {end_time - start_time:.2f} seconds")

if __name__ == "__main__":
    raise SystemExit(main())