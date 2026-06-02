import os
import re
import random
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

GIPHY_KEY = os.getenv("GIPHY_API_KEY", "")
PEXELS_KEY = os.getenv("PEXELS_API_KEY", "")

HEADERS_PEXELS = {"Authorization": PEXELS_KEY}

GIPHY_REACTION_QUERIES = [
    "mind blown", "wow reaction", "oh my god reaction",
    "amazing reaction", "this is fine", "deal with it",
    "shut up and take my money", "shocked reaction",
]

INTRO_TEMPLATES = [
    ("doge", "nobody talks about", "{name}"),
    ("fry", "not sure if magic", "or just {name}"),
    ("buzz", "ai tools everywhere", "{name} actually works"),
    ("drake", "every other tool", "{name}"),
    ("success", "when {name} works", "instantly"),
    ("yuno", "why not use", "{name}"),
    ("afraid", "is this tool", "actually free?"),
    ("wonka", "oh you use excel?", "tell me more"),
    ("picard", "why the hell", "didn't i find this sooner"),
    ("fine", "everything is fine", "since i found {name}"),
    ("blb", "that feeling when", "{name} saves your day"),
    ("brace", "brace yourselves", "{name} is coming"),
    ("icanhas", "can i haz", "{name}?"),
    ("aag", "am i the only one", "using {name}?"),
    ("ski", "first time?", "welcome to {name}"),
]

_used_templates: list[str] = []


def _sanitize(text: str) -> str:
    text = text.replace(" ", "_").replace("?", "~q").replace("/", "~s").replace("'", "")
    text = re.sub(r"[^a-zA-Z0-9_~]", "", text)
    return text[:40]


def _fetch_png(template: str, top: str, bot: str, output_path: str) -> str | None:
    try:
        url = f"https://api.memegen.link/images/{template}/{_sanitize(top)}/{_sanitize(bot)}.png?width=600&height=600"
        r = requests.get(url, timeout=8)
        if r.status_code == 200 and len(r.content) > 5000:
            with open(output_path, "wb") as f:
                f.write(r.content)
            return output_path
    except Exception:
        pass
    return None


def fetch_intro_meme(product_name: str, output_path: str) -> str | None:
    global _used_templates
    pool = INTRO_TEMPLATES.copy()
    random.shuffle(pool)
    for template, top_tpl, bot_tpl in pool:
        if template in _used_templates[-5:]:
            continue
        top = top_tpl.replace("{name}", product_name)
        bot = bot_tpl.replace("{name}", product_name)
        result = _fetch_png(template, top, bot, output_path)
        if result:
            _used_templates.append(template)
            return result
    for template, top_tpl, bot_tpl in pool[:3]:
        top = top_tpl.replace("{name}", product_name)
        bot = bot_tpl.replace("{name}", product_name)
        result = _fetch_png(template, top, bot, output_path)
        if result:
            return result
    return None


def fetch_feature_meme(product_name: str, feature_caption: str, output_path: str) -> str | None:
    lower = feature_caption.lower()
    if any(w in lower for w in ["manual", "hours", "days", "boring", "waste"]):
        return _fetch_png("drake", "doing it manually", f"using {product_name}", output_path)
    if any(w in lower for w in ["instant", "second", "real-time", "fast"]):
        return _fetch_png("success", f"{product_name} responds", "instantly", output_path)
    return None


def fetch_giphy_gif(query: str, output_path: str) -> str | None:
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
        short_clips = [v for v in videos if v.get("duration", 99) <= max_duration]
        if not short_clips:
            short_clips = videos[:3]
        if not short_clips:
            return None
        clip = random.choice(short_clips[:5])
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
            if len(data) > 8 * 1024 * 1024:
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
    result = {"gif_url": None, "clip_url": None}
    query = random.choice(GIPHY_REACTION_QUERIES)
    gif_path = os.path.join(out_dir, "assets", "reaction.gif")
    gif_result = fetch_giphy_gif(query, gif_path)
    if gif_result:
        import subprocess as _sp
        mp4_path = os.path.join(remotion_public, "reaction.mp4")
        conv = _sp.run([
            "ffmpeg", "-i", gif_result, "-movflags", "faststart",
            "-pix_fmt", "yuv420p",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-an",
            mp4_path, "-y"
        ], capture_output=True)
        if conv.returncode == 0:
            result["gif_url"] = "reaction.mp4"
        else:
            import shutil
            shutil.copy2(gif_result, os.path.join(remotion_public, "reaction.gif"))
            result["gif_url"] = "reaction.gif"

    clip_query = random.choice(["confetti explosion", "fireworks celebration", "neon light abstract"])
    clip_path = os.path.join(out_dir, "assets", "reaction_clip.mp4")
    clip_result = fetch_pexels_clip(clip_query, clip_path, max_duration=4)
    if clip_result:
        import subprocess as _sp
        _sp.run([
            "ffmpeg", "-i", clip_result, "-c:v", "libx264", "-preset", "fast",
            "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", os.path.join(remotion_public, "reaction_clip.mp4"), "-y"
        ], capture_output=True)
        result["clip_url"] = "reaction_clip.mp4"

    return result
