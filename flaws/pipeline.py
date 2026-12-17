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
from media_fetcher import fetch_meme_media
from color_extractor import extract_dominant_color
from net import MAX_IMAGE_BYTES, fetch_limited
from sfx import download_outro_sfx
from bedrock import invoke_text

VIDEOS_BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "videos"))
REMOTION_PUBLIC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "flaws-remotion", "public"))
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

# TikTok hook bank — per-rank hooks (index = rank-1, then fallback to generic)
HOOK_BANK_RANKED = [
    # rank 1 — the undisputed #1
    ["This is the #1 tool on Product Hunt today and it is actually insane",
     "Product Hunt #1 today and bro I get why",
     "The most upvoted tool today slaps no cap",
     "bro this hit #1 on Product Hunt and I get it completely",
     "not even joking this is the most upvoted tool today and it goes crazy"],
    # rank 2
    ["This almost beat the #1 spot today and honestly it should have",
     "Second most voted today but lowkey the most useful",
     "bro this hit top 2 on Product Hunt and nobody is talking about it",
     "this nearly took the crown today and honestly it deserved it more"],
    # rank 3
    ["Top 3 on Product Hunt today and nobody is talking about it",
     "Third place today but this one hits different",
     "this landed top 3 today and I actually gasped",
     "bro top 3 on Product Hunt and somehow still underrated"],
    # rank 4
    ["Top 5 on Product Hunt and this one flew under the radar",
     "This tool hit top 5 today and I do not understand why nobody talks about it",
     "top 5 today and this is lowkey the sleeper pick of the week",
     "this made top 5 today and genuinely I am keeping it"],
    # rank 5
    ["Top 5 today and this one is dangerously underrated",
     "If you missed this one today you are actually missing out",
     "this cracked top 5 today and I genuinely did not expect to like it this much",
     "bro top 5 Product Hunt and this thing is built different fr"],
    # rank 6
    ["This did not win today but it is the one I am actually keeping",
     "Not #1 today but lowkey the most useful thing I tested",
     "did not make top 5 but honestly this is the one I bookmarked",
     "slept on by the rankings but not by me fr fr",
     "this is the dark horse of today and I am not letting it go"],
]
HOOK_BANK_GENERIC = [
    "I do not understand why nobody talks about this",
    "This tool is dangerously underrated",
    "If you work on a pc watch this",
    "Nobody will ever tell you about this tool",
    "This saved me 10 hours a week",
    "Save it before they remove it",
    "bro I have been waiting for something like this",
    "this tool is actually unhinged in the best way",
    "the way this just completely changed my workflow",
    "I showed this to three people and all three immediately saved it",
    "this is the tool I wish I had found two years ago",
    "genuinely cannot believe this is free",
    "ok but why is nobody talking about this one",
    "I tested this so you don't have to and lowkey it slaps",
    "the devs really said let me just make everyone's life easier huh",
]

COPY_PROMPT = """Write a TikTok post caption in ENGLISH for a tool review video.

Product: {name}
Tagline: {tagline}
Description: {description}
Key features: {features}
Voiceover script excerpt: {script_excerpt}

Rules:
- ONE single sentence that explains what the product does and why it's useful. Direct, no hype, no fluff.
- NO emojis
- NO CTAs (no "save this", no "follow", no "comment", no "check it out")
- NO exclamation marks
- Then exactly 5 hashtags on the next line:
  * 1 broad: #ai OR #tech OR #software
  * 1 broad: #tools OR #productivity OR #saas
  * 1 specific to the product category (e.g. #fundraising, #socialmedia, #meetings)
  * 1 audience-specific (e.g. #founderlife, #remotework, #marketers, #developers)
  * 1 micro: #{productslug}
- The sentence must describe specifically what the product does, not generic praise

Example output format:
This tool automatically finds relevant investors and books pitch meetings using AI.
#ai #tools #fundraising #founderlife #fundraisly

Respond with ONLY the caption sentence + hashtags line. No explanation."""


# Vibrant palette for fallback/B&W logo products — 12 distinct colors
_VIBRANT_PALETTE = [
    "#6366F1", "#EC4899", "#F59E0B", "#10B981", "#3B82F6", "#EF4444",
    "#8B5CF6", "#06B6D4", "#F97316", "#84CC16", "#E879F9", "#14B8A6",
]


def _assign_batch_colors(products: list[dict]) -> list[str]:
    """
    For a batch of products, extract colors and ensure no two use the same.
    Returns list of hex colors in the same order as products.
    """
    import tempfile as _tmp

    colors = []
    for p in products:
        thumb_url = (p.get("thumbnail") or {}).get("url")
        color = None
        if thumb_url:
            try:
                r, content = fetch_limited(thumb_url, MAX_IMAGE_BYTES, 8)
                if r.status_code == 200:
                    with _tmp.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
                        f.write(content)
                        tmp_path = f.name
                    color, _ = extract_dominant_color(tmp_path)
                    os.unlink(tmp_path)
            except Exception:
                pass
        colors.append(color or "#6366F1")

    # Diversify: if a color appears more than once, replace duplicates
    used = set()
    palette = [c for c in _VIBRANT_PALETTE]  # copy
    result = []
    for color in colors:
        if color not in used:
            used.add(color)
            result.append(color)
        else:
            # Pick next unused palette color
            replacement = next((c for c in palette if c not in used), palette[len(result) % len(palette)])
            used.add(replacement)
            result.append(replacement)
    return result


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30]


def _download_thumbnail(product: dict, out_dir: str) -> str | None:
    thumbnail = product.get("thumbnail") or {}
    url = thumbnail.get("url")
    if not url:
        return None
    try:
        r, content = fetch_limited(url, MAX_IMAGE_BYTES, 10)
        r.raise_for_status()
        path = os.path.join(out_dir, "assets", "thumbnail.jpg")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)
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
                    ["ffmpeg", "-i", path, "-t", "2", "-an", "-c:v", "copy", trimmed, "-y"],
                    capture_output=True,
                )
                if os.path.exists(trimmed) and os.path.getsize(trimmed) > 10000:
                    shutil.copy2(trimmed, os.path.join(REMOTION_PUBLIC, f"site_clip_{i}{ext}"))
                    downloaded.append(f"site_clip_{i}{ext}")
                    print(f"   🎬  Site video clip {i+1} downloaded")
        except Exception as e:
            print(f"   ⚠️  Site video {i+1} failed: {e}")
    return downloaded


# Keywords che indicano un momento impattante nel voiceover
_FAAH_KEYWORDS = {
    "insane", "crazy", "wild", "slaps", "fire", "lowkey", "actually",
    "no cap", "bro", "fr", "built different", "goated", "w tool",
    "literally", "just", "actually", "real", "deadass", "underrated",
    "dangerously", "saves", "game changer", "gamechanger",
}

def _find_faah_moments(captions: list) -> list[int]:
    hits = []
    for cap in captions:
        word = cap["text"].strip().lower().rstrip(".,!?")
        if word in _FAAH_KEYWORDS:
            ms = cap["startMs"]
            if not hits or ms - hits[-1] > 5000:
                hits.append(ms)
            if len(hits) == 1:
                break
    return hits


def _pick_hook(product_name: str, tagline: str, rank: int = 0) -> str:
    bank = HOOK_BANK_RANKED[rank - 1] if 1 <= rank <= len(HOOK_BANK_RANKED) else HOOK_BANK_GENERIC
    return random.choice(bank)


def _generate_copy(product: dict, hook: str, script: str = "") -> str:
    import re as _re
    name_slug = _re.sub(r"[^a-z0-9]", "", product["name"].lower())
    description = (product.get("description") or "")[:200]
    features_raw = product.get("features") or product.get("tagline", "")
    script_excerpt = script[:150] if script else ""
    try:
        raw = invoke_text(COPY_PROMPT.format(
            name=product["name"],
            tagline=product["tagline"],
            description=description,
            features=features_raw,
            script_excerpt=script_excerpt,
            productslug=name_slug,
        ))
        if "</reasoning>" in raw:
            raw = raw[raw.index("</reasoning>") + len("</reasoning>"):].strip()
        copy = raw.strip()
        # Strip any emojis that slipped through
        copy = _re.sub(r'[^\x00-\x7F#\w\s.,!?\'"-]', '', copy).strip()
        # Ensure at least 5 hashtags
        hashtags = _re.findall(r"#\w+", copy)
        if len(hashtags) < 5:
            extra = ["#aitools", "#productivity", "#tech", "#saas", f"#{name_slug}"]
            for tag in extra:
                if tag not in copy and len(_re.findall(r"#\w+", copy)) < 5:
                    copy += f" {tag}"
        return copy
    except Exception:
        return f"This tool {product['tagline'].lower()}\n\n#ai #tools #aitools #productivity #{name_slug}"


def _download_ph_assets(product: dict, out_dir: str) -> dict:
    """
    Download PH media assets. All media from PH API are images (video type is also a JPEG thumbnail).
    Returns dict with images: list of local paths.
    """
    media = product.get("media") or []
    os.makedirs(os.path.join(out_dir, "assets"), exist_ok=True)

    images = []
    for i, m in enumerate(media):
        url = m.get("url", "")
        # PH API: type="video" is actually a JPEG thumbnail, not a real video
        # All media are images — download them all
        try:
            r, content = fetch_limited(url, MAX_IMAGE_BYTES, 10)
            if r.status_code == 200 and len(content) > 5000:
                ct = r.headers.get("content-type", "")
                ext = ".jpg" if "jpeg" in ct or url.lower().rstrip("?auto=format").endswith((".jpg", ".jpeg")) else ".png"
                path = os.path.join(out_dir, "assets", f"ph_img_{i}{ext}")
                with open(path, "wb") as f:
                    f.write(content)
                images.append(path)
        except Exception:
            continue

    # Fallback to thumbnail if no images
    if not images:
        thumb_url = (product.get("thumbnail") or {}).get("url")
        if thumb_url:
            try:
                r, content = fetch_limited(thumb_url, MAX_IMAGE_BYTES, 10)
                if r.status_code == 200:
                    path = os.path.join(out_dir, "assets", "ph_thumb.jpg")
                    with open(path, "wb") as f:
                        f.write(content)
                    images.append(path)
            except Exception:
                pass

    print(f"   🖼️  PH assets: {len(images)} images")
    return {"images": images, "video": None}


def _build_ph_scenes(product: dict, ph_assets: dict, out_dir: str) -> list[dict]:
    """
    Build scene dicts from PH assets.
    Returns list of scenes to replace the recording-based demo scenes.
    """
    images = ph_assets["images"]
    video = ph_assets["video"]
    scenes = []
    topics = [t["node"]["name"] for t in (product.get("topics") or {}).get("edges", [])][:4]
    votes = product.get("votesCount", 0)
    comments = product.get("commentsCount", 0)

    # Copy assets to remotion public
    remote_images = []
    for i, img_path in enumerate(images):
        ext = os.path.splitext(img_path)[1]
        fname = f"ph_img_{i}{ext}"
        shutil.copy2(img_path, os.path.join(REMOTION_PUBLIC, fname))
        remote_images.append(f"http://localhost:19876/{fname}")

    remote_video = None
    if video:
        shutil.copy2(video, os.path.join(REMOTION_PUBLIC, "ph_video.mp4"))
        remote_video = "http://localhost:19876/ph_video.mp4"

    # Scene 1 (demo slot): video if available, else first 2 images
    if remote_video:
        scenes.append({
            "id": 200, "type": "ph_media",
            "duration_s": 10.0, "text_overlay": "SEE IT IN ACTION",
            "caption": "", "icon": None, "meme_path": None, "gif_url": None, "clip_url": None,
            "media_type": "video", "media_url": remote_video,
            "images": [], "votes_count": votes, "comments_count": comments, "topics": topics,
        })
    elif remote_images:
        scenes.append({
            "id": 200, "type": "ph_media",
            "duration_s": max(9.0, len(remote_images[:5]) * 4.0), "text_overlay": "SEE IT IN ACTION",
            "caption": "", "icon": None, "meme_path": None, "gif_url": None, "clip_url": None,
            "media_type": "images", "media_url": None,
            "images": remote_images[:5], "votes_count": votes, "comments_count": comments, "topics": topics,
        })

    return scenes


def _sync_scenes_to_voice(
        scenes: list, captions: list, voice_dur: float):
    """
    Assign scene durations based on real WordBoundary timestamps.
    Voiced scenes (intro, demo, feature, demo_2) each get exactly the time
    the TTS spends speaking their portion of the script — derived by splitting
    the voiceover words across scenes in order.
    Non-voiced scenes (meme_transition, outro) keep their fixed durations.
    """
    from script_generator import DURATIONS

    # Apply fixed durations first (will be overwritten for voiced scenes below)
    for s in scenes:
        if s.get("type") in DURATIONS:
            s["duration_s"] = DURATIONS[s["type"]]

    voiced_types = ("intro", "ph_media", "feature")
    voiced_scenes = [s for s in scenes if s.get("type") in voiced_types]
    if not voiced_scenes or not captions:
        return

    # Total voiced words in the TTS stream
    total_tokens = len(captions)
    if total_tokens == 0:
        return

    # Distribute tokens proportionally by target duration (more reliable than caption word count)
    # Use duration_s as weight — scenes that should last longer get more tokens
    target_durs = [s.get("duration_s", 3.0) for s in voiced_scenes]
    total_target = sum(target_durs)

    token_idx = 0
    for i, scene in enumerate(voiced_scenes):
        is_last = i == len(voiced_scenes) - 1
        if is_last:
            scene_tokens = captions[token_idx:]
        else:
            n_tokens = max(1, round(target_durs[i] / total_target * total_tokens))
            scene_tokens = captions[token_idx: token_idx + n_tokens]
            token_idx += n_tokens

        if not scene_tokens:
            scene["duration_s"] = DURATIONS.get(scene["type"], 3.5)
            continue

        # Duration = from start of first token to end of last token
        t_start = scene_tokens[0]["startMs"] / 1000
        t_end = scene_tokens[-1]["endMs"] / 1000
        raw_dur = max(t_end - t_start, 1.0)

        # Add a small buffer so the screen doesn't cut away mid-word
        buffer = 0.5 if scene["type"] == "ph_media" else 0.2
        scene["duration_s"] = round(raw_dur + buffer, 1)

    # Cap feature scenes to max 3 — remove 4th+ features
    feature_scenes = [s for s in scenes if s.get("type") == "feature"]
    if len(feature_scenes) > 3:
        keep = set(id(s) for s in feature_scenes[:3])
        scenes[:] = [s for s in scenes if s.get("type") != "feature" or id(s) in keep]

    # Clamp intro to exactly 3s after sync
    for s in voiced_scenes:
        if s.get("type") == "intro":
            s["duration_s"] = 3.0
        elif s.get("type") == "feature":
            s["duration_s"] = min(max(s["duration_s"], 3.5), 5.0)  # 3.5-5s range

    # Minimum durations for other scene types
    min_dur = {"ph_media": 6.0, "feature": 3.5}
    # Hard cap ph_media to avoid it consuming all voiceover budget
    for s in voiced_scenes:
        if s.get("type") == "ph_media":
            s["duration_s"] = min(s["duration_s"], 10.0)
    for s in voiced_scenes:
        t = s.get("type", "")
        if t in min_dur:
            s["duration_s"] = max(s["duration_s"], min_dur[t])

    # Extend outro if voiceover is longer than total scene duration
    total_scene_dur = sum(s.get("duration_s", 2) for s in scenes)
    if voice_dur > total_scene_dur:
        gap = voice_dur - total_scene_dur + 0.5  # 0.5s buffer after voice ends
        outro = next((s for s in scenes if s.get("type") == "outro"), None)
        if outro:
            outro["duration_s"] = round(outro["duration_s"] + gap, 1)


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

    # Download site video clips — only for physical products (not software)
    video_urls = scraped.get("video_urls", [])
    site_clips = []
    if video_urls and scraped.get("is_physical", False):
        print(f"   🎬  Found {len(video_urls)} site video(s), downloading clips...")
        site_clips = _download_site_videos(video_urls, out_dir)

    with open(os.path.join(out_dir, "scraped.json"), "w") as f:
        json.dump(scraped, f, indent=2, ensure_ascii=False)
    print(f"   {len(scraped['headings'])} headings | {len(scraped.get('structure', []))} sections | {len(site_clips)} clips")

    # 1.5. Check for inner page early — determines script length
    # 2. Script + scenes (always single-page: no second recording)
    print("\n[2/6] 🤖 Generating script + scenes...")
    composition = generate(product, scraped, has_second_page=False)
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
                    "clip_url": clip_fname,
                })
            print(f"   ✅  {len(site_clips)} site clip(s) inserted")

    # Download PH assets and build scenes (replaces screen recording)
    ph_assets = _download_ph_assets(product, out_dir)
    ph_scenes = _build_ph_scenes(product, ph_assets, out_dir)
    # Replace demo scene(s) with PH media scenes
    demo_idx = next((i for i, s in enumerate(composition["scenes"]) if s.get("type") == "demo"), None)
    if demo_idx is not None and ph_scenes:
        composition["scenes"][demo_idx:demo_idx+1] = [s for s in ph_scenes if s["id"] == 200]
    # Append gallery scene after features


    # Add outro
    composition["scenes"].append({
        "id": 999, "type": "outro", "duration_s": 2.0,
        "text_overlay": "FOLLOW FOR MORE", "caption": "",
        "icon": None, "meme_path": None,
    })

    total_s = sum(s.get("duration_s", 5) for s in composition["scenes"])
    print(f"   {len(composition['script'].split())} words | {len(composition['scenes'])} scenes | {total_s:.0f}s")

    # 3. Voiceover
    print("\n[3/6] 🎙️  Generating voiceover (Edge TTS)...")
    voice_path = os.path.join(out_dir, "voiceover.mp3")
    voice_result, voice_captions, _signoff = generate_voiceover(composition["script"], voice_path)

    if voice_result:
        voice_dur = get_voiceover_duration(voice_result)
        shutil.copy2(voice_result, os.path.join(REMOTION_PUBLIC, "voiceover.mp3"))
        if voice_captions:
            composition["captions"] = voice_captions
            print(f"   ✅  SRT-synced captions: {len(voice_captions)} tokens")
        # Sync scene durations to voiceover: each scene lasts until its caption words are done
        if voice_captions:
            _sync_scenes_to_voice(composition["scenes"], voice_captions, voice_dur)
        else:
            non_outro = [s for s in composition["scenes"] if s.get("type") not in ("outro", "meme_transition", "ph_gallery", "demo")]
            non_outro_s = sum(s.get("duration_s", 5) for s in non_outro)
            if non_outro_s > 0:
                scale_s = voice_dur / non_outro_s
                for scene in non_outro:
                    scene["duration_s"] = round(scene["duration_s"] * scale_s, 1)
        total_s = sum(s.get("duration_s", 5) for s in composition["scenes"])
        print(f"   Scenes synced to voiceover: {total_s:.1f}s total")
    else:
        voice_result = None

    with open(os.path.join(out_dir, "composition.json"), "w") as f:
        json.dump(composition, f, indent=2, ensure_ascii=False)

    # 4. Meme transition — PNG + Giphy GIF + Pexels clip
    print("\n[4/6] 😂  Fetching meme media...")
    meme_path_local = os.path.join(out_dir, "assets", "meme_intro.png")
    meme_result = fetch_intro_meme(product["name"], meme_path_local)
    media_info = fetch_meme_media(product["name"], out_dir, REMOTION_PUBLIC)
    meme_filename = None
    if meme_result:
        shutil.copy2(meme_result, os.path.join(REMOTION_PUBLIC, "meme_intro.png"))
        meme_filename = "meme_intro.png"
    # Prefer Giphy GIF or Pexels clip over static PNG if available
    gif_url = media_info.get("gif_url")  # e.g. "reaction.gif"
    clip_url = media_info.get("clip_url")  # e.g. "reaction_clip.mp4"
    intro_idx = next((i for i, s in enumerate(composition["scenes"]) if s.get("type") == "intro"), None)
    if intro_idx is not None and (meme_filename or gif_url or clip_url):
        composition["scenes"].insert(intro_idx + 1, {
            "id": 998, "type": "meme_transition", "duration_s": 3.0,
            "text_overlay": "", "caption": "", "icon": None,
            "meme_path": meme_filename,
            "gif_url": gif_url,
            "clip_url": None,  # meme_transition never shows stock clip
        })
        sources = [x for x in [meme_filename, gif_url, clip_url] if x]
        print(f"   ✅  Meme transition: {sources}")
    for scene in composition["scenes"]:
        if "meme_path" not in scene: scene["meme_path"] = None
        if "gif_url" not in scene: scene["gif_url"] = None
        if "clip_url" not in scene: scene["clip_url"] = None

    # No recording — using PH assets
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
    faah_moments = _find_faah_moments(composition.get("captions", []))
    if faah_moments:
        print(f"   💥  FAAH moments: {faah_moments}ms")
    final_video = build_and_render(
        slug, None, composition, product, out_dir, assets_dir,
        voiceover_path=voice_result, sfx_url=sfx_url, signoff_url=None,
        faah_moments=faah_moments,
    )
    size_mb = os.path.getsize(final_video) / 1024 / 1024
    print(f"\n✅ Done! {final_video} ({size_mb:.1f}MB)")

    # Generate hook + copy.md
    hook = _pick_hook(product["name"], product["tagline"])
    copy_text = _generate_copy(product, hook, script=composition.get("script", ""))

    with open(os.path.join(out_dir, "script.md"), "w") as f:
        f.write(f"# {product['name']}\n\n**Tagline:** {product['tagline']}\n\n")
        f.write(f"## Voiceover Script\n\n{composition['script']}\n")

    with open(os.path.join(out_dir, "copy.md"), "w") as f:
        f.write(f"# TikTok/Reels Copy — {product['name']}\n\n")
        f.write(f"## Hook (first 1.5s overlay)\n\n> {hook}\n\n")
        f.write(f"## Post Caption\n\n{copy_text}\n\n")
        f.write(f"## Product URL\n\n{product.get('website', '')}\n")

    print(f"📝 script.md + copy.md saved")


def run_for_product(product: dict, rank: int = 0, keep_files: bool = True, force_color: str | None = None) -> tuple[str, str]:
    """
    Run the full pipeline for a specific product.
    rank: 1-6 position on PH (used for hook selection). 0 = unknown.
    keep_files: if False, removes the output directory after returning paths
                (caller should read/send the file before it gets cleaned up).
    Returns (video_path, copy_text).
    """
    print(f"\n🚀 [{rank or '?'}] {product['name']} — {product['tagline']}")

    slug = slugify(product["name"])
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(VIDEOS_BASE, f"{slug}_{timestamp}")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.join(out_dir, "assets"), exist_ok=True)

    _copy_static_assets()

    # 1. Scrape
    scraped = scrape(product["website"], out_dir)
    thumb_path = _download_thumbnail(product, out_dir)
    if force_color:
        # Use the pre-assigned unique color for this batch
        primary = force_color
        secondary = scraped.get("secondary_color", "#A855F7")
        scraped["accent_color"] = primary
    elif thumb_path and os.path.exists(thumb_path):
        primary, secondary = extract_dominant_color(thumb_path)
        scraped["accent_color"] = primary
        scraped["secondary_color"] = secondary
    else:
        primary = scraped.get("accent_color", "#6366F1")
        secondary = "#A855F7"

    # 1.5. Check for inner page early — determines script length
    # 2. Script (always single-page: no second recording)
    composition = generate(product, scraped, has_second_page=False)
    composition["brand"]["primary_color"] = primary
    composition["brand"]["secondary_color"] = secondary
    composition["accent_color"] = primary
    composition["secondary_color"] = secondary
    # Download PH assets and build scenes
    ph_assets = _download_ph_assets(product, out_dir)
    ph_scenes = _build_ph_scenes(product, ph_assets, out_dir)
    demo_idx = next((i for i, s in enumerate(composition["scenes"]) if s.get("type") == "demo"), None)
    if demo_idx is not None and ph_scenes:
        composition["scenes"][demo_idx:demo_idx+1] = [s for s in ph_scenes if s["id"] == 200]


    composition["scenes"].append({
        "id": 999, "type": "outro", "duration_s": 2.0,
        "text_overlay": "FOLLOW FOR MORE", "caption": "",
        "icon": None, "meme_path": None,
    })

    # 3. Voiceover
    voice_path = os.path.join(out_dir, "voiceover.mp3")
    voice_result, voice_captions, _signoff = generate_voiceover(composition["script"], voice_path)
    if voice_result:
        voice_dur = get_voiceover_duration(voice_result)
        shutil.copy2(voice_result, os.path.join(REMOTION_PUBLIC, "voiceover.mp3"))
        if voice_captions:
            composition["captions"] = voice_captions
        if voice_captions:
            _sync_scenes_to_voice(composition["scenes"], voice_captions, voice_dur)
        else:
            non_outro = [s for s in composition["scenes"] if s.get("type") not in ("outro", "meme_transition", "ph_gallery", "demo")]
            non_outro_s = sum(s.get("duration_s", 5) for s in non_outro)
            if non_outro_s > 0:
                for scene in non_outro:
                    scene["duration_s"] = round(scene["duration_s"] * (voice_dur / non_outro_s), 1)

    # 4. Meme
    meme_path_local = os.path.join(out_dir, "assets", "meme_intro.png")
    meme_result = fetch_intro_meme(product["name"], meme_path_local)
    media_info = fetch_meme_media(product["name"], out_dir, REMOTION_PUBLIC)
    meme_filename = None
    if meme_result:
        shutil.copy2(meme_result, os.path.join(REMOTION_PUBLIC, "meme_intro.png"))
        meme_filename = "meme_intro.png"
    gif_url = media_info.get("gif_url")
    intro_idx = next((i for i, s in enumerate(composition["scenes"]) if s.get("type") == "intro"), None)
    if intro_idx is not None and (meme_filename or gif_url):
        composition["scenes"].insert(intro_idx + 1, {
            "id": 998, "type": "meme_transition", "duration_s": 3.0,
            "text_overlay": "", "caption": "", "icon": None,
            "meme_path": meme_filename, "gif_url": gif_url, "clip_url": None,
        })
    for scene in composition["scenes"]:
        if "meme_path" not in scene: scene["meme_path"] = None
        if "gif_url" not in scene: scene["gif_url"] = None
        if "clip_url" not in scene: scene["clip_url"] = None

    # 5. Record
    real_url = resolve_url(product["website"])
    print("\n[5/6] 🎬 Recording...")
    # No recording — using PH assets
    video_path = None

    # SFX
    sfx_path = os.path.join(out_dir, "assets", "outro_sfx.mp3")
    sfx_result = download_outro_sfx(sfx_path)
    sfx_url = None
    if sfx_result:
        shutil.copy2(sfx_result, os.path.join(REMOTION_PUBLIC, "outro_sfx.mp3"))
        sfx_url = "http://localhost:19876/outro_sfx.mp3"

    # 6. Render
    assets_dir = os.path.join(out_dir, "assets")
    faah_moments = _find_faah_moments(composition.get("captions", []))
    final_video = build_and_render(
        slug, None, composition, product, out_dir, assets_dir,
        voiceover_path=voice_result, sfx_url=sfx_url, signoff_url=None,
        is_product_of_day=(rank == 1),
        faah_moments=faah_moments,
    )

    # Copy text
    hook = _pick_hook(product["name"], product["tagline"], rank)
    copy_text = _generate_copy(product, hook, script=composition.get("script", ""))

    if not keep_files:
        try:
            shutil.rmtree(out_dir, ignore_errors=True)
        except Exception:
            pass
        return final_video, copy_text

    copy_path = os.path.join(out_dir, "copy.md")
    with open(copy_path, "w") as f:
        f.write(f"# TikTok/Reels Copy \u2014 {product['name']}\n\n")
        f.write(f"## Hook\n\n> {hook}\n\n## Caption\n\n{copy_text}\n")

    return final_video, copy_text


if __name__ == "__main__":
    run()
