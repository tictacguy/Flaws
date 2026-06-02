import os
import asyncio
import subprocess
import re

VOICE = "en-US-AndrewNeural"


def _parse_srt_time(t: str) -> int:
    """Convert SRT timestamp HH:MM:SS,mmm to milliseconds."""
    h, m, rest = t.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600000 + int(m) * 60000 + int(s) * 1000 + int(ms)


def _srt_to_captions(srt: str) -> list[dict]:
    """
    Parse SRT into word-level Caption tokens with accurate timing.
    Each sentence from SRT gets its words distributed uniformly within the sentence window.
    First word of each sentence: no leading space (new subtitle page).
    Other words: leading space.
    """
    result = []
    blocks = re.split(r"\n\n+", srt.strip())

    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue
        # Line 0: index, Line 1: timestamps, Line 2+: text
        try:
            times = lines[1].split(" --> ")
            start_ms = _parse_srt_time(times[0].strip())
            end_ms = _parse_srt_time(times[1].strip())
        except Exception:
            continue

        text = " ".join(lines[2:]).strip()
        words = text.split()
        if not words:
            continue

        dur = end_ms - start_ms
        word_dur = dur / len(words)

        for i, word in enumerate(words):
            ws = start_ms + int(i * word_dur)
            we = start_ms + int((i + 1) * word_dur)
            # First word of sentence: no leading space → new subtitle page
            token = word if i == 0 else f" {word}"
            result.append({
                "text": token,
                "startMs": ws,
                "endMs": we,
                "timestampMs": ws,
                "confidence": 1.0,
            })

    return result


SIGNOFF_PHRASES = [
    "ToolsWhisper out",
    "your boy ToolsWhisper",
    "ToolsWhisper, saving",
    "that is all from ToolsWhisper",
    "that's all from ToolsWhisper",
    "stay sharp, ToolsWhisper",
    "ToolsWhisper signing off",
]


def _split_at_signoff(script: str) -> tuple[str, str]:
    """Split script into (main_body, signoff). Returns (full_script, '') if no signoff found."""
    for phrase in SIGNOFF_PHRASES:
        idx = script.lower().find(phrase.lower())
        if idx > 0:
            return script[:idx].rstrip(), script[idx:]
    return script, ""


async def _tts_to_bytes(text: str) -> tuple[bytes, list]:
    """Generate TTS audio and word-level captions with punctuation restored."""
    import edge_tts
    tts = edge_tts.Communicate(text, voice=VOICE, rate="+8%", boundary="WordBoundary")
    word_events = []
    chunks = []
    async for chunk in tts.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            word_events.append(chunk)
    audio = b"".join(chunks)

    if not word_events:
        # Fallback to SRT
        tts2 = edge_tts.Communicate(text, voice=VOICE, rate="+8%")
        submaker2 = edge_tts.SubMaker()
        async for chunk in tts2.stream():
            if chunk["type"] != "audio":
                submaker2.feed(chunk)
        return audio, _srt_to_captions(submaker2.get_srt())

    # Restore punctuation: match TTS tokens (no punct) back to script words (with punct)
    # Split original text preserving punctuation attached to words
    import re as _re
    script_tokens = _re.findall(r"[\w']+[.,!?;:]*|[.,!?;:]+", text)
    # Filter to just word-tokens (skip standalone punctuation)
    script_words = [t for t in script_tokens if _re.search(r"[a-zA-Z0-9']", t)]

    captions = []
    for i, w in enumerate(word_events):
        start_ms = w["offset"] // 10000
        end_ms = start_ms + w["duration"] // 10000
        # Use the script word (with punctuation) if we can match it
        word_with_punct = script_words[i] if i < len(script_words) else w["text"]

        prev_end_ms = (word_events[i-1]["offset"] // 10000 + word_events[i-1]["duration"] // 10000) if i > 0 else 0
        prev_word = (script_words[i-1] if i > 0 and i-1 < len(script_words) else "").rstrip()
        is_new_sentence = (
            i == 0
            or (start_ms - prev_end_ms) > 300
            or prev_word[-1:] in ".!?"
        )
        token = word_with_punct if is_new_sentence else f" {word_with_punct}"
        captions.append({
            "text": token,
            "startMs": start_ms,
            "endMs": end_ms,
            "timestampMs": start_ms,
            "confidence": 1.0,
        })
    return audio, captions


async def _generate(script: str, mp3_path: str) -> list[dict]:
    import edge_tts
    main_body = script  # no signoff split - full script as one voiceover
    if False:  # disabled
        # Generate main body and sign-off separately, add 0.8s silence between
        main_audio, main_captions = await _tts_to_bytes(main_body)
        signoff_audio, _signoff_caps = await _tts_to_bytes(signoff)

        # Write parts to temp files and concatenate with ffmpeg
        import tempfile, subprocess as _sp
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f1:
            f1.write(main_audio)
            tmp_main = f1.name
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f2:
            f2.write(signoff_audio)
            tmp_signoff = f2.name

        # Create 0.8s silence mp3
        tmp_silence = tmp_main + "_silence.mp3"
        _sp.run(["ffmpeg", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                 "-t", "0.8", "-q:a", "9", "-acodec", "libmp3lame", tmp_silence, "-y"],
                capture_output=True)

        # Concatenate: main + silence + signoff
        with tempfile.NamedTemporaryFile(mode='w', suffix=".txt", delete=False) as flist:
            flist.write(f"file '{tmp_main}'\nfile '{tmp_silence}'\nfile '{tmp_signoff}'\n")
            tmp_list = flist.name
        _sp.run(["ffmpeg", "-f", "concat", "-safe", "0", "-i", tmp_list,
                 "-c", "copy", mp3_path, "-y"], capture_output=True)
        for f in [tmp_main, tmp_signoff, tmp_silence, tmp_list]:
            try: os.unlink(f)
            except: pass

        # Captions from main body (already word-level from WordBoundary)
        # main_srt is now a list[dict] of captions
        captions = main_captions  # word-level, precise timing
    else:
        audio_bytes, captions = await _tts_to_bytes(script)
        with open(mp3_path, "wb") as f:
            f.write(audio_bytes)

    return captions


def _shift_srt(srt: str, offset_ms: int) -> str:
    """Shift all timestamps in an SRT string by offset_ms milliseconds."""
    import re
    def shift_time(m):
        def to_ms(t):
            h, mn, rest = t.split(":")
            s, ms = rest.split(",")
            return int(h)*3600000 + int(mn)*60000 + int(s)*1000 + int(ms)
        def from_ms(ms):
            h = ms // 3600000; ms %= 3600000
            mn = ms // 60000; ms %= 60000
            s = ms // 1000; ms %= 1000
            return f"{h:02d}:{mn:02d}:{s:02d},{ms:03d}"
        s1 = to_ms(m.group(1)) + offset_ms
        s2 = to_ms(m.group(2)) + offset_ms
        return f"{from_ms(s1)} --> {from_ms(s2)}"
    return re.sub(r"(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})", shift_time, srt)
def generate_voiceover(script: str, output_path: str) -> tuple[str | None, list[dict], str | None]:
    """
    Generate voiceover. Splits main body and sign-off.
    Main body plays over video scenes.
    Sign-off plays over the outro separately.
    Returns (main_mp3, captions, signoff_mp3) — signoff_mp3 may be None.
    """
    try:
        mp3_path = output_path.replace(".wav", ".mp3")
        signoff_path = mp3_path.replace(".mp3", "_signoff.mp3")

        main_body, signoff = _split_at_signoff(script)

        # Generate main body only (no silence/signoff appended)
        main_audio, captions = asyncio.run(_tts_to_bytes(main_body))
        with open(mp3_path, "wb") as f:
            f.write(main_audio)

        # Generate sign-off separately
        signoff_result = None  # signoff removed - full script in main voiceover

        dur = get_voiceover_duration(mp3_path)
        size_kb = os.path.getsize(mp3_path) // 1024
        print(f"   🎙️  Voiceover: {size_kb}KB, {dur:.1f}s, {len(captions)} tokens — {VOICE}")
        if signoff_result:
            so_dur = get_voiceover_duration(signoff_result)
            print(f"   🎙️  Sign-off: {so_dur:.1f}s (plays over outro)")
        return mp3_path, captions, signoff_result
    except Exception as e:
        print(f"   ⚠️  Edge TTS failed: {e}")
        fb = _gtts_fallback(script, output_path)
        return fb, [], None


def _gtts_fallback(script: str, output_path: str) -> str | None:
    try:
        from gtts import gTTS
        mp3_path = output_path.replace(".wav", ".mp3")
        gTTS(text=script, lang="en", slow=False).save(mp3_path)
        print(f"   🎙️  Voiceover (gTTS fallback)")
        return mp3_path
    except Exception as e:
        print(f"   ⚠️  gTTS failed: {e}")
        return None


def get_voiceover_duration(mp3_path: str) -> float:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", mp3_path],
            capture_output=True, text=True, check=True,
        )
        return float(r.stdout.strip())
    except Exception:
        return 0.0
