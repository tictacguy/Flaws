#!/usr/bin/env python3
"""
ToolsWhisper Telegram Bot
Commands:
  /top  — show top 10 Product Hunt launches today (inline buttons to generate)
  Delete button under each video to remove it from server
"""
import os
import sys
import asyncio
import logging
import shutil
import time
import random
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "flaws"))

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

TELEGRAM_KEY = os.getenv("TELEGRAM_KEY")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# Allowed chat IDs — comma-separated in .env (group + personal chats)
_raw_ids = os.getenv("ALLOWED_CHAT_IDS", "")
ALLOWED_CHAT_IDS: set[int] = {
    int(x.strip()) for x in _raw_ids.split(",") if x.strip().lstrip("-").isdigit()
}

def _is_allowed(update) -> bool:
    """Return True if the chat is whitelisted. Empty whitelist = allow all (dev mode)."""
    if not ALLOWED_CHAT_IDS:
        return True  # no restriction configured
    chat_id = update.effective_chat.id if update.effective_chat else None
    return chat_id in ALLOWED_CHAT_IDS


# Per-chat cache of last /top results
_top_cache: dict[int, list[dict]] = {}

# Map video_folder → out_dir path (for delete button)
_video_dirs: dict[str, str] = {}

# Pipeline step labels with estimated seconds each step takes
PIPELINE_STEPS = [
    ("🌐 Scraping website...",           8),
    ("🤖 Generating script + scenes...", 25),
    ("🎙️ Generating voiceover...",       10),
    ("😂 Fetching meme...",              5),
    ("🎬 Recording site (45s)...",       60),
    ("🎞️ Rendering video...",            90),
]
TOTAL_ETA = sum(s for _, s in PIPELINE_STEPS)  # ~198s ≈ 3-4 min


def _eta_bar(step_idx: int) -> str:
    """Return a progress bar + ETA string for the current step."""
    done = sum(s for _, s in PIPELINE_STEPS[:step_idx])
    remaining = sum(s for _, s in PIPELINE_STEPS[step_idx:])
    pct = int(done / TOTAL_ETA * 100)
    filled = pct // 10
    bar = "█" * filled + "░" * (10 - filled)
    mins, secs = divmod(remaining, 60)
    eta = f"{mins}m {secs}s" if mins else f"{secs}s"
    return f"[{bar}] {pct}%  ⏱ ~{eta} rimasti"


# ── /start ────────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    user = update.effective_user
    chat_info = f"Chat ID: `{chat.id}`\nType: {chat.type}\nName: {chat.title or chat.first_name}"
    await update.message.reply_text(
        f"👋 *ToolsWhisper Bot*\n\n"
        f"{chat_info}\n\n"
        "• /top — top 10 Product Hunt di oggi\n"
        "• Clicca un prodotto per generare il video TikTok\n\n"
        "_Il video arriva direttamente in questa chat in ~3-4 minuti._",
        parse_mode="Markdown",
    )

# ── /top ─────────────────────────────────────────────────────────────────────
async def cmd_top(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_allowed(update):
        await update.message.reply_text("\u26d4 Not authorized.")
        return
    chat_id = update.effective_chat.id
    msg = await update.message.reply_text("🔍 Fetching top 10 da Product Hunt...")
    try:
        from producthunt import get_top_launches
        products = get_top_launches(limit=10)
        _top_cache[chat_id] = products

        lines = ["🏆 *Top 10 Product Hunt oggi:*\n"]
        keyboard = []
        for i, p in enumerate(products, 1):
            votes = p.get("votesCount", 0)
            lines.append(f"{i}. *{p['name']}* — {p['tagline']}\n   👍 {votes} votes")
            keyboard.append([InlineKeyboardButton(
                f"🎬 #{i} — {p['name']}",
                callback_data=f"video:{i-1}",
            )])

        await msg.edit_text(
            "\n".join(lines),
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    except Exception as e:
        await msg.edit_text(f"❌ Errore: {e}")
        log.exception("cmd_top failed")


# ── Callback: generate video ──────────────────────────────────────────────────
async def callback_video(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_allowed(update):
        await update.callback_query.answer("\u26d4 Not authorized.")
        return
    query = update.callback_query
    await query.answer("⚙️ Avvio generazione...")
    chat_id = update.effective_chat.id

    idx = int(query.data.split(":")[1])
    products = _top_cache.get(chat_id)
    if not products or idx >= len(products):
        await query.message.reply_text("❌ Lista scaduta, usa /top di nuovo.")
        return

    product = products[idx]

    # Initial status message with step 0
    status_msg = await query.message.reply_text(
        _build_status(product["name"], 0, None),
        parse_mode="Markdown",
    )

    loop = asyncio.get_event_loop()
    try:
        video_path, copy_path, out_dir = await loop.run_in_executor(
            None,
            _run_pipeline,
            product,
            # Pass a callback to update the status message from the thread
            lambda step_idx: asyncio.run_coroutine_threadsafe(
                _update_status(ctx.bot, status_msg.chat_id, status_msg.message_id, product["name"], step_idx),
                loop,
            ),
        )

        # Track out_dir for delete button
        folder_key = os.path.basename(out_dir)
        _video_dirs[folder_key] = out_dir

        # Send video with delete button
        with open(video_path, "rb") as vf:
            sent = await ctx.bot.send_video(
                chat_id=chat_id,
                video=vf,
                caption=f"🎬 *{product['name']}*\n_{product['tagline']}_",
                parse_mode="Markdown",
                supports_streaming=True,
                width=1080,
                height=1920,
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🗑 Elimina dal server", callback_data=f"delete:{folder_key}"),
                ]]),
            )

        # Send copy as code block (tap once to copy on mobile) + copy button
        if copy_path and os.path.exists(copy_path):
            with open(copy_path) as cf:
                _md = cf.read()
            _cap = _md.split("## Caption")[-1].strip() if "## Caption" in _md else _md
            _hook = _md.split("## Hook")[-1].split("## Caption")[0].strip().lstrip(">").strip() if "## Hook" in _md else ""
            _text = ("*Hook:*" + chr(10) + chr(96) + _hook + chr(96) + chr(10) + chr(10) + "*Caption (tap to copy):*" + chr(10) + chr(96) + _cap[:800] + chr(96)) if _hook else ("*Caption (tap to copy):*" + chr(10) + chr(96) + _cap[:900] + chr(96))
            await ctx.bot.send_message(
                chat_id=chat_id,
                text=_text,
                parse_mode="Markdown",
            )



        # Update status to done
        await ctx.bot.edit_message_text(
            chat_id=status_msg.chat_id,
            message_id=status_msg.message_id,
            text=f"✅ *{product['name']}* — video pronto!\n\n_Usa il tasto 🗑 sotto il video per liberare spazio._",
            parse_mode="Markdown",
        )

    except Exception as e:
        log.exception("Pipeline failed")
        await ctx.bot.edit_message_text(
            chat_id=status_msg.chat_id,
            message_id=status_msg.message_id,
            text=f"❌ Errore durante la generazione:\n`{str(e)[:300]}`",
            parse_mode="Markdown",
        )


# ── Callback: delete video folder ─────────────────────────────────────────────
async def callback_delete(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    folder_key = query.data.split(":", 1)[1]
    out_dir = _video_dirs.get(folder_key)

    if out_dir and os.path.exists(out_dir):
        shutil.rmtree(out_dir, ignore_errors=True)
        _video_dirs.pop(folder_key, None)
        await query.answer("🗑 Cartella eliminata!")
        # Remove the delete button from the video message
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            f"✅ Cartella `{folder_key}` eliminata dal server.",
            parse_mode="Markdown",
        )
    else:
        await query.answer("⚠️ Cartella già eliminata o non trovata.")


# ── Status message helpers ────────────────────────────────────────────────────
def _build_status(product_name: str, step_idx: int, step_label: str | None) -> str:
    label = step_label or PIPELINE_STEPS[step_idx][0] if step_idx < len(PIPELINE_STEPS) else "✅ Completato"
    bar = _eta_bar(step_idx)
    steps_text = ""
    for i, (lbl, _) in enumerate(PIPELINE_STEPS):
        if i < step_idx:
            steps_text += f"✅ {lbl}\n"
        elif i == step_idx:
            steps_text += f"⚙️ *{lbl}*\n"
        else:
            steps_text += f"⬜ {lbl}\n"
    return (
        f"⚙️ Generando *{product_name}*\n\n"
        f"{steps_text}\n"
        f"`{bar}`"
    )


async def _update_status(bot, chat_id: int, msg_id: int, product_name: str, step_idx: int):
    try:
        text = _build_status(product_name, step_idx, None)
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            text=text,
            parse_mode="Markdown",
        )
    except Exception:
        pass  # message not modified or other Telegram error — ignore


# ── Pipeline runner ───────────────────────────────────────────────────────────
def _run_pipeline(product: dict, progress_cb) -> tuple[str, str, str]:
    """Run full pipeline. progress_cb(step_idx) updates the status message."""
    import re
    import subprocess
    from scraper import scrape, resolve_url
    from script_generator import generate
    from playwright_recorder import record
    from remotion_builder import build_and_render
    from voiceover import generate_voiceover, get_voiceover_duration
    from meme_fetcher import fetch_intro_meme
    from color_extractor import extract_dominant_color
    from sfx import download_outro_sfx
    from bedrock import invoke_text
    import requests as _req

    VIDEOS_BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), "videos"))
    REMOTION_PUBLIC = os.path.abspath(os.path.join(os.path.dirname(__file__), "flaws-remotion", "public"))
    STATIC_DIR = os.path.join(os.path.dirname(__file__), "flaws", "static")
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
    COPY_PROMPT = (
        "Write a TikTok/Reels caption in ENGLISH. Max 3 lines. "
        "CTA options: save this / comment tool / showing another one tomorrow. "
        "3-4 hashtags: 1 broad, 1 medium, 1 micro. Gen Z tone."
        " Product: {name} - {tagline}. Hook: {hook}."
        " Respond with ONLY the caption + hashtags."
    )

    def slugify(name):
        return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30]

    slug = slugify(product["name"])
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(VIDEOS_BASE, f"{slug}_{timestamp}")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.join(out_dir, "assets"), exist_ok=True)
    os.makedirs(REMOTION_PUBLIC, exist_ok=True)
    for fname in ["background.png", "logo.svg"]:
        src = os.path.join(STATIC_DIR, fname)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(REMOTION_PUBLIC, f"flaws_{fname}"))

    # Step 0: Scrape
    progress_cb(0)
    scraped = scrape(product["website"], out_dir)
    primary, secondary = "#6366F1", "#A855F7"
    thumb_url = (product.get("thumbnail") or {}).get("url")
    if thumb_url:
        try:
            r = _req.get(thumb_url, timeout=10)
            thumb_path = os.path.join(out_dir, "assets", "thumbnail.jpg")
            with open(thumb_path, "wb") as f:
                f.write(r.content)
            shutil.copy2(thumb_path, os.path.join(REMOTION_PUBLIC, "thumbnail.jpg"))
            primary, secondary = extract_dominant_color(thumb_path)
            scraped["accent_color"] = primary
            scraped["secondary_color"] = secondary
        except Exception:
            pass

    # Step 1: Script
    progress_cb(1)
    composition = generate(product, scraped)
    composition["brand"]["primary_color"] = primary
    composition["brand"]["secondary_color"] = secondary
    composition["accent_color"] = primary
    composition["secondary_color"] = secondary
    composition["scenes"].append({
        "id": 999, "type": "outro", "duration_s": 5.0,
        "text_overlay": "FOLLOW FOR MORE", "caption": "", "icon": None, "meme_path": None,
    })

    # Step 2: Voiceover
    progress_cb(2)
    voice_path = os.path.join(out_dir, "voiceover.mp3")
    voice_result, voice_captions = generate_voiceover(composition["script"], voice_path)
    if voice_result:
        voice_dur = get_voiceover_duration(voice_result)
        shutil.copy2(voice_result, os.path.join(REMOTION_PUBLIC, "voiceover.mp3"))
        if voice_captions:
            composition["captions"] = voice_captions
        non_outro = [s for s in composition["scenes"] if s.get("type") not in ("outro", "meme_transition")]
        non_outro_s = sum(s.get("duration_s", 5) for s in non_outro)
        if non_outro_s > 0:
            for scene in non_outro:
                scene["duration_s"] = round(scene["duration_s"] * (voice_dur / non_outro_s), 1)

    # Step 3: Meme
    progress_cb(3)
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
    for scene in composition["scenes"]:
        if "meme_path" not in scene:
            scene["meme_path"] = None

    # Step 4: Record
    progress_cb(4)
    demo_s = sum(s.get("duration_s", 5) for s in composition["scenes"] if s.get("type") == "demo")
    recording_ms = 16000  # ~13s content after 3s trim
    real_url = resolve_url(product["website"])
    video_path_webm = os.path.join(out_dir, "recording.webm")
    record(real_url, video_path_webm, recording_ms)

    # Step 5: Render
    progress_cb(5)
    sfx_path = os.path.join(out_dir, "assets", "outro_sfx.mp3")
    sfx_result = download_outro_sfx(sfx_path)
    sfx_url = None
    if sfx_result:
        shutil.copy2(sfx_result, os.path.join(REMOTION_PUBLIC, "outro_sfx.mp3"))
        sfx_url = "http://localhost:19876/outro_sfx.mp3"

    final_video = build_and_render(
        slug, video_path_webm, composition, product, out_dir,
        os.path.join(out_dir, "assets"),
        voiceover_path=voice_result, sfx_url=sfx_url,
    )

    # Copy.md
    hook = random.choice(HOOK_BANK)
    try:
        raw_copy = invoke_text(COPY_PROMPT.format(
            name=product["name"], tagline=product["tagline"], hook=hook))
        if "</reasoning>" in raw_copy:
            raw_copy = raw_copy[raw_copy.index("</reasoning>") + len("</reasoning>"):].strip()
        copy_text = raw_copy.strip()
    except Exception:
        copy_text = hook + "\n\nsave this if you work on a pc\n\n#aitools #productivity"

    copy_path = os.path.join(out_dir, "copy.md")
    with open(copy_path, "w") as f:
        f.write("# " + product["name"] + "\n\n## Hook\n> " + hook + "\n\n## Caption\n" + copy_text + "\n")

    return final_video, copy_path, out_dir


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    import time
    app = Application.builder().token(TELEGRAM_KEY).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("top", cmd_top))
    app.add_handler(CallbackQueryHandler(callback_video, pattern=r"^video:\d+$"))
    app.add_handler(CallbackQueryHandler(callback_delete, pattern=r"^delete:.+$"))
    log.info("ToolsWhisper bot started — @flaws_snippet_videos_bot")
    # Retry loop: handles 409 Conflict when another instance is still shutting down
    while True:
        try:
            app.run_polling(drop_pending_updates=True, allowed_updates=["message", "callback_query"])
            break
        except Exception as e:
            if "Conflict" in str(e) or "409" in str(e):
                log.warning("409 Conflict — another instance running, retrying in 10s...")
                time.sleep(10)
            else:
                raise

if __name__ == "__main__":
    main()
