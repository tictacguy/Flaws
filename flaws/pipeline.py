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
     "The most upvoted tool today slaps no cap"],
    # rank 2
    ["This almost beat the #1 spot today and honestly it should have",
     "Second most voted today but lowkey the most useful"],
    # rank 3
    ["Top 3 on Product Hunt today and nobody is talking about it",
     "Third place today but this one hits different"],
    # rank 4
    ["Top 5 on Product Hunt and this one flew under the radar",
     "This tool hit top 5 today and I do not understand why nobody talks about it"],
    # rank 5
    ["Top 5 today and this one is dangerously underrated",
     "If you missed this one today you are actually missing out"],
    # rank 6
    ["This did not win today but it is the one I am actually keeping",
     "Not #1 today but lowkey the most useful thing I tested"],
]
HOOK_BANK_GENERIC = [
    "I do not understand why nobody talks about this",
    "This tool is dangerously underrated",
    "If you work on a pc watch this",
    "Nobody will ever tell you about this tool",
    "This saved me 10 hours a week",
    "Save it before they remove it",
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


def _do_recordings(real_url: str, out_dir: str, composition: dict,
                   meme_filename: str | None, gif_url: str | None,
                   inner_url: str | None = None) -> bool:
    """
    Record homepage + inner page if inner_url is provided.
    Returns True if a second recording was made, False otherwise.
    """
    import subprocess as _sp
    from playwright_recorder import record_inner

    # Always record homepage
    video_path = os.path.join(out_dir, "recording.webm")
    print("   🎬  Recording homepage...")
    record(real_url, video_path)

    if inner_url:
        print(f"   🔗  Inner page found: {inner_url}")
        video_path_2 = os.path.join(out_dir, "recording_2.webm")
        record_inner(inner_url, video_path_2)

        dest_mp4_2 = os.path.join(REMOTION_PUBLIC, "recording_2.mp4")
        _sp.run(["ffmpeg", "-ss", "5", "-i", video_path_2,
                 "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                 "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                 "-c:a", "aac", dest_mp4_2, "-y"],
                check=True, capture_output=True)
        print("   ✅  recording_2.mp4 ready")

        for s in composition["scenes"]:
            if s.get("type") == "demo_2":
                s["clip_url"] = "recording_2.mp4"
        return True
    else:
        print("   📄  No inner page — removing demo_2 scene")
        # Simply remove the demo_2 scene — nothing shown in its place
        composition["scenes"] = [s for s in composition["scenes"] if s.get("type") != "demo_2"]
        return False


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

    voiced_types = ("intro", "demo", "feature", "demo_2")
    voiced_scenes = [s for s in scenes if s.get("type") in voiced_types]
    if not voiced_scenes or not captions:
        return

    # Total voiced words in the TTS stream
    total_tokens = len(captions)
    if total_tokens == 0:
        return

    # Distribute tokens proportionally by caption word count
    # This maps each scene to a slice of the captions list
    word_counts = [max(1, len(s.get("caption", "").split())) for s in voiced_scenes]
    total_words = sum(word_counts)

    token_idx = 0
    for i, scene in enumerate(voiced_scenes):
        is_last = i == len(voiced_scenes) - 1
        if is_last:
            # Last voiced scene gets all remaining tokens
            scene_tokens = captions[token_idx:]
        else:
            n_tokens = max(1, round(word_counts[i] / total_words * total_tokens))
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
        buffer = 0.4 if scene["type"] in ("demo", "demo_2") else 0.2
        scene["duration_s"] = round(raw_dur + buffer, 1)

    # Clamp intro to exactly 3s after sync
    for s in voiced_scenes:
        if s.get("type") == "intro":
            s["duration_s"] = 3.0

    # Minimum durations for other scene types
    min_dur = {"demo": 8.0, "feature": 3.0, "demo_2": 8.0}
    for s in voiced_scenes:
        t = s.get("type", "")
        if t in min_dur:
            s["duration_s"] = max(s["duration_s"], min_dur[t])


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
    from playwright_recorder import find_inner_page as _find_inner
    _real_url_early = resolve_url(product["website"])
    _inner_url_early = _find_inner(_real_url_early)
    has_second_page = _inner_url_early is not None
    print(f"   🔗  Inner page: {_inner_url_early}" if has_second_page else "   📄  No inner page — generating shorter script")

    # 2. Script + scenes
    print("\n[2/6] 🤖 Generating script + scenes...")
    composition = generate(product, scraped, has_second_page=has_second_page)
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
            non_outro = [s for s in composition["scenes"] if s.get("type") not in ("outro", "meme_transition")]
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

    print(f"\n[5/6] 🎬 Recording...")
    real_url = resolve_url(product["website"])
    video_path = os.path.join(out_dir, "recording.webm")
    _do_recordings(real_url, out_dir, composition, meme_filename, gif_url, inner_url=_inner_url_early)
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
        slug, video_path, composition, product, out_dir, assets_dir,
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


def run_for_product(product: dict, rank: int = 0, keep_files: bool = True) -> tuple[str, str]:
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
    if thumb_path and os.path.exists(thumb_path):
        primary, secondary = extract_dominant_color(thumb_path)
        scraped["accent_color"] = primary
        scraped["secondary_color"] = secondary
    else:
        primary = scraped.get("accent_color", "#6366F1")
        secondary = "#A855F7"

    # 1.5. Check for inner page early — determines script length
    from playwright_recorder import find_inner_page as _find_inner
    _real_url_early = resolve_url(product["website"])
    _inner_url_early = _find_inner(_real_url_early)
    has_second_page = _inner_url_early is not None
    print(f"   🔗  Inner page: {_inner_url_early}" if has_second_page else "   📄  No inner page — generating shorter script")

    # 2. Script
    composition = generate(product, scraped, has_second_page=has_second_page)
    composition["brand"]["primary_color"] = primary
    composition["brand"]["secondary_color"] = secondary
    composition["accent_color"] = primary
    composition["secondary_color"] = secondary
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
            non_outro = [s for s in composition["scenes"] if s.get("type") not in ("outro", "meme_transition")]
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
    video_path = os.path.join(out_dir, "recording.webm")
    _do_recordings(real_url, out_dir, composition, meme_filename, gif_url, inner_url=_inner_url_early)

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
        slug, video_path, composition, product, out_dir, assets_dir,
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
