import json
import re
from bedrock import invoke_text

# Fixed durations schema
DURATIONS = {
    "intro": 3.0,
    "meme_transition": 2.0,
    "demo": 14.0,       # max, sync will fill based on voiceover
    "feature": 5.0,
    "demo_2": 14.0,     # max
    "outro": 2.0,
}

SCRIPT_PROMPT = """You are a Gen Z TikTok creator for a "tool advisor" page. Direct, hype, like texting your bestie.

Write a TikTok voiceover script. Target: ~{word_target} words at 2.5 words/sec (~{sec_target} seconds).
The script covers: intro hook + demo explanation + 2 features + second demo section.
It STOPS before the outro (outro has no voiceover).

Rules:
- Open with: "Hi fellas, today we're reviewing [name]." — this MUST end with a period. Then immediately a punchy Gen-Z hook as a new sentence.
- Gen-Z language: "lowkey", "no cap", "this slaps", "actually insane", "bro", "W tool"
- Be specific — no vague marketing speak
- Write SHORT punchy sentences. Max 12 words per sentence. Use quick pauses naturally.
- PRICING: if the product has a free tier or pricing info, dedicate one of the feature infographics to pricing/plans. Mention it briefly in the voiceover too.
- The script is ONE continuous flow of speech. Features are mentioned naturally mid-sentence, NOT listed.
  BAD: "Feature one is X. Feature two is Y."
  GOOD: "...it does X which is lowkey insane, and on top of that Y is just built different..."
- Mention 2 concrete features with real benefits woven into the narrative, never enumerated
- NUMBERS: NEVER write any digits in the script. Always spell out or replace:
  - Percentages → "almost all", "most", "a huge chunk"
  - Ranges like 20-40 → "dozens of", "loads of"
  - Large numbers → "thousands", "millions", "loads of"
  - Small numbers → "a few", "several", "tons of"
  - If a number is truly necessary, write it in full words ("five", "ten")
- PRICING: if free/open source mention it in ONE short sentence. If paid, just say "it has paid plans". Never dwell on pricing.
- NO sign-off, NO closing line, NO CTA
- Flowing conversational prose ONLY — absolutely no lists, no labels, no dashes, no numbering

Product: {name}
Tagline: {tagline}
Description: {description}
Key features: {features}

Generate scenes in this EXACT order and structure:
1. "intro" (3s): "Hi fellas, today we're reviewing [name]" + punchy hook — caption = exact voiceover words for this scene only
2. "demo" (≤14s): slideshow of product screenshots from Product Hunt — caption = voiceover words spoken WHILE showing the screenshots (describe what the product does visually, do NOT say "as you can see" or "on the screen" — the viewer sees product images, not a live site)
3. "feature" (5s): first key feature infographic — caption = brief placeholder about feature 1 (will be refined automatically). The voiceover CONTINUES during this scene so mention feature 1 naturally in the script flow.
4. "feature" (5s): second key feature infographic — caption = brief placeholder about feature 2 (will be refined automatically). The voiceover CONTINUES during this scene so mention feature 2 in the script flow.
5. "feature" (5s): third key feature infographic — caption = brief placeholder about feature 3 (will be refined automatically). The voiceover CONTINUES during this scene so mention feature 3 in the script flow.

CRITICAL: the voiceover script must follow the scene order. Never mention a feature before its infographic scene appears.

Each scene needs: duration_s (use exact values above), text_overlay (max 4 words uppercase), caption, icon (lucide name or null).

Respond ONLY with JSON:
{{"script":"full {word_target} word script here","scenes":[{{"id":1,"type":"intro","duration_s":3,"text_overlay":"HI FELLAS","caption":"Hi fellas, today we are reviewing {name}. No cap this one slaps.","icon":null}},{{"id":2,"type":"demo","duration_s":12,"text_overlay":"SEE IT LIVE","caption":"...what the product does, no feature mentions yet...","icon":null}},{{"id":3,"type":"feature","duration_s":5,"text_overlay":"FEATURE NAME","caption":"placeholder","icon":"Search"}},{{"id":4,"type":"feature","duration_s":5,"text_overlay":"FEATURE 2","caption":"placeholder","icon":"Zap"}},{{"id":5,"type":"feature","duration_s":5,"text_overlay":"FEATURE 3","caption":"placeholder","icon":"Target"}}]}}"""

CAPTION_PROMPT = """Split this voiceover script into word-level caption tokens for TikTok subtitles.
Reading pace: 2.5 words/second. Total duration: {duration_s}s.

Rules:
- Each token = one word WITH its trailing punctuation attached (e.g. "word," not "word" + ",")
- First token of each sentence: NO leading space (creates new subtitle page)
- All other tokens: leading space " word"

Script: {script}

Respond ONLY with JSON array:
[{{"text":"Hi","startMs":0,"endMs":400,"timestampMs":0,"confidence":1.0}},{{"text":" fellas,","startMs":400,"endMs":800,"timestampMs":400,"confidence":1.0}}]"""

# ── Template descriptions for caption generation ──────────────────────────────
# Maps template index → (name, caption_instructions)
TEMPLATE_CAPTION_GUIDE = {
    0: ("Power Card",
        "Write 2-3 bullet-style facts separated by periods. Each fact max 8 words. "
        "They appear as stacked cards with an animated progress bar. "
        "Example: 'Processes in real-time. No manual exports. 99.9% uptime.'"),
    1: ("Versus / Before-After",
        "Write exactly TWO sentences separated by a period. "
        "First sentence = the OLD painful way (negative framing). "
        "Second sentence = the NEW way with this feature (positive framing). "
        "Example: 'Copy-pasting data between tools wastes hours. Auto-syncs everything in one click.'"),
    2: ("Timeline / Steps",
        "Write exactly 3 short sentences separated by periods. Each = one step or phase. "
        "They appear as numbered steps in a vertical timeline. "
        "Example: 'Connect your account in seconds. Choose your workflow. Let AI handle the rest.'"),
    3: ("Big Impact",
        "Write ONE impactful short sentence (max 10 words). It appears large and centered. "
        "Example: 'Cuts manual work from hours to seconds.' or 'Responds before you finish typing.'"),
    4: ("Showcase / Feature Pills",
        "Write 3-4 short facts separated by periods, max 6 words each. "
        "They appear as alternating pill cards sliding in. "
        "Example: 'Works in any browser. No extensions needed. Instant results. Free to start.'"),
    5: ("Before/After Split Screen",
        "Write exactly TWO sentences separated by a period. "
        "First = what life was like WITHOUT this feature (pain point). "
        "Second = what it's like WITH it (the relief). "
        "Example: 'Manually tracking everything in spreadsheets took forever. Dashboards update live automatically.'"),
    6: ("Radial Progress",
        "Write 2-3 short keyword phrases separated by periods, max 5 words each. "
        "They appear as cards below an animated progress circle. "
        "Example: 'Setup under 2 minutes. No code required. Works instantly.'"),
    7: ("Pricing Tiers",
        "Write the plan names separated by commas or pipes. "
        "Example: 'Free, Pro, Enterprise, Business' or 'Starter | Growth | Scale | Enterprise'. "
        "Use ONLY if this feature is about pricing/plans."),
    8: ("Mind Map / Node Graph",
        "Write 4-5 VERY SHORT keyword phrases separated by commas or periods. "
        "Each phrase = max 2 words — they appear in small circular bubbles around a center node. "
        "Example: 'AI chat, Auto-save, Live sync, Dark mode, API access' "
        "NEVER write full sentences here — only ultra-short labels."),
    9: ("Speed Run / Kinetic",
        "Write 3-4 punchy benefit statements separated by periods, max 8 words each. "
        "They appear as fast-staggered bullet lines. "
        "Example: 'Save 5+ hours every week. Works with every app. No learning curve.'"),
}

FEATURE_CAPTION_PROMPT = """You are writing the caption text for an infographic in a TikTok video.

The infographic template is: {template_name}
How to use this template: {caption_instructions}

Product: {product_name} — {tagline}
This infographic is about: {feature_description}
Voiceover script (DO NOT repeat these exact words): {voiceover_script}

Write ONLY the caption text following the template instructions above.
Rules:
- Be EXPANSIVE and SPECIFIC: include real details about how the feature works, concrete use cases, tangible benefits
- Use numbers, timeframes, or comparisons where relevant (e.g. "saves 3 hours", "runs in under 2 minutes", "connects to 10k+ databases")
- DO NOT repeat the exact words from the voiceover — add new information that enriches it
- Fill ALL available slots in the template (if it asks for 3 steps, write 3 real steps; if it asks for before/after, write both sides fully)
- Never use filler like "placeholder", "...", or generic phrases like "saves time" without specifics
Do NOT include any explanation, just the caption text."""


def _hash_str(s: str) -> int:
    """Mirror of hashStr() in FeatureInfographic.tsx."""
    h = 0
    for c in s:
        h = (31 * h + ord(c)) & 0xFFFFFFFF
        if h >= 0x80000000:
            h -= 0x100000000
    return abs(h)


def select_template(text_overlay: str, primary_color: str, feature_index: int, caption: str) -> int:
    """Replicate the TypeScript template selection logic in Python."""
    caption_lower = caption.lower()
    pricing_keywords = ['plan', 'pricing', 'tier', 'pro ', 'enterprise', 'starter', 'basic', 'premium']
    if any(k in caption_lower for k in pricing_keywords):
        return 7
    pool = [0, 1, 2, 3, 4, 5, 6, 8, 9]
    seed = _hash_str(text_overlay + primary_color)
    slot = (seed + feature_index * 3) % len(pool)
    return pool[slot]


def refine_feature_captions(scenes: list, product: dict, script: str, primary_color: str) -> None:
    """After scene generation, replace feature captions with template-aware versions."""
    feature_idx = 0
    for scene in scenes:
        if scene.get("type") != "feature":
            continue
        template_id = select_template(
            scene.get("text_overlay", ""),
            primary_color,
            feature_idx,
            scene.get("caption", ""),
        )
        name, instructions = TEMPLATE_CAPTION_GUIDE.get(template_id, ("Card", "Write 2 short facts."))
        print(f"   🎨  Feature {feature_idx+1}: template {template_id} ({name})")
        try:
            raw = invoke_text(FEATURE_CAPTION_PROMPT.format(
                template_name=name,
                caption_instructions=instructions,
                product_name=product["name"],
                tagline=product.get("tagline", ""),
                feature_description=scene.get("text_overlay", ""),
                voiceover_script=script[:400],
            ))
            if "</reasoning>" in raw:
                raw = raw[raw.index("</reasoning>") + len("</reasoning>"):].strip()
            caption = raw.strip().strip('"')
            if caption:
                scene["caption"] = caption
                print(f"      → {caption[:80]}")
        except Exception as e:
            print(f"   ⚠️  Feature caption refinement failed: {e}")
        feature_idx += 1



SANITIZE_PROMPT = """Review these infographic scenes and fix any placeholder or generic text.

For each scene:
- "text_overlay": max 4 words UPPERCASE, must be a SPECIFIC feature name (NOT "Feature 1", "Feature 2", "KEY FEATURE", "FEATURE NAME" etc.)
- "caption": must contain specific product details (NOT generic filler like "placeholder", "...", "Handles it automatically")

Product: {product_name} — {tagline}

Scenes to review (JSON):
{captions_json}

Return ONLY a JSON array with the same structure. For each scene provide corrected text_overlay and caption.
Do not leave any generic placeholders."""


def _sanitize_feature_captions(scenes: list, product: dict) -> None:
    """LLM pass to replace any placeholder/generic text in feature captions and overlays."""
    feature_scenes = [(i, s) for i, s in enumerate(scenes) if s.get("type") == "feature"]
    if not feature_scenes:
        return

    import json as _json
    items = [{"id": i, "caption": s.get("caption", ""), "text_overlay": s.get("text_overlay", "")}
             for i, s in feature_scenes]
    try:
        raw = invoke_text(SANITIZE_PROMPT.format(
            product_name=product["name"],
            tagline=product.get("tagline", ""),
            captions_json=_json.dumps(items, ensure_ascii=False),
        ))
        if "</reasoning>" in raw:
            raw = raw[raw.index("</reasoning>") + len("</reasoning>"):].strip()
        raw = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`")
        s, e = raw.find("["), raw.rfind("]") + 1
        fixed = _json.loads(raw[s:e])
        changed = 0
        for item in fixed:
            idx = item["id"]
            if item.get("caption"):
                scenes[idx]["caption"] = item["caption"]
            if item.get("text_overlay"):
                scenes[idx]["text_overlay"] = item["text_overlay"]
            changed += 1
        if changed:
            print(f"   ✅  Feature captions/overlays sanitized ({changed} scenes)")
    except Exception as ex:
        print(f"   ⚠️  Caption sanitize failed: {ex}")


    """
    Calculate available voiceover seconds before the outro.
    Fixed schema: intro(3) + meme(2) + feature(3)*2 + demo(variable) + demo_2?(variable) + outro(2)
    Target total video = 32s. Voiceover covers: intro + features + demos (not outro, not meme).
    """
    total_target = 32.0
    outro = DURATIONS["outro"]
    meme = DURATIONS["meme_transition"]
    features = DURATIONS["feature"] * 2
    intro = DURATIONS["intro"]
    # Voiceover budget = total - outro - meme (meme has no voiceover)
    budget = total_target - outro - meme
    return round(budget, 1)



def _voiceover_budget(has_second_page: bool) -> float:
    """Voiceover covers intro+ph_media+feature*3 (all except meme and outro).
    Schema: intro(3) + meme(2,silent) + ph_media(voiced) + feature*3(5s,voiced) + outro(2,silent)
    Budget = 32 - meme(2) - outro(2) = 28s.
    """
    return round(32.0 - DURATIONS["outro"] - DURATIONS["meme_transition"], 1)


def generate(product: dict, scraped: dict, has_second_page: bool = True) -> dict:
    structure = scraped.get("structure", [])
    features = [s["heading"] for s in structure if s["heading"]][:6] or scraped.get("headings", [])[:6]

    # Adjust script length based on whether we have a second recording
    # Voiceover budget: total(32s) - outro(2s) - meme(2s) = 28s available
    voice_budget_s = _voiceover_budget(has_second_page)
    # Edge TTS ~3.3 w/s with natural pauses, target 70-75 words
    max_words = int(voice_budget_s * 3.3 * 0.81)
    max_words = min(max_words, 75)
    word_target = f"{max_words - 5}-{max_words}"
    sec_target = f"{voice_budget_s - 4:.0f}-{voice_budget_s - 1:.0f}"

    print("   ✍️  Writing script + scenes (text model)...")
    raw = invoke_text(SCRIPT_PROMPT.format(
        name=product["name"],
        tagline=product["tagline"],
        description=(product.get("description") or "")[:300],
        features=features,
        word_target=word_target,
        sec_target=sec_target,
    ))
    script_data = _parse_json(raw)

    # Enforce schema
    valid_types = {"intro", "demo", "feature"}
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
    while len(features_present) < 3:
        scenes.append({"id": 96 + len(features_present), "type": "feature", "duration_s": 5.0,
                       "text_overlay": "KEY FEATURE", "caption": "Handles it automatically. Saves you time.",
                       "icon": "Zap"})
        features_present = [s for s in scenes if s["type"] == "feature"]
    if "demo" not in types_present:
        scenes.insert(1, {"id": 99, "type": "demo", "duration_s": 12.0, "text_overlay": "SEE IT LIVE",
                          "caption": product["tagline"], "icon": None})
    # Cap to max 3 feature scenes
    feature_scenes = [s for s in scenes if s.get("type") == "feature"]
    if len(feature_scenes) > 3:
        keep_ids = {id(s) for s in feature_scenes[:3]}
        scenes[:] = [s for s in scenes if s.get("type") != "feature" or id(s) in keep_ids]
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
    # Replace any remaining digit sequences with words
    def _num_to_word(m):
        n = int(m.group())
        if n == 0: return "zero"
        if n == 1: return "one"
        if n == 2: return "two"
        if n <= 5: return "a few"
        if n <= 10: return "several"
        if n <= 20: return "a handful of"
        if n <= 50: return "dozens of"
        if n <= 100: return "loads of"
        if n <= 1000: return "hundreds of"
        return "thousands of"
    script = re.sub(r"\b\d+\b", _num_to_word, script)
    # Clean up ranges like "a few-dozens of" that might result
    script = re.sub(r"(a few|several|dozens of|loads of)[\s\-]+(a few|several|dozens of|loads of)", r"loads of", script)
    script_data["script"] = script

    # Voiceover duration = total non-outro, non-meme scenes
    voice_dur_target = sum(s.get("duration_s", 3) for s in scenes if s["type"] not in ("outro", "meme_transition"))

    print("   ⏱️  Generating caption tokens...")
    captions = _generate_captions(script_data["script"], voice_dur_target)

    primary = scraped.get("accent_color", "#6366F1")
    secondary = scraped.get("secondary_color", "#A855F7")

    # Refine feature captions with template-specific instructions
    refine_feature_captions(scenes, product, script, primary)
    # Sanitize any remaining placeholder text
    _sanitize_feature_captions(scenes, product)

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
