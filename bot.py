#!/usr/bin/env python3
"""
ToolsWhisper Telegram Bot

Scheduled jobs:
  00:00 UTC — clean /videos + flaws-remotion/public artefacts
  08:30 UTC — fetch yesterday top 6 PH, generate + send 6 videos in order

Commands:
  /top  — top 20 from yesterday (inline buttons to generate on demand)
"""
import os
import sys
import asyncio
import logging
import shutil
import time
import random
import glob
import threading

# ── Global stop flag for the daily job ──────────────────────────────────
_job_stop_event = threading.Event()
_job_running = False
from datetime import datetime, time as dt_time, timezone
try:
    from zoneinfo import ZoneInfo
    ROME_TZ = ZoneInfo("Europe/Rome")
except ImportError:
    try:
        import pytz
        ROME_TZ = pytz.timezone("Europe/Rome")
    except ImportError:
        ROME_TZ = timezone.utc  # fallback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "flaws"))

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes, JobQueue,
)
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

TELEGRAM_KEY = os.getenv("TELEGRAM_KEY")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

_raw_ids = os.getenv("ALLOWED_CHAT_IDS", "")
ALLOWED_CHAT_IDS: set[int] = {
    int(x.strip()) for x in _raw_ids.split(",") if x.strip().lstrip("-").isdigit()
}

# The primary group chat that receives scheduled videos
# Read from GROUP_CHAT_ID env var, fallback to first ALLOWED_CHAT_ID
_group_raw = os.getenv("GROUP_CHAT_ID", "").strip()
GROUP_CHAT_ID: int | None = int(_group_raw) if _group_raw.lstrip("-").isdigit() else next(iter(ALLOWED_CHAT_IDS), None)

VIDEOS_BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), "videos"))
REMOTION_PUBLIC = os.path.abspath(os.path.join(os.path.dirname(__file__), "flaws-remotion", "public"))

# Artefact filenames in remotion/public that are re-generated each run and safe to delete
REMOTION_ARTEFACTS = [
    "voiceover.mp3", "signoff.mp3", "meme_intro.png", "reaction.gif",
    "reaction.mp4", "reaction_clip.mp4", "thumbnail.jpg", "outro_sfx.mp3",
    "product_of_the_day.svg", "Voicy_FAAH.mp3",
    "ph_video.mp4", "ph_img_0.png", "ph_img_0.jpg",
    "ph_img_1.png", "ph_img_1.jpg", "ph_img_2.png", "ph_img_2.jpg",
    "ph_img_3.png", "ph_img_3.jpg", "ph_img_4.png", "ph_img_4.jpg",
]
REMOTION_ARTEFACT_GLOBS = ["asset_*.jpg", "asset_*.png", "asset_*.gif", "asset_*.webp",
                            "site_clip_*.mp4", "product_*.jpg", "product_*.png"]

# Posting schedule: rank → UTC hour/minute tuples, displayed in Italian time
_POSTING_UTC = {
    1: (12, 0),
    2: (13, 30),
    3: (15, 0),
    4: (18, 30),
    5: (20, 30),
    6: (22, 0),
}

def _posting_label(rank: int) -> str:
    """Return posting time converted to Italian local time (handles DST automatically)."""
    utc_h, utc_m = _POSTING_UTC.get(rank, (0, 0))
    from datetime import datetime
    utc_dt = datetime.now(timezone.utc).replace(hour=utc_h, minute=utc_m, second=0, microsecond=0)
    it_dt = utc_dt.astimezone(ROME_TZ)
    return it_dt.strftime("%H:%M")

# Keep POSTING_SCHEDULE for backwards compat but populate dynamically
POSTING_SCHEDULE = {r: _posting_label(r) for r in _POSTING_UTC}


def _is_allowed(update) -> bool:
    if not ALLOWED_CHAT_IDS:
        return True
    chat_id = update.effective_chat.id if update.effective_chat else None
    return chat_id in ALLOWED_CHAT_IDS


_top_cache: dict[int, list[dict]] = {}
_video_dirs: dict[str, str] = {}

PIPELINE_STEPS = [
    ("🌐 Scraping website...",           8),
    ("🤖 Generating script + scenes...", 25),
    ("🎙️ Generating voiceover...",       10),
    ("😂 Fetching meme...",              5),
    ("🎬 Recording site...",             60),
    ("🎞️ Rendering video...",            90),
]
TOTAL_ETA = sum(s for _, s in PIPELINE_STEPS)


def _eta_bar(step_idx: int) -> str:
    done = sum(s for _, s in PIPELINE_STEPS[:step_idx])
    remaining = sum(s for _, s in PIPELINE_STEPS[step_idx:])
    pct = int(done / TOTAL_ETA * 100)
    filled = pct // 10
    bar = "█" * filled + "░" * (10 - filled)
    mins, secs = divmod(remaining, 60)
    eta = f"{mins}m {secs}s" if mins else f"{secs}s"
    return f"[{bar}] {pct}%  ⏱ ~{eta} rimasti"



# ── /stop — stop the running daily job ─────────────────────────────────
async def cmd_stop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_allowed(update):
        await update.message.reply_text("⛔ Not authorized.")
        return
    global _job_running
    if not _job_running:
        await update.message.reply_text("ℹ️ Nessun job in esecuzione.")
        return
    _job_stop_event.set()
    await update.message.reply_text(
        "⏹ *Stop richiesto.*\nIl job si fermerà dopo il video corrente.",
        parse_mode="Markdown",
    )


# ── /runjob — trigger daily video batch manually ─────────────────────────────
async def cmd_runjob(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_allowed(update):
        await update.message.reply_text("⛔ Not authorized.")
        return
    await update.message.reply_text(
        "▶️ *Job manuale avviato*\nGenero i top 6 di ieri...",
        parse_mode="Markdown",
    )
    await job_daily_videos(ctx)


# ── /start ────────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    await update.message.reply_text(
        f"👋 *ToolsWhisper Bot*\n\n"
        f"Chat ID: `{chat.id}`\n\n"
        "• /top — top 20 Product Hunt di ieri\n"
        "• /runjob — genera i 6 video manualmente\n"
        "• /stop — stoppa il job in corso\n"
        "• Clicca un prodotto per generare il video TikTok\n\n"
        "_Ogni giorno alle 08:30 (ora italiana) genero automaticamente i top 6 del giorno prima._",
        parse_mode="Markdown",
    )


# ── /top ─────────────────────────────────────────────────────────────────────
async def cmd_top(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_allowed(update):
        await update.message.reply_text("⛔ Not authorized.")
        return
    chat_id = update.effective_chat.id
    msg = await update.message.reply_text("🔍 Fetching top 20 da Product Hunt (ieri)...")
    try:
        from producthunt import get_yesterday_top
        products = get_yesterday_top(limit=20)
        _top_cache[chat_id] = products

        lines = ["🏆 *Top 20 Product Hunt — ieri:*\n"]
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


# ── Callback: generate video on demand ───────────────────────────────────────
async def callback_video(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_allowed(update):
        await update.callback_query.answer("⛔ Not authorized.")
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
    status_msg = await query.message.reply_text(
        _build_status(product["name"], 0),
        parse_mode="Markdown",
    )

    loop = asyncio.get_event_loop()
    try:
        video_path, copy_text, out_dir = await loop.run_in_executor(
            None,
            _run_pipeline_manual,
            product,
            idx + 1,
            lambda step_idx: asyncio.run_coroutine_threadsafe(
                _update_status(ctx.bot, status_msg.chat_id, status_msg.message_id, product["name"], step_idx),
                loop,
            ),
        )

        folder_key = os.path.basename(out_dir)
        _video_dirs[folder_key] = out_dir

        with open(video_path, "rb") as vf:
            await ctx.bot.send_video(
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

        if copy_text:
            await ctx.bot.send_message(
                chat_id=chat_id,
                text=f"*Caption (tap to copy):*\n`{copy_text[:900]}`",
                parse_mode="Markdown",
            )

        await ctx.bot.edit_message_text(
            chat_id=status_msg.chat_id,
            message_id=status_msg.message_id,
            text=f"✅ *{product['name']}* — video pronto!",
            parse_mode="Markdown",
        )

    except Exception as e:
        log.exception("Pipeline failed")
        await ctx.bot.edit_message_text(
            chat_id=status_msg.chat_id,
            message_id=status_msg.message_id,
            text=f"❌ Errore:\n`{str(e)[:300]}`",
            parse_mode="Markdown",
        )


# ── Callback: delete ──────────────────────────────────────────────────────────
async def callback_delete(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    folder_key = query.data.split(":", 1)[1]
    out_dir = _video_dirs.get(folder_key)
    if out_dir and os.path.exists(out_dir):
        shutil.rmtree(out_dir, ignore_errors=True)
        _video_dirs.pop(folder_key, None)
        await query.answer("🗑 Cartella eliminata!")
        await query.edit_message_reply_markup(reply_markup=None)
    else:
        await query.answer("⚠️ Già eliminata o non trovata.")


# ── Status helpers ────────────────────────────────────────────────────────────
def _build_status(product_name: str, step_idx: int) -> str:
    steps_text = ""
    for i, (lbl, _) in enumerate(PIPELINE_STEPS):
        if i < step_idx:
            steps_text += f"✅ {lbl}\n"
        elif i == step_idx:
            steps_text += f"⚙️ *{lbl}*\n"
        else:
            steps_text += f"⬜ {lbl}\n"
    return f"⚙️ Generando *{product_name}*\n\n{steps_text}\n`{_eta_bar(step_idx)}`"


async def _update_status(bot, chat_id: int, msg_id: int, product_name: str, step_idx: int):
    try:
        await bot.edit_message_text(
            chat_id=chat_id, message_id=msg_id,
            text=_build_status(product_name, step_idx),
            parse_mode="Markdown",
        )
    except Exception:
        pass


# ── Pipeline runner (manual /top request) ────────────────────────────────────
def _run_pipeline_manual(product: dict, rank: int, progress_cb) -> tuple[str, str, str]:
    """Runs pipeline with progress updates. Returns (video, copy, out_dir)."""
    import builtins, sys
    from pipeline import run_for_product

    # Map print output keywords → step index
    STEP_TRIGGERS = [
        ("Scraping",      0),
        ("Writing script", 1),
        ("Voiceover",     2),
        ("Fetching meme", 3),
        ("Recording",     4),
        ("Rendering",     5),
    ]
    _orig_print = builtins.print
    def _patched_print(*args, **kwargs):
        _orig_print(*args, **kwargs)
        text = " ".join(str(a) for a in args)
        for keyword, step in STEP_TRIGGERS:
            if keyword.lower() in text.lower():
                progress_cb(step)
                break
    builtins.print = _patched_print
    try:
        video_path, copy_text = run_for_product(product, rank=rank, keep_files=True)
        return video_path, copy_text, os.path.dirname(video_path)
    finally:
        builtins.print = _orig_print


# ── Scheduled job: 00:00 UTC — cleanup ───────────────────────────────────────
async def job_cleanup(ctx: ContextTypes.DEFAULT_TYPE):
    log.info("🧹 Cleanup job started")
    if GROUP_CHAT_ID:
        await ctx.bot.send_message(GROUP_CHAT_ID, "🧹 *Pulizia notturna avviata* (00:00 ora italiana)\nElimino video e artefatti della giornata...", parse_mode="Markdown")

    deleted_mb = 0.0
    errors = []

    # Clean /videos directory
    if os.path.isdir(VIDEOS_BASE):
        for entry in os.scandir(VIDEOS_BASE):
            if entry.is_dir():
                try:
                    size = sum(
                        os.path.getsize(os.path.join(dp, f))
                        for dp, _, fnames in os.walk(entry.path)
                        for f in fnames
                    ) / 1024 / 1024
                    shutil.rmtree(entry.path, ignore_errors=True)
                    deleted_mb += size
                except Exception as e:
                    errors.append(str(e))

    # Clean remotion/public artefacts
    for fname in REMOTION_ARTEFACTS:
        fpath = os.path.join(REMOTION_PUBLIC, fname)
        if os.path.exists(fpath):
            try:
                deleted_mb += os.path.getsize(fpath) / 1024 / 1024
                os.remove(fpath)
            except Exception as e:
                errors.append(str(e))

    for pattern in REMOTION_ARTEFACT_GLOBS:
        for fpath in glob.glob(os.path.join(REMOTION_PUBLIC, pattern)):
            try:
                deleted_mb += os.path.getsize(fpath) / 1024 / 1024
                os.remove(fpath)
            except Exception as e:
                errors.append(str(e))

    log.info(f"🧹 Cleanup done: {deleted_mb:.1f}MB freed, {len(errors)} errors")
    if GROUP_CHAT_ID:
        status = f"✅ Pulizia completata: *{deleted_mb:.1f}MB* liberati"
        if errors:
            status += f"\n⚠️ {len(errors)} errori (non bloccanti)"
        await ctx.bot.send_message(GROUP_CHAT_ID, status, parse_mode="Markdown")


# ── Scheduled job: 08:30 ora italiana — daily video batch ─────────────────────────────
async def job_daily_videos(ctx: ContextTypes.DEFAULT_TYPE):
    global _job_running
    if _job_running:
        if GROUP_CHAT_ID:
            await ctx.bot.send_message(GROUP_CHAT_ID, "⚠️ Job già in esecuzione, skip.", parse_mode="Markdown")
        return
    _job_running = True
    _job_stop_event.clear()
    log.info("📅 Daily video job started")
    if not GROUP_CHAT_ID:
        log.warning("GROUP_CHAT_ID not set — cannot send scheduled videos")
        return

    await ctx.bot.send_message(
        GROUP_CHAT_ID,
        "🚀 *Daily video job avviato* (08:30 ora italiana)\n\nFetch top 6 di ieri da Product Hunt...",
        parse_mode="Markdown",
    )

    # Fetch top 6 filtered products
    try:
        from producthunt import get_yesterday_top
        products = get_yesterday_top(limit=6)
    except Exception as e:
        log.exception("Failed to fetch PH products")
        await ctx.bot.send_message(GROUP_CHAT_ID, f"❌ Errore fetch Product Hunt:\n`{e}`", parse_mode="Markdown")
        return

    if not products:
        await ctx.bot.send_message(GROUP_CHAT_ID, "⚠️ Nessun prodotto trovato per ieri.", parse_mode="Markdown")
        return

    names = "\n".join(f"{i+1}. *{p['name']}* — {p['tagline']}" for i, p in enumerate(products))
    await ctx.bot.send_message(
        GROUP_CHAT_ID,
        f"📋 *Top {len(products)} di ieri:*\n\n{names}\n\n_Genero i video in ordine..._",
        parse_mode="Markdown",
    )

    # Pre-assign unique colors so no two products share the same gradient
    from pipeline import _assign_batch_colors
    batch_colors = _assign_batch_colors(products)
    log.info(f"Batch colors: {batch_colors}")

    success, failed = 0, 0

    for rank, product in enumerate(products, 1):
        # Check stop flag between videos
        if _job_stop_event.is_set():
            await ctx.bot.send_message(GROUP_CHAT_ID, "⏹ *Job interrotto da /stop.*", parse_mode="Markdown")
            break

        posting_time = POSTING_SCHEDULE.get(rank, "—")
        log.info(f"Generating #{rank}: {product['name']}")

        status_msg = await ctx.bot.send_message(
            GROUP_CHAT_ID,
            f"⚙️ Generando *#{rank} — {product['name']}*...",
            parse_mode="Markdown",
        )

        loop = asyncio.get_event_loop()
        try:
            video_path, copy_text = await loop.run_in_executor(
                None,
                _run_scheduled_pipeline,
                product,
                rank,
                batch_colors[rank - 1] if rank <= len(batch_colors) else None,
            )

            # Build caption with posting schedule hint
            caption_lines = [
                f"🏆 *#{rank} di ieri su Product Hunt*",
                f"*{product['name']}* — _{product['tagline']}_",
                "",
                f"📅 Postalo alle *{posting_time}* (ora italiana)",
            ]

            with open(video_path, "rb") as vf:
                await ctx.bot.send_video(
                    chat_id=GROUP_CHAT_ID,
                    video=vf,
                    caption="\n".join(caption_lines),
                    parse_mode="Markdown",
                    supports_streaming=True,
                    width=1080,
                    height=1920,
                )

            if copy_text:
                await ctx.bot.send_message(
                    GROUP_CHAT_ID,
                    f"*#{rank} — Caption (tap to copy):*\n`{copy_text[:900]}`",
                    parse_mode="Markdown",
                )

            await ctx.bot.edit_message_text(
                chat_id=GROUP_CHAT_ID,
                message_id=status_msg.message_id,
                text=f"✅ *#{rank} — {product['name']}* completato",
                parse_mode="Markdown",
            )
            success += 1

            # Clean up video file immediately after sending
            try:
                out_dir = os.path.dirname(video_path)
                shutil.rmtree(out_dir, ignore_errors=True)
            except Exception:
                pass

        except Exception as e:
            log.exception(f"Failed to generate #{rank}: {product['name']}")
            failed += 1
            await ctx.bot.edit_message_text(
                chat_id=GROUP_CHAT_ID,
                message_id=status_msg.message_id,
                text=f"❌ *#{rank} — {product['name']}* fallito\n`{str(e)[:200]}`",
                parse_mode="Markdown",
            )

    # Final summary
    summary_emoji = "✅" if failed == 0 else ("⚠️" if success > 0 else "❌")
    _job_running = False
    _job_stop_event.clear()
    await ctx.bot.send_message(
        GROUP_CHAT_ID,
        f"{summary_emoji} *Daily job completato*\n\n"
        f"✅ {success} video generati\n"
        f"{'❌ ' + str(failed) + ' falliti' if failed else ''}\n\n"
        f"_Ricorda gli orari di posting:_\n"
        + "\n".join(f"• *{t}* → #{r}" for r, t in POSTING_SCHEDULE.items() if r <= len(products)),
        parse_mode="Markdown",
    )


def _run_scheduled_pipeline(product: dict, rank: int, force_color: str | None = None) -> tuple[str, str]:
    """Synchronous pipeline runner for scheduled job. Returns (video_path, copy_text)."""
    from pipeline import run_for_product
    return run_for_product(product, rank=rank, keep_files=True, force_color=force_color)


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(TELEGRAM_KEY).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("top", cmd_top))
    app.add_handler(CommandHandler("runjob", cmd_runjob))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CallbackQueryHandler(callback_video, pattern=r"^video:\d+$"))
    app.add_handler(CallbackQueryHandler(callback_delete, pattern=r"^delete:.+$"))

    # Schedule jobs using JobQueue (APScheduler under the hood via PTB)
    jq: JobQueue = app.job_queue

    # 00:00 UTC — cleanup
    jq.run_daily(job_cleanup, time=dt_time(0, 0, tzinfo=timezone.utc))

    # 08:30 UTC — daily video batch
    jq.run_daily(job_daily_videos, time=dt_time(8, 30, tzinfo=timezone.utc))

    log.info("ToolsWhisper bot started — scheduled: 00:00 cleanup, 08:30 videos")

    while True:
        try:
            app.run_polling(drop_pending_updates=True, allowed_updates=["message", "callback_query"])
            break
        except Exception as e:
            if "Conflict" in str(e) or "409" in str(e):
                log.warning("409 Conflict — retrying in 10s...")
                time.sleep(10)
            else:
                raise


if __name__ == "__main__":
    main()
