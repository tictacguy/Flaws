import os
import re
import random
import requests

MEMEGEN_BASE = "https://api.memegen.link"

# Large pool of templates — varied styles
INTRO_TEMPLATES = [
    ("doge", "nobody talks about", "{name}"),
    ("fry", "not sure if magic", "or just {name}"),
    ("buzz", "ai tools everywhere", "{name} actually works"),
    ("drake", "every other tool", "{name}"),
    ("success", "when {name} works", "instantly"),
    ("oprah", "you get {name}", "and you get {name}"),
    ("yuno", "why not use", "{name}"),
    ("afraid", "is this tool", "actually free?"),
    ("aag", "am i the only one", "using {name}?"),
    ("ackbar", "it's a trap", "jk {name} is legit"),
    ("agnes", "it's so fluffy", "i mean useful"),
    ("awesome", "i just found", "{name}"),
    ("brace", "brace yourselves", "{name} is coming"),
    ("fine", "everything is fine", "since i found {name}"),
    ("wonka", "oh you use excel?", "tell me more"),
    ("picard", "why the hell", "didn't i find this sooner"),
    ("blb", "that feeling when", "{name} saves your day"),
    ("xy", "if you want to save time", "use {name}"),
    ("icanhas", "can i haz", "{name}?"),
    ("ski", "first time?", "welcome to {name}"),
]

# Track used templates per session to avoid repetition
_used_templates: list[str] = []


def _sanitize(text: str) -> str:
    text = text.replace(" ", "_").replace("?", "~q").replace("/", "~s").replace("'", "").replace(",", "")
    text = re.sub(r"[^a-zA-Z0-9_~]", "", text)
    return text[:40]


def _fetch(template: str, top: str, bot: str, output_path: str) -> str | None:
    try:
        url = f"{MEMEGEN_BASE}/images/{template}/{_sanitize(top)}/{_sanitize(bot)}.png?width=600&height=600"
        r = requests.get(url, timeout=8)
        if r.status_code == 200 and len(r.content) > 5000:
            with open(output_path, "wb") as f:
                f.write(r.content)
            return output_path
    except Exception as e:
        pass
    return None


def fetch_intro_meme(product_name: str, output_path: str) -> str | None:
    """Fetch a random intro meme, avoiding recently used templates."""
    global _used_templates

    # Shuffle and pick one not recently used
    pool = INTRO_TEMPLATES.copy()
    random.shuffle(pool)
    for template, top_tpl, bot_tpl in pool:
        if template in _used_templates[-5:]:  # avoid last 5
            continue
        top = top_tpl.replace("{name}", product_name)
        bot = bot_tpl.replace("{name}", product_name)
        result = _fetch(template, top, bot, output_path)
        if result:
            _used_templates.append(template)
            return result

    # Fallback: try any template
    for template, top_tpl, bot_tpl in pool[:3]:
        top = top_tpl.replace("{name}", product_name)
        bot = bot_tpl.replace("{name}", product_name)
        result = _fetch(template, top, bot, output_path)
        if result:
            return result
    return None


def fetch_feature_meme(product_name: str, feature_caption: str, output_path: str) -> str | None:
    """Feature memes — only when content is clearly about time/manual work/speed."""
    lower = feature_caption.lower()
    if any(w in lower for w in ["manual", "hours", "days", "boring", "waste"]):
        return _fetch("drake", "doing it manually", f"using {product_name}", output_path)
    if any(w in lower for w in ["instant", "second", "real-time", "fast"]):
        return _fetch("success", f"{product_name} responds", "instantly", output_path)
    return None
