import json
import re
from bedrock import invoke_text

SCRIPT_PROMPT = """You are a Gen Z TikTok creator for a "tool advisor" page. Your vibe: direct, hype, like you're texting your bestie about a tool that just changed your life.

Write a TikTok voiceover script. Duration: 30-50 seconds (~75-125 words at 2.5 words/sec).

Rules:
- Open with: "Hi fellas, today we're reviewing [name]" then immediately drop a punchy hook
- Use Gen-Z language: "lowkey", "no cap", "this slaps", "actually insane", "bro", "fr fr", "hits different", "W tool"
- Be specific about what the tool does — no vague marketing speak
- Mention 2-3 real features with concrete benefits
- NO CTA, NO "link in bio" — just inform and hype
- English only
- Write in flowing conversational prose ONLY — imagine you are speaking out loud, no bullet points, no numbered lists, no dashes, no "Feature:" labels, no colons introducing lists. Every sentence flows naturally into the next.

Product: {name}
Tagline: {tagline}
Description: {description}
Key features: {features}

Generate scenes in this EXACT order:
1. "intro" (5-6s): merged greeting + logo reveal — "Hi fellas, today we're reviewing [name]" + hook
2. "demo" (12-18s): site recording showing the product in action
3. 2-3 "feature" scenes (7-10s each): infographic cards explaining specific features

Each scene: duration_s, text_overlay (max 4 words uppercase), caption (exact voiceover words), icon (lucide name or null).

Respond ONLY with JSON:
{{"script":"full script here","scenes":[{{"id":1,"type":"intro","duration_s":5,"text_overlay":"HI FELLAS","caption":"Hi fellas, today we're reviewing {name}. And no cap, this one actually slaps.","icon":null}},{{"id":2,"type":"demo","duration_s":15,"text_overlay":"SEE IT LIVE","caption":"...","icon":null}},{{"id":3,"type":"feature","duration_s":8,"text_overlay":"FEATURE NAME","caption":"...","icon":"Search"}}]}}"""

CAPTION_PROMPT = """Split this voiceover script into word-level caption tokens for TikTok subtitles.
Reading pace: 2.5 words/second. Total duration: {duration_s}s.

Rules:
- Each token = one word WITH its trailing punctuation attached (e.g. "word," not "word" + ",")
- First token of each sentence: NO leading space (creates new subtitle page)
- All other tokens: leading space " word"
- Sentences end with . ! ?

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

    # Strip any bullet points / lists from script — must be pure prose
    script = script_data.get("script", "")
    script = re.sub(r'^[-•*\d]+[.)\s]+', '', script, flags=re.MULTILINE)  # remove list markers
    script = re.sub(r'\n{2,}', ' ', script)  # collapse newlines
    script = re.sub(r'Feature:\s*', '', script)  # remove "Feature:" labels
    script = re.sub(r'\b(Feature|Step|Point|Benefit)\s*\d*:\s*', '', script)  # remove any label
    script = ' '.join(script.split())  # normalize whitespace
    script_data["script"] = script

    # Enforce valid types and order
    valid_types = {"intro", "demo", "feature"}
    scenes = [s for s in script_data.get("scenes", []) if s.get("type") in valid_types]

    if not any(s["type"] == "intro" for s in scenes):
        scenes.insert(0, {
            "id": 1, "type": "intro", "duration_s": 5,
            "text_overlay": "HI FELLAS",
            "caption": f"Hi fellas, today we're reviewing {product['name']}. No cap, this one's actually insane.",
            "icon": None,
        })
    if not any(s["type"] == "demo" for s in scenes):
        scenes.insert(1, {
            "id": 2, "type": "demo", "duration_s": 15,
            "text_overlay": "SEE IT LIVE",
            "caption": "Here's the product in action.",
            "icon": None,
        })

    script_data["scenes"] = scenes
    total_s = sum(s.get("duration_s", 5) for s in scenes)

    print("   ⏱️  Generating caption tokens...")
    captions = _generate_captions(script_data["script"], total_s)

    primary = scraped.get("accent_color", "#6366F1")
    secondary = scraped.get("secondary_color", "#A855F7")

    return {
        "script": script_data["script"],
        "scenes": scenes,
        "captions": captions,
        "brand": {
            "primary_color": primary,
            "secondary_color": secondary,
            "style": "minimal",
            "mood": "professional",
        },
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
