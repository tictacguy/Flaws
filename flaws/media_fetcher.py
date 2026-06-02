import os
import random
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

GIPHY_KEY = os.getenv("GIPHY_API_KEY", "")
PEXELS_KEY = os.getenv("PEXELS_API_KEY", "")

HEADERS_GIPHY = {"User-Agent": "ToolsWhisper/1.0"}
HEADERS_PEXELS = {"Authorization": PEXELS_KEY}

# Curated search queries for tool/tech reaction GIFs
GIPHY_REACTION_QUERIES = [
    "mind blown",
    "wow reaction",
    "explosion reaction",
    "this is fine",
    "shut up and take my money",
    "oh my god reaction",
    "amazing reaction",
    "deal with it",
]

# Pexels queries for short energetic clips
PEXELS_CLIP_QUERIES = [
    "confetti explosion",
    "fireworks celebration",
    "neon light abstract",
    "particle explosion",
]


def fetch_giphy_gif(query: str, output_path: str) -> str | None:
    """Fetch a relevant reaction GIF from Giphy. Returns local path or None."""
    if not GIPHY_KEY:
        return None
    try:
        r = requests.get(
            "https://api.giphy.com/v1/gifs/search",
            params={"api_key": GIPHY_KEY, "q": query, "limit": 10, "rating": "g", "lang": "en"},
            timeout=8,
        )
        if r.status_code != 200:
            return None
        items = r.json().get("data", [])
        if not items:
            return None
        # Pick a random one from top results
        item = random.choice(items[:5])
        gif_url = item["images"]["original"]["url"]
        resp = requests.get(gif_url, timeout=15)
        if resp.status_code == 200 and len(resp.content) > 10000:
            with open(output_path, "wb") as f:
                f.write(resp.content)
            print(f"   🎭  Giphy GIF: {item['title'][:40]}")
            return output_path
    except Exception as e:
        print(f"   ⚠️  Giphy fetch failed: {e}")
    return None


def fetch_pexels_clip(query: str, output_path: str, max_duration: int = 5) -> str | None:
    """Fetch a short video clip from Pexels. Returns local path or None."""
    if not PEXELS_KEY:
        return None
    try:
        r = requests.get(
            "https://api.pexels.com/videos/search",
            params={"query": query, "per_page": 10, "orientation": "portrait"},
            headers=HEADERS_PEXELS,
            timeout=8,
        )
        if r.status_code != 200:
            return None
        videos = r.json().get("videos", [])
        # Filter by duration
        short_clips = [v for v in videos if v.get("duration", 99) <= max_duration]
        if not short_clips:
            short_clips = videos[:3]
        if not short_clips:
            return None

        clip = random.choice(short_clips[:5])
        # Get HD or SD video file
        files = clip.get("video_files", [])
        files.sort(key=lambda f: f.get("width", 0), reverse=True)
        video_file = next((f for f in files if f.get("width", 0) <= 1080), files[0] if files else None)
        if not video_file:
            return None

        resp = requests.get(video_file["link"], timeout=20, stream=True)
        if resp.status_code != 200:
            return None
        data = b""
        for chunk in resp.iter_content(1024 * 256):
            data += chunk
            if len(data) > 8 * 1024 * 1024:  # max 8MB
                break
        if len(data) > 50000:
            with open(output_path, "wb") as f:
                f.write(data)
            print(f"   🎬  Pexels clip: {clip.get('id')} ({video_file.get('width')}x{video_file.get('height')})")
            return output_path
    except Exception as e:
        print(f"   ⚠️  Pexels fetch failed: {e}")
    return None


def fetch_meme_media(product_name: str, out_dir: str, remotion_public: str) -> dict:
    """
    Fetch both a reaction GIF and optionally a Pexels clip for the meme transition.
    Returns dict with paths/urls for use in the composition.
    """
    result = {"gif_url": None, "clip_url": None, "fallback_png": None}

    # 1. Try Giphy reaction GIF
    query = random.choice(GIPHY_REACTION_QUERIES)
    gif_path = os.path.join(out_dir, "assets", "reaction.gif")
    gif_result = fetch_giphy_gif(query, gif_path)
    if gif_result:
        import shutil
        import shutil, subprocess as _sp
        mp4_path = os.path.join(remotion_public, "reaction.mp4")
        conv = _sp.run(["ffmpeg", "-i", gif_result, "-movflags", "faststart",
            "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-an",
            mp4_path, "-y"], capture_output=True)
        if conv.returncode == 0:
            result["gif_url"] = "reaction.mp4"
        else:
            shutil.copy2(gif_result, os.path.join(remotion_public, "reaction.gif"))
            result["gif_url"] = "reaction.gif"

    # 2. Try Pexels explosion/confetti clip
    clip_query = random.choice(PEXELS_CLIP_QUERIES)
    clip_path = os.path.join(out_dir, "assets", "reaction_clip.mp4")
    clip_result = fetch_pexels_clip(clip_query, clip_path, max_duration=4)
    if clip_result:
        import shutil
        import subprocess as _sp
        _sp.run(["ffmpeg", "-i", clip_result, "-c:v", "libx264", "-preset", "fast",
                 "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                 "-c:a", "aac", os.path.join(remotion_public, "reaction_clip.mp4"), "-y"],
                capture_output=True)
        result["clip_url"] = "reaction_clip.mp4"

    return result
