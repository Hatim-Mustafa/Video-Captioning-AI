import base64
import binascii
import json
import os
import subprocess
import tempfile
import time
import concurrent.futures
from pathlib import Path
from typing import List, Dict
from openai import OpenAI

# Configuration Constants
VLM_MODEL = "accounts/fireworks/models/qwen3p7-plus"
FIREWORKS_BASE_URL = "https://api.fireworks.ai/inference/v1"

# Performance Tuning
MAX_FRAMES = 6 
FRAME_RESOLUTION = "320:-2"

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

def extract_frames_direct_url(video_url: str, n: int = MAX_FRAMES) -> List[str]:
    """
    Streams directly from a URL to extract frames using FFmpeg network pipelines.
    Bypasses downloading the raw video file entirely.
    """
    try:
        # Step 1: Read video duration metadata directly via network stream
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", 
             "-of", "default=noprint_wrappers=1:nokey=1", video_url],
            check=True, capture_output=True, text=True, timeout=7
        )
        duration = max(float(probe.stdout.strip()), 1.0)
        
        # Step 2: Stream segments and extract downscaled, compressed frames
        out_dir = Path(tempfile.mkdtemp(prefix="v_fps_"))
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-i", video_url,  # Direct streaming input
                "-vf", f"fps=1/{max(duration/(n*1.5), 0.5)},scale={FRAME_RESOLUTION}",
                "-q:v", "5",      # Lower JPEG quality factor shrinks network upload size
                "-vframes", str(n),
                "-y",
                (out_dir / "f_%03d.jpg").as_posix(),
            ],
            check=True, capture_output=True, text=True, timeout=15
        )
        
        frame_paths = sorted(out_dir.glob("f_*.jpg"))[:n]
        if not frame_paths:
            raise RuntimeError("FFmpeg extraction returned an empty frame directory.")
        
        # Step 3: Base64 encode and sweep memory clean immediately
        base64_frames = []
        for path in frame_paths:
            with open(path, "rb") as f:
                base64_frames.append(base64.b64encode(f.read()).decode("utf-8"))
            path.unlink()
        
        out_dir.rmdir()
        return base64_frames
        
    except Exception as e:
        print(f"Streaming/Extraction Error on URL {video_url}: {e}")
        return []

def generate_captions_direct(encoded_frames: List[str], styles: List[str]) -> Dict[str, str]:
    """
    Executes a single consolidated VLM call. 
    The Vision Model processes the visual analysis AND stylizes the text in one pass.
    """
    if not encoded_frames:
        return {style: "Processing error: Frame extraction failed." for style in styles}
    
    # Pack image objects into API structure
    content = []
    for frame in encoded_frames:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{frame}"}
        })
    
    # Map out strict instructions per style choice
    style_map = {
        "formal": "professional, objective, factual",
        "sarcastic": "dry, ironic, lightly mocking",
        "humorous_tech": "funny with tech/programming references",
        "humorous_non_tech": "funny everyday humor, no tech jargon"
    }
    style_instructions = ", ".join([f"'{s}' ({style_map.get(s, s)})" for s in styles])
    
    # Unified Prompt Strategy: Eliminates DeepSeek LLM step entirely
    content.append({
        "type": "text",
        "text": f"""Analyze these chronological video frames. Create a concise 1-2 sentence caption for each requested style: {style_instructions}.
Output ONLY a raw JSON object matching this exact schema: {json.dumps({s: "caption text" for s in styles})}. Do not invent details."""
    })
    
    try:
        response = get_client().chat.completions.create(
            model=VLM_MODEL,
            messages=[{"role": "user", "content": content}],
            max_tokens=400, 
            response_format={"type": "json_object"},
            timeout=12,
            temperature=0.1,
            reasoning_effort="none"
        )
        
        captions = json.loads(response.choices[0].message.content)
        
        # Guardrail schema verification
        for style in styles:
            if style not in captions or not captions[style]:
                captions[style] = "Fallback: Visual context processing timed out."
                
        return captions
        
    except Exception as e:
        print(f"VLM Style Generation Error: {e}")
        return {style: "Error: Generation timed out or failed." for style in styles}

def process_task(task: Dict) -> Dict:
    """Orchestrates processing for a single individual video asset."""
    task_id = task["task_id"]
    styles = task["styles"]
    
    frames = extract_frames_direct_url(task["video_url"], MAX_FRAMES)
    captions = generate_captions_direct(frames, styles)
    
    return {"task_id": task_id, "captions": captions}

def main() -> None:
    start_time = time.perf_counter()
    
    # Handle environment paths flexibly
    input_path = "/input/tasks.json" if os.path.exists("/input/tasks.json") else "input/tasks.json"
    
    with open(input_path, "r", encoding="utf-8") as file_handle:
        tasks = json.load(file_handle)
    
    print(f"Launching optimized pipeline for {len(tasks)} tasks concurrently.")
    
    results = []
    if len(tasks) > 1:
        # Scale concurrency workers up to match the length of incoming video workloads
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(tasks)) as executor:
            results = list(executor.map(process_task, tasks))
    else:
        results.append(process_task(tasks[0]))
    
    # Ensure local or container architecture paths resolve accurately 
    output_dir = "/output" if os.path.exists("/output") or os.path.dirname(os.path.abspath(__file__)) == "/" else "output"
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "results.json")
    
    with open(output_path, "w", encoding="utf-8") as file_handle:
        json.dump(results, file_handle, indent=2)
    
    end_time = time.perf_counter()
    print(f"Execution complete. Total Time: {end_time - start_time:.2f} seconds")

if __name__ == "__main__":
    raise SystemExit(main())
