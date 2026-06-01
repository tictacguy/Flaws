#!/usr/bin/env python3
import os
import json
import sys
import re
import shutil
import subprocess
import random
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

from producthunt import get_top_launches
from scraper import scrape, resolve_url
from script_generator import generate
from playwright_recorder import record
from remotion_builder import build_and_render
from voiceover import generate_voiceover, get_voiceover_duration
from meme_fetcher import fetch_intro_meme
from color_extractor import extract_dominant_color
from sfx import download_outro_sfx
from bedrock import invoke_text

VIDEOS_BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "videos"))
REMOTION_PUBLIC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "flaws-remotion", "public"))
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

# TikTok hook bank — proven patterns
HOOK_BANK = [
    "I do not understand why nobody talks about this",
    "This tool is dangerously underrated",
    "I tested 23 tools, this is the only one I still use",
    "If you work on a pc watch this",
    "Nobody will ever tell you about this tool",
    "I was wasting hours every day until I found this",
    "The tool professionals do not want you to know about",
    "This saved me 10 hours a week",
    "Save it before they remove it",
    "This just changed how I work",
    "You are still doing this manually??",
]

COPY_PROMPT = """You are a TikTok/Reels content strategist. Write a post caption in ENGLISH.

Rules:
- Max 3 lines of text
- NO "link in bio", NO "follow me"
- Use one of these CTAs: "save this", "comment tool", "showing another one tomorrow", "if you work on a pc you need this"
- Tone: Gen Z, direct, no fluff, English only
- 3-4 hashtags ONLY: 1 broad (#ai #tech #software), 1 medium (#aitools #saas #productivity), 1 micro (#{productname})

Product: {name}
Tagline: {tagline}
Script hook: {hook}

Respond with ONLY the caption text + hashtags (no JSON, no explanation)."""


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30]


def _download_thumbnail(product: dict, out_dir: str) -> str | None:
    import requests
    thumbnail = product.get("thumbnail") or {}
    url = thumbnail.get("url")
    if not url:
        return None
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        path = os.path.join(out_dir, "assets", "thumbnail.jpg")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(r.content)
        os.makedirs(REMOTION_PUBLIC, exist_ok=True)
        shutil.copy2(path, os.path.join(REMOTION_PUBLIC, "thumbnail.jpg"))
        return path
    except Exception as e:
        print(f"   ⚠️  Thumbnail failed: {e}")
        return None


def _copy_static_assets():
    os.makedirs(REMOTION_PUBLIC, exist_ok=True)
    for fname in ["background.png", "logo.svg"]:
        src = os.path.join(STATIC_DIR, fname)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(REMOTION_PUBLIC, f"flaws_{fname}"))


def _download_site_videos(video_urls: list[str], out_dir: str) -> list[str]:
    """Download up to 2 short video clips from the site."""
    import requests
    downloaded = []
    for i, url in enumerate(video_urls[:2]):
        try:
            r = requests.get(url, timeout=15, stream=True)
            if r.status_code != 200:
                continue
            ext = ".mp4" if "mp4" in url.lower() else ".webm"
            path = os.path.join(out_dir, "assets", f"site_video_{i}{ext}")
            with open(path, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 512):
                    f.write(chunk)
                    if os.path.getsize(path) > 10 * 1024 * 1024:  # max 10MB
                        break
            if os.path.getsize(path) > 50000:
                # Trim to 2s clip
                trimmed = path.replace(ext, f"_clip{ext}")
                subprocess.run(
                    ["ffmpeg", "-i", path, "-t", "2", "-c", "copy", trimmed, "-y"],
                    capture_output=True,
                )
                if os.path.exists(trimmed) and os.path.getsize(trimmed) > 10000:
                    shutil.copy2(trimmed, os.path.join(REMOTION_PUBLIC, f"site_clip_{i}{ext}"))
                    downloaded.append(f"site_clip_{i}{ext}")
                    print(f"   🎬  Site video clip {i+1} downloaded")
        except Exception as e:
            print(f"   ⚠️  Site video {i+1} failed: {e}")
    return downloaded


def _pick_hook(product_name: str, tagline: str) -> str:
    hook = random.choice(HOOK_BANK)
    # Replace {tool} placeholder with a generic competitor
    competitors = ["Notion", "Slack", "Zoom", "Excel", "Google Docs", "Loom"]
    hook = hook.replace("{tool}", random.choice(competitors))
    return hook


def _generate_copy(product: dict, hook: str) -> str:
    try:
        raw = invoke_text(COPY_PROMPT.format(
            name=product["name"],
            tagline=product["tagline"],
            hook=hook,
        ))
        if "</reasoning>" in raw:
            raw = raw[raw.index("</reasoning>") + len("</reasoning>"):].strip()
        return raw.strip()
    except Exception:
        name_lower = product["name"].lower().replace(" ", "")
        return f"{hook}\n\nsave this if you work on a pc\n\n#aitools #productivity #{name_lower}"


def run():
    print("🔍 Fetching top launch from Product Hunt...")
    products = get_top_launches(limit=1)
    product = products[0]
    print(f"✅ {product['name']} — {product['tagline']}")

    slug = slugify(product["name"])
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(VIDEOS_BASE, f"{slug}_{timestamp}")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.join(out_dir, "assets"), exist_ok=True)
    print(f"📁 {out_dir}")

    _copy_static_assets()

    # 1. Scrape + thumbnail + colors
    print("\n[1/6] 🌐 Scraping...")
    scraped = scrape(product["website"], out_dir)
    thumb_path = _download_thumbnail(product, out_dir)

    if thumb_path and os.path.exists(thumb_path):
        primary, secondary = extract_dominant_color(thumb_path)
        scraped["accent_color"] = primary
        scraped["secondary_color"] = secondary
        print(f"   🎨  {primary} / {secondary}")
    else:
        primary = scraped.get("accent_color", "#6366F1")
        secondary = "#A855F7"

    # Download site video clips
    video_urls = scraped.get("video_urls", [])
    site_clips = []
    if video_urls:
        print(f"   🎬  Found {len(video_urls)} site video(s), downloading clips...")
        site_clips = _download_site_videos(video_urls, out_dir)

    with open(os.path.join(out_dir, "scraped.json"), "w") as f:
        json.dump(scraped, f, indent=2, ensure_ascii=False)
    print(f"   {len(scraped['headings'])} headings | {len(scraped.get('structure', []))} sections | {len(site_clips)} clips")

    # 2. Script + scenes
    print("\n[2/6] 🤖 Generating script + scenes...")
    composition = generate(product, scraped)
    composition["brand"]["primary_color"] = primary
    composition["brand"]["secondary_color"] = secondary
    composition["accent_color"] = primary
    composition["secondary_color"] = secondary

    # For physical products: replace feature scenes with media gallery
    is_physical = scraped.get("is_physical", False)
    product_images = scraped.get("assets", [])
    if is_physical and product_images:
        print(f"   📸  Physical product detected, using media gallery ({len(product_images)} images)")
        # Copy images to remotion public
        img_fnames = []
        for i, img_path in enumerate(product_images[:5]):
            ext = os.path.splitext(img_path)[1]
            fname = f"product_{i}{ext}"
            shutil.copy2(img_path, os.path.join(REMOTION_PUBLIC, fname))
            img_fnames.append(fname)
        # Replace feature scenes with media_gallery scenes
        feature_scenes = [s for s in composition["scenes"] if s.get("type") == "feature"]
        non_feature = [s for s in composition["scenes"] if s.get("type") != "feature"]
        gallery_scene = {
            "id": 980, "type": "media_gallery", "duration_s": max(len(img_fnames) * 2.5, 8.0),
            "text_overlay": "PRODUCT", "caption": product["tagline"],
            "icon": None, "meme_path": None, "images": img_fnames,
        }
        # Insert gallery after demo
        demo_idx = next((i for i, s in enumerate(non_feature) if s.get("type") == "demo"), None)
        if demo_idx is not None:
            non_feature.insert(demo_idx + 1, gallery_scene)
        composition["scenes"] = non_feature
    elif site_clips:
        # Software: insert site video clip after demo
        demo_idx = next((i for i, s in enumerate(composition["scenes"]) if s.get("type") == "demo"), None)
        if demo_idx is not None:
            for ci, clip_fname in enumerate(site_clips[:1]):
                composition["scenes"].insert(demo_idx + 1, {
                    "id": 990 + ci, "type": "video_clip",
                    "duration_s": 2.0, "text_overlay": "",
                    "caption": "", "icon": None, "meme_path": None,
                    "clip_url": f"http://localhost:19876/{clip_fname}",
                })
            print(f"   ✅  {len(site_clips)} site clip(s) inserted")

    # Add outro
    composition["scenes"].append({
        "id": 999, "type": "outro", "duration_s": 5.0,
        "text_overlay": "FOLLOW FOR MORE", "caption": "",
        "icon": None, "meme_path": None,
    })

    total_s = sum(s.get("duration_s", 5) for s in composition["scenes"])
    print(f"   {len(composition['script'].split())} words | {len(composition['scenes'])} scenes | {total_s:.0f}s")

    # 3. Voiceover
    print("\n[3/6] 🎙️  Generating voiceover (Edge TTS)...")
    voice_path = os.path.join(out_dir, "voiceover.mp3")
    voice_result, voice_captions = generate_voiceover(composition["script"], voice_path)

    if voice_result:
        voice_dur = get_voiceover_duration(voice_result)
        shutil.copy2(voice_result, os.path.join(REMOTION_PUBLIC, "voiceover.mp3"))
        if voice_captions:
            composition["captions"] = voice_captions
            print(f"   ✅  SRT-synced captions: {len(voice_captions)} tokens")
        # Rescale non-outro scenes to voiceover duration
        non_outro = [s for s in composition["scenes"] if s.get("type") not in ("outro", "meme_transition")]
        non_outro_s = sum(s.get("duration_s", 5) for s in non_outro)
        if non_outro_s > 0:
            scale_s = voice_dur / non_outro_s
            for scene in non_outro:
                scene["duration_s"] = round(scene["duration_s"] * scale_s, 1)
        total_s = sum(s.get("duration_s", 5) for s in composition["scenes"])
        print(f"   Scenes rescaled to {total_s:.1f}s (voiceover: {voice_dur:.1f}s)")
    else:
        voice_result = None

    with open(os.path.join(out_dir, "composition.json"), "w") as f:
        json.dump(composition, f, indent=2, ensure_ascii=False)

    # 4. Meme transition
    print("\n[4/6] 😂  Fetching meme transition...")
    meme_path_local = os.path.join(out_dir, "assets", "meme_intro.png")
    meme_result = fetch_intro_meme(product["name"], meme_path_local)
    if meme_result:
        shutil.copy2(meme_result, os.path.join(REMOTION_PUBLIC, "meme_intro.png"))
        intro_idx = next((i for i, s in enumerate(composition["scenes"]) if s.get("type") == "intro"), None)
        if intro_idx is not None:
            composition["scenes"].insert(intro_idx + 1, {
                "id": 998, "type": "meme_transition", "duration_s": 2.5,
                "text_overlay": "", "caption": "", "icon": None, "meme_path": "meme_intro.png",
            })
            print("   ✅  Meme transition inserted")
    for scene in composition["scenes"]:
        if "meme_path" not in scene:
            scene["meme_path"] = None

    # 5. Record
    demo_s = sum(s.get("duration_s", 5) for s in composition["scenes"] if s.get("type") == "demo")
    recording_ms = 16000  # ~13s content after 3s trim
    print(f"\n[5/6] 🎬 Recording {recording_ms/1000:.0f}s HD...")
    real_url = resolve_url(product["website"])
    video_path = os.path.join(out_dir, "recording.webm")
    record(real_url, video_path, recording_ms)
    # SFX
    sfx_path = os.path.join(out_dir, "assets", "outro_sfx.mp3")
    sfx_result = download_outro_sfx(sfx_path)
    sfx_url = None
    if sfx_result:
        shutil.copy2(sfx_result, os.path.join(REMOTION_PUBLIC, "outro_sfx.mp3"))
        sfx_url = "http://localhost:19876/outro_sfx.mp3"

    # 6. Render
    print("\n[6/6] 🎞️  Rendering...")
    assets_dir = os.path.join(out_dir, "assets")
    final_video = build_and_render(
        slug, video_path, composition, product, out_dir, assets_dir,
        voiceover_path=voice_result, sfx_url=sfx_url,
    )
    size_mb = os.path.getsize(final_video) / 1024 / 1024
    print(f"\n✅ Done! {final_video} ({size_mb:.1f}MB)")

    # Generate hook + copy.md
    hook = _pick_hook(product["name"], product["tagline"])
    copy_text = _generate_copy(product, hook)

    with open(os.path.join(out_dir, "script.md"), "w") as f:
        f.write(f"# {product['name']}\n\n**Tagline:** {product['tagline']}\n\n")
        f.write(f"## Voiceover Script\n\n{composition['script']}\n")

    with open(os.path.join(out_dir, "copy.md"), "w") as f:
        f.write(f"# TikTok/Reels Copy — {product['name']}\n\n")
        f.write(f"## Hook (first 1.5s overlay)\n\n> {hook}\n\n")
        f.write(f"## Post Caption\n\n{copy_text}\n\n")
        f.write(f"## Product URL\n\n{product.get('website', '')}\n")

    print(f"📝 script.md + copy.md saved")


if __name__ == "__main__":
    run()
