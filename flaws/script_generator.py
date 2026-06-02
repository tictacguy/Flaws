import json
import re
from bedrock import invoke_text

# Fixed durations schema
DURATIONS = {
    "intro": 2.5,
    "meme_transition": 2.0,
    "demo": 10.0,       # max, sync will fill based on voiceover
    "feature": 3.5,
    "demo_2": 10.0,     # max
    "outro": 2.0,
}

SCRIPT_PROMPT = """You are a Gen Z TikTok creator for a "tool advisor" page. Direct, hype, like texting your bestie.

Write a TikTok voiceover script. Target: ~80-110 words at 2.5 words/sec (~20-28 seconds).
The script covers: intro hook + demo explanation + 2 features + second demo section.
It STOPS before the outro (outro has no voiceover).

Rules:
- Open with: "Hi fellas, today we're reviewing [name]" then immediately a punchy Gen-Z hook
- Gen-Z language: "lowkey", "no cap", "this slaps", "actually insane", "bro", "W tool"
- Be specific — no vague marketing speak
- The script is ONE continuous flow of speech. Features are mentioned naturally mid-sentence, NOT listed.
  BAD: "Feature one is X. Feature two is Y."
  GOOD: "...it does X which is lowkey insane, and on top of that Y is just built different..."
- Mention 2 concrete features with real benefits woven into the narrative, never enumerated
- PRICING: if free/open source mention it in ONE short sentence. If paid, skip the price — just say something like "it has paid plans". Never dwell on pricing.
- NO sign-off, NO closing line, NO CTA
- Flowing conversational prose ONLY — absolutely no lists, no labels, no dashes, no numbering

Product: {name}
Tagline: {tagline}
Description: {description}
Key features: {features}

Generate scenes in this EXACT order and structure:
1. "intro" (2.5s): "Hi fellas, today we're reviewing [name]" + punchy hook — caption = exact voiceover words
2. "demo" (≤10s): site homepage recording — caption = voiceover words spoken while showing homepage
3. "feature" (3.5s): first key feature infographic — caption = 2 SHORT factual sentences about feature 1 only
4. "feature" (3.5s): second key feature infographic — caption = 2 SHORT factual sentences about feature 2 only (DIFFERENT from feature 1)
5. "demo_2" (≤10s): second site page (features/pricing/about) recording — caption = voiceover words spoken here

Each scene needs: duration_s (use exact values above), text_overlay (max 4 words uppercase), caption, icon (lucide name or null).

Respond ONLY with JSON:
{{"script":"full 50-70 word script here","scenes":[{{"id":1,"type":"intro","duration_s":2.5,"text_overlay":"HI FELLAS","caption":"Hi fellas, today we are reviewing {name}. No cap this one slaps.","icon":null}},{{"id":2,"type":"demo","duration_s":8,"text_overlay":"SEE IT LIVE","caption":"...voiceover here...","icon":null}},{{"id":3,"type":"feature","duration_s":3.5,"text_overlay":"FEATURE NAME","caption":"Short fact. Another fact.","icon":"Search"}},{{"id":4,"type":"feature","duration_s":3.5,"text_overlay":"FEATURE 2","caption":"Short fact. Another fact.","icon":"Zap"}},{{"id":5,"type":"demo_2","duration_s":8,"text_overlay":"MORE FEATURES","caption":"...voiceover here...","icon":null}}]}}"""

CAPTION_PROMPT = """Split this voiceover script into word-level caption tokens for TikTok subtitles.
Reading pace: 2.5 words/second. Total duration: {duration_s}s.

Rules:
- Each token = one word WITH its trailing punctuation attached (e.g. "word," not "word" + ",")
- First token of each sentence: NO leading space (creates new subtitle page)
- All other tokens: leading space " word"

Script: {script}

Respond ONLY with JSON array:
[{{"text":"Hi","startMs":0,"endMs":400,"timestampMs":0,"confidence":1.0}},{{"text":" fellas,","startMs":400,"endMs":800,"timestampMs":400,"confidence":1.0}}]"""


def generate(product: dict, scraped: dict) -> dict:
    structure = scraped.get("structure", [])
    features = [s["heading"] for s in structure if s["heading"]][:6] or scraped.get("headings", [])[:6]

    print("   ✍️  Writing script + scenes (text model)...")
    raw = invoke_text(SCRIPT_PROMPT.format(
        name=product["name"],
        tagline=product["tagline"],
        description=(product.get("description") or "")[:300],
        features=features,
    ))
    script_data = _parse_json(raw)

    # Enforce schema
    valid_types = {"intro", "demo", "feature", "demo_2"}
    scenes = [s for s in script_data.get("scenes", []) if s.get("type") in valid_types]

    # Hard-cap durations and strip labels from captions
    for s in scenes:
        t = s.get("type")
        if t == "intro":
            s["duration_s"] = DURATIONS["intro"]
        elif t == "feature":
            s["duration_s"] = DURATIONS["feature"]
            # Strip any "Feature X:" labels from caption
            cap = re.sub(r'\b(Feature|Step|Point|Benefit|Key Feature)\s*\d*:\s*', '', s.get("caption", ""), flags=re.IGNORECASE)
            s["caption"] = ' '.join(cap.split())

    # Ensure required scene types exist
    types_present = [s["type"] for s in scenes]
    if "intro" not in types_present:
        scenes.insert(0, {"id": 1, "type": "intro", "duration_s": 2.5, "text_overlay": "HI FELLAS",
                          "caption": f"Hi fellas, today we are reviewing {product['name']}. No cap this one slaps.",
                          "icon": None})
    features_present = [s for s in scenes if s["type"] == "feature"]
    if len(features_present) < 2:
        scenes.append({"id": 98, "type": "feature", "duration_s": 3.0, "text_overlay": "KEY FEATURE",
                       "caption": "Handles it automatically. Saves you time.", "icon": "Zap"})
    if "demo" not in types_present:
        scenes.insert(1, {"id": 99, "type": "demo", "duration_s": 8.0, "text_overlay": "SEE IT LIVE",
                          "caption": product["tagline"], "icon": None})
    if "demo_2" not in types_present:
        scenes.append({"id": 97, "type": "demo_2", "duration_s": 8.0, "text_overlay": "MORE FEATURES",
                       "caption": "Check out more on their site.", "icon": None})

    script_data["scenes"] = scenes

    # Clean script from bullet points/labels
    script = script_data.get("script", "")
    script = re.sub(r'^[-•*\d]+[.)\s]+', '', script, flags=re.MULTILINE)
    script = re.sub(r'\n{2,}', ' ', script)
    script = re.sub(r'\b(Feature|Step|Point|Benefit)\s*\d*:\s*', '', script)
    script = ' '.join(script.split())
    script = re.sub(r"[0-9]+[Kk]\+?", "loads of", script)
    script = re.sub(r"[0-9]+[Mm]\+?", "millions", script)
    script = re.sub(r"\b(20[0-9]{2})\b", "recent years", script)
    script_data["script"] = script

    # Voiceover duration = total non-outro, non-meme scenes
    voice_dur_target = sum(s.get("duration_s", 3) for s in scenes if s["type"] not in ("outro", "meme_transition"))

    print("   ⏱️  Generating caption tokens...")
    captions = _generate_captions(script_data["script"], voice_dur_target)

    primary = scraped.get("accent_color", "#6366F1")
    secondary = scraped.get("secondary_color", "#A855F7")

    return {
        "script": script_data["script"],
        "scenes": scenes,
        "captions": captions,
        "brand": {"primary_color": primary, "secondary_color": secondary, "style": "minimal", "mood": "professional"},
        "accent_color": primary,
        "secondary_color": secondary,
    }


def _parse_json(raw: str) -> dict:
    if "</reasoning>" in raw:
        raw = raw[raw.index("</reasoning>") + len("</reasoning>"):].strip()
    raw = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`")
    s, e = raw.find("{"), raw.rfind("}") + 1
    return json.loads(raw[s:e])


def _generate_captions(script: str, duration_s: float) -> list:
    raw = invoke_text(CAPTION_PROMPT.format(script=script, duration_s=int(duration_s)))
    if "</reasoning>" in raw:
        raw = raw[raw.index("</reasoning>") + len("</reasoning>"):].strip()
    raw = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`")
    s, e = raw.find("["), raw.rfind("]") + 1
    captions = json.loads(raw[s:e])
    if captions:
        captions[-1]["endMs"] = int(duration_s * 1000)
    return captions
