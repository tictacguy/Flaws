import os
import json
import shutil
import subprocess
import threading
import http.server
import socketserver
import socket
import time

from remotion_codegen import generate_feature_infographic, fix_infographic

REMOTION_PROJECT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "flaws-remotion"))
FALLBACK_TSX = os.path.join(REMOTION_PROJECT, "src", "VideoCompositionFallback.tsx")
INFOGRAPHIC_TSX = os.path.join(REMOTION_PROJECT, "src", "FeatureInfographic.tsx")
INFOGRAPHIC_FALLBACK = INFOGRAPHIC_TSX  # placeholder is already the fallback
SERVE_PORT = 19876
MAX_FIX_ATTEMPTS = 5


def _get_duration_frames(video_path: str, fps: int = 30) -> int:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        capture_output=True, text=True, check=True,
    )
    return int(float(r.stdout.strip()) * fps)


def _serve_dir(directory: str, port: int):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)
        def log_message(self, *a):
            pass
    for p in [port, port + 1, port + 2]:
        try:
            server = socketserver.TCPServer(("", p), Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            for _ in range(20):
                try:
                    s = socket.create_connection(("127.0.0.1", p), timeout=0.5)
                    s.close()
                    break
                except OSError:
                    time.sleep(0.1)
            return server, p
        except OSError:
            continue
    raise RuntimeError("No free port found")


def _convert_to_mp4(webm: str, mp4: str, trim_s: float = 0.0):
    subprocess.run(
        ["ffmpeg", "-ss", str(trim_s), "-i", webm,
         "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18",
         "-c:a", "aac", mp4, "-y"],
        check=True, capture_output=True,
    )


def _to_remotion_captions(captions: list) -> list:
    """
    Convert chunk captions to word-level Caption tokens.
    Each token after the first in a chunk gets a leading space,
    matching the Remotion createTikTokStyleCaptions contract.
    Strips trailing punctuation that causes '.it' artifacts.
    """
    result = []
    for cap in captions:
        start = cap.get("start_ms", cap.get("startMs", 0))
        end = cap.get("end_ms", cap.get("endMs", start + 1000))
        text = cap.get("text", "")

        # If already word-level token (short text, has startMs), pass through
        if "startMs" in cap and len(text.split()) <= 2:
            result.append({
                "text": cap["text"],
                "startMs": cap["startMs"],
                "endMs": cap["endMs"],
                "timestampMs": cap.get("timestampMs", cap["startMs"]),
                "confidence": cap.get("confidence", 1.0),
            })
            continue

        words = text.split()
        if not words:
            continue
        dur = end - start
        wd = dur / len(words)
        for i, word in enumerate(words):
            s = start + i * wd
            e = start + (i + 1) * wd
            # First word: no leading space. Others: leading space.
            token_text = word if i == 0 else f" {word}"
            result.append({
                "text": token_text,
                "startMs": round(s),
                "endMs": round(e),
                "timestampMs": round(s),
                "confidence": 1.0,
            })
    return result


def _write_root(project_dir: str):
    root = (
        'import { Composition } from "remotion";\n'
        'import { VideoComposition, videoSchema, calculateMetadata } from "./VideoComposition";\n\n'
        'export const RemotionRoot: React.FC = () => (\n'
        '  <Composition\n'
        '    id="VideoComposition"\n'
        '    component={VideoComposition}\n'
        '    calculateMetadata={calculateMetadata}\n'
        '    schema={videoSchema}\n'
        '    width={1080}\n'
        '    height={1920}\n'
        '    defaultProps={{\n'
        '      src: "",\n'
        '      captions: [],\n'
        '      productName: "Product",\n'
        '      tagline: "Tagline",\n'
        '      primaryColor: "#6366F1",\n'
        '      secondaryColor: "#A855F7",\n'
        '      durationInFrames: 900,\n'
        '      scenes: [],\n'
        '      thumbnailUrl: "",\n'
        '      sfxUrl: "",\n'
        '      signoffUrl: "",\n'
        '      isProductOfDay: false,\n'
        '      faahMoments: [],\n'
        '    }}\n'
        '  />\n'
        ');\n'
    )
    with open(os.path.join(project_dir, "src", "Root.tsx"), "w") as f:
        f.write(root)


def _render(project_dir: str, out_mp4: str, props: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["npx", "remotion", "render", "src/index.ts", "VideoComposition",
         out_mp4, "--props", json.dumps(props), "--log", "error",
         "--gl", "angle", "--timeout", "120000"],
        cwd=project_dir, capture_output=True, text=True,
    )


def _extract_error(stderr: str) -> str:
    """Extract the most useful error line from Remotion stderr."""
    for line in stderr.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        # Ignore known non-fatal Remotion warnings
        if any(skip in stripped for skip in [
            "node_modules", "ProtocolError", "puppeteer", "closeTarget",
            "Was not able to close", "BrokenPipe", "ECONNRESET",
        ]):
            continue
        if any(k in stripped for k in ["Error", "TypeError", "Cannot", "undefined", "is not a function", "is not defined"]):
            return stripped
    return ""


def _try_render_with_fix(comp_path: str, props: dict, out_mp4: str) -> bool:
    """Try rendering, fix errors iteratively up to MAX_FIX_ATTEMPTS. Returns True on success."""
    with open(comp_path) as f:
        current_code = f.read()

    last_error = ""
    for attempt in range(MAX_FIX_ATTEMPTS + 1):
        result = _render(REMOTION_PROJECT, out_mp4, props)
        if result.returncode == 0:
            if attempt > 0:
                print(f"   ✅  Fixed after {attempt} attempt(s)!")
            else:
                print("   ✅  Coding model component rendered successfully!")
            return True

        error = _extract_error(result.stderr)
        if not error:
            error = result.stderr[-200:].strip()

        # Stop if same error repeats (model is stuck)
        if error and error == last_error and attempt > 0:
            print(f"   ⚠️  Same error repeating, stopping fix loop")
            break
        last_error = error

        if attempt < MAX_FIX_ATTEMPTS:
            print(f"   🔧  Fix attempt {attempt + 1}/{MAX_FIX_ATTEMPTS}: {error[:90]}")
            fixed_code = fix_infographic(current_code, error, attempt)
            if fixed_code == current_code:
                print("   ⚠️  Model returned same code, stopping fix loop")
                break
            current_code = fixed_code
            with open(comp_path, "w") as f:
                f.write(current_code)
        else:
            print(f"   ⚠️  All fix attempts exhausted. Last error: {error[:100]}")

    return False


def build_and_render(
    product_slug: str,
    video_path: str,
    composition: dict,
    product: dict,
    output_dir: str,
    assets_dir: str,
    voiceover_path: str | None = None,
    sfx_url: str | None = None,
    signoff_url: str | None = None,
    is_product_of_day: bool = False,
    faah_moments: list | None = None,
) -> str:
    public_dir = os.path.join(REMOTION_PROJECT, "public")
    os.makedirs(public_dir, exist_ok=True)

    # Convert recording to HD mp4
    dest_mp4 = os.path.join(public_dir, "recording.mp4")
    if video_path and os.path.exists(video_path):
        print("   🔄  Converting recording to HD mp4...")
        _convert_to_mp4(video_path, dest_mp4)
    # durationInFrames = voiceover duration + outro duration
    # Voiceover ends exactly when outro starts
    _scenes = composition.get("scenes", [])
    _outro_s = sum(s.get("duration_s", 4) for s in _scenes if s.get("type") == "outro")
    _caps = composition.get("captions", [])
    _voice_s = (_caps[-1].get("endMs", 0) / 1000) if _caps else 0
    _non_outro_s = sum(s.get("duration_s", 5) for s in _scenes if s.get("type") not in ("cta", "outro"))
    # durationInFrames: voiced scenes + outro (meme transition is bonus, not counted)
    _voiced_s = sum(s.get("duration_s", 5) for s in _scenes if s.get("type") not in ("cta", "outro", "meme_transition"))
    # Total video = sum of all scenes
    scene_frames = int(sum(s.get("duration_s", 2) for s in _scenes) * 30)
    # Ensure durationInFrames covers all caption timestamps + 1s buffer
    # so subtitle Sequences never fall outside the video
    caps_end_frames = int((_caps[-1].get("endMs", 0) / 1000 + 1.0) * 30) if _caps else 0
    duration_frames = max(scene_frames, caps_end_frames)

    # Copy product assets to public
    if os.path.isdir(assets_dir):
        for i, fname in enumerate(sorted(os.listdir(assets_dir))[:8]):
            ext = os.path.splitext(fname)[1].lower()
            if ext in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
                shutil.copy2(
                    os.path.join(assets_dir, fname),
                    os.path.join(public_dir, f"asset_{i}{ext}"),
                )

    # Copy product_of_the_day SVG if needed
    if is_product_of_day:
        svg_src = os.path.join(os.path.dirname(__file__), "static", "product_of_the_day.svg")
        if os.path.exists(svg_src):
            shutil.copy2(svg_src, os.path.join(public_dir, "product_of_the_day.svg"))

    # Always copy Voicy_FAAH.mp3 from static — needed when faahMoments is non-empty
    faah_src = os.path.join(os.path.dirname(__file__), "static", "Voicy_FAAH.mp3")
    if os.path.exists(faah_src):
        shutil.copy2(faah_src, os.path.join(public_dir, "Voicy_FAAH.mp3"))

    # Generate component via coding model
    # Always use fallback for main composition
    comp_path = os.path.join(REMOTION_PROJECT, "src", "VideoComposition.tsx")
    shutil.copy2(FALLBACK_TSX, comp_path)


    # Coding model generates ONLY the FeatureInfographic
    print("   📋  Using fixed infographic templates (5 variants)...")
    infographic_path = os.path.join(REMOTION_PROJECT, "src", "FeatureInfographic.tsx")

    _write_root(REMOTION_PROJECT)
    brand = composition.get("brand", {})
    server, port = _serve_dir(public_dir, SERVE_PORT)

    props = {
        "src": f"http://localhost:{port}/recording.mp4",
        "captions": _to_remotion_captions(composition["captions"]),
        "productName": product["name"],
        "tagline": product["tagline"],
        "primaryColor": brand.get("primary_color", "#6366F1"),
        "secondaryColor": brand.get("secondary_color", "#A855F7"),
        "durationInFrames": duration_frames,
        "scenes": [s for s in composition.get("scenes", []) if s.get("type") != "cta"],
        "thumbnailUrl": f"http://localhost:{port}/thumbnail.jpg" if os.path.exists(os.path.join(public_dir, "thumbnail.jpg")) else "",
        "sfxUrl": sfx_url or "",
        "signoffUrl": signoff_url or "",
        "isProductOfDay": is_product_of_day,
        "faahMoments": faah_moments or [],
    }

    out_mp4 = os.path.join(output_dir, f"{product_slug}.mp4")

    try:
        print("   🎬  Rendering...")
        success = _try_render_with_fix(infographic_path, props, out_mp4)
        if not success:
            print("   🔄  Placeholder infographic fallback...")
            result = _render(REMOTION_PROJECT, out_mp4, props)
            if result.returncode != 0:
                raise RuntimeError("Render failed: " + result.stderr[-1200:])
            print("   ✅  Rendered with placeholder")
    finally:
        server.shutdown()

    # Mix voiceover WITH existing Remotion audio
    # Re-encode voiceover to 44100Hz to fix drift caused by 24kHz->AAC resampling
    if voiceover_path and os.path.exists(voiceover_path):
        _outro_dur = sum(s.get("duration_s", 2) for s in _scenes if s.get("type") == "outro")
        _video_dur = duration_frames / 30.0
        _max_voice = _video_dur - _outro_dur - 0.5  # 0.5s safety margin so voice always ends before video
        # Re-encode with accurate trim (stream copy is imprecise on mp3)
        resampled_voice = voiceover_path.replace(".mp3", "_44k.mp3")
        subprocess.run([
            "ffmpeg", "-i", voiceover_path,
            "-t", str(_max_voice),
            "-ar", "44100", "-ac", "1",
            "-c:a", "libmp3lame", "-b:a", "128k",  # CBR for accurate timing
            "-write_xing", "0",  # disable Xing header (causes VBR seek issues)
            resampled_voice, "-y"
        ], capture_output=True)
        _active_voice = resampled_voice if os.path.exists(resampled_voice) and os.path.getsize(resampled_voice) > 1000 else voiceover_path
        mixed_mp4 = out_mp4.replace(".mp4", "_voiced.mp4")
        result = subprocess.run([
            "ffmpeg", "-i", out_mp4, "-i", _active_voice,
            "-filter_complex",
            "[0:a]aresample=44100[a0];[1:a]aresample=44100[a1];[a0][a1]amix=inputs=2:duration=first:weights=1 1[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-b:a", "192k",
            "-avoid_negative_ts", "make_zero",
            mixed_mp4, "-y",
        ], capture_output=True, text=True)
        if result.returncode == 0:
            os.replace(mixed_mp4, out_mp4)
            print("   🎧  Voiceover mixed into video (44100Hz)")
        else:
            result2 = subprocess.run([
                "ffmpeg", "-i", out_mp4, "-i", _active_voice,
                "-filter_complex", "[1:a]aresample=44100,apad[a]",
                "-map", "0:v:0", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-b:a", "192k",
                "-shortest", mixed_mp4, "-y",
            ], capture_output=True, text=True)
            if result2.returncode == 0:
                os.replace(mixed_mp4, out_mp4)
                print("   🎧  Voiceover mixed (fallback)")

    return out_mp4
