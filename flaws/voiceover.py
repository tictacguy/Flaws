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


async def _generate(script: str, mp3_path: str) -> list[dict]:
    import edge_tts
    tts = edge_tts.Communicate(script, voice=VOICE, rate="+8%")
    submaker = edge_tts.SubMaker()
    audio_chunks = []

    async for chunk in tts.stream():
        if chunk["type"] == "audio":
            audio_chunks.append(chunk["data"])
        else:
            submaker.feed(chunk)

    with open(mp3_path, "wb") as f:
        for c in audio_chunks:
            f.write(c)

    srt = submaker.get_srt()
    return _srt_to_captions(srt)


def generate_voiceover(script: str, output_path: str) -> tuple[str | None, list[dict]]:
    """
    Generate voiceover with sentence-accurate caption timing.
    Returns (mp3_path, captions) or (None, []).
    """
    try:
        mp3_path = output_path.replace(".wav", ".mp3")
        captions = asyncio.run(_generate(script, mp3_path))
        size_kb = os.path.getsize(mp3_path) // 1024
        dur = get_voiceover_duration(mp3_path)
        print(f"   🎙️  Voiceover: {size_kb}KB, {dur:.1f}s, {len(captions)} tokens — {VOICE}")
        return mp3_path, captions
    except Exception as e:
        print(f"   ⚠️  Edge TTS failed: {e}")
        return _gtts_fallback(script, output_path), []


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
