# AI Video Captioning Agent Challenge

Build an AI agent that watches a video clip and generates a caption in a requested style. Your pipeline should handle a wide variety of video content, including different scenes, settings, subjects, and visual styles.

---

# Required Caption Styles

Your agent must support the following styles:

- **formal**: Professional, objective, factual tone.
- **sarcastic**: Dry, ironic, lightly mocking.
- **humorous_tech**: Funny, with technology or programming references.
- **humorous_non_tech**: Funny, everyday humour with no technical jargon.

---

# What to Submit

Submit a **Docker image** pushed to a **public container registry**.

---

# Container Requirements

Your container must:

## 1. Read Tasks

On startup, read tasks from:

```
/input/tasks.json
```

Example:

```json
[
  {
    "task_id": "v1",
    "video_url": "https://storage.example.com/clips/clip1.mp4",
    "styles": [
      "formal",
      "sarcastic",
      "humorous_tech",
      "humorous_non_tech"
    ]
  }
]
```

---

## 2. Write Results

Before exiting, write results to:

```
/output/results.json
```

Example:

```json
[
  {
    "task_id": "v1",
    "captions": {
      "formal": "...",
      "sarcastic": "...",
      "humorous_tech": "...",
      "humorous_non_tech": "..."
    }
  }
]
```

---

# Rules

- All videos are **muted** (no audio).
- Exit with **code 0** on success.
- Exit with **non-zero** on failure.
- Maximum runtime: **10 minutes**.
- **No model restrictions**:
  - Any model
  - Any API
  - Any framework
  - You may include your own credentials inside the container.
- Hidden evaluation clips are **30 seconds to 2 minutes** long.
- Output **must include a caption for every requested style**.
  - Missing captions receive **zero** for that style.
- `/output/results.json` **must contain valid JSON**.
  - Malformed JSON receives **zero**.
- Docker image compressed size must **not exceed 10 GB**.
- Submissions are **limited to 10 per hour per team**.

---

# Scoring

Each generated caption is evaluated by an **LLM Judge** on two dimensions.

## 1. Caption Accuracy (0–1)

Measures how faithfully the caption reflects the video content.

## 2. Style Match (0–1)

Measures how well the caption matches the requested writing style.

### Final Score

The final score is the weighted average across:

- All clips
- All four caption styles

The hidden evaluation set contains approximately **12 clips** covering diverse content, including:

- Nature
- Urban environments
- Animals
- People
- Sports
- Food
- Weather
- Technology

Agents that only work well on the provided example clips are expected to perform poorly.

---

# General Requirements

- Container must start and be ready within **60 seconds**.

## Shell Requirements

- Response time per request must be **under 30 seconds**.
- All responses must be **in English**.
- Do **not** hardcode or cache answers for specific inputs.
- Evaluation uses **previously unseen videos**.
- Container images must be **publicly pullable** at submission time.

---

# Image Architecture Requirement

The evaluation VM runs on **linux/amd64**.

Your Docker image **must** include a **linux/amd64** manifest, otherwise it will fail to pull and receive a score of zero.

If building on **Apple Silicon (M1/M2/M3)**:

```bash
docker buildx build \
    --platform linux/amd64 \
    --tag your-image:latest \
    --push .
```

Standard builds on Intel/AMD machines or GitHub Actions already produce compatible `linux/amd64` images.