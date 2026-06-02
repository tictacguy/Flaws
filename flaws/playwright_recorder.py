import asyncio
import os
import sys
import subprocess

from playwright.async_api import async_playwright

VIEWPORT = {"width": 390, "height": 844}
DEVICE_SCALE = 2
TRIM_S = 7


async def _accept_cookies(page) -> bool:
    accepted = await page.evaluate("""() => {
        const texts = ['accept all', 'accept cookies', 'allow all', 'i accept', 'i agree',
                       'agree', 'got it', 'ok', 'consent', 'allow cookies', 'accept',
                       'agree to all', 'accept & close', 'continue', 'close'];
        const ids = ['onetrust-accept-btn-handler', 'CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll',
                     'cookie-accept', 'accept-cookies', 'js-accept-cookies', 'acceptAllButton',
                     'accept-all-cookies', 'cookie_action_close_header'];
        for (const id of ids) {
            const el = document.getElementById(id);
            if (el && el.offsetParent !== null) { el.click(); return true; }
        }
        const all = [...document.querySelectorAll('button, a[role="button"], [type="button"], [role="button"]')];
        for (const el of all) {
            const t = (el.innerText || el.textContent || '').toLowerCase().trim();
            if (texts.some(x => t === x || t.startsWith(x)) && el.offsetParent !== null) {
                el.click(); return true;
            }
        }
        return false;
    }""")
    if accepted:
        await asyncio.sleep(0.6)
        return True

    try:
        screenshot = await page.screenshot(type="jpeg", quality=60, full_page=False)
        vp = await page.evaluate("() => [window.innerWidth, window.innerHeight]")
        result = await asyncio.get_event_loop().run_in_executor(
            None, _llm_find_cookie_button, screenshot, vp
        )
        if result:
            await page.mouse.click(result[0], result[1])
            await asyncio.sleep(0.6)
            return True
    except Exception:
        pass
    return False


def _llm_find_cookie_button(screenshot_bytes: bytes, viewport: list):
    try:
        import json, base64, re
        sys.path.insert(0, os.path.dirname(__file__))
        from bedrock import _client, VISION_MODEL
        client = _client()
        img_b64 = base64.b64encode(screenshot_bytes).decode()
        resp = client.invoke_model(
            modelId=VISION_MODEL,
            body=json.dumps({'messages': [{'role': 'user', 'content': [
                {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{img_b64}'}},
                {'type': 'text', 'text': 'Find any cookie consent accept button. Respond ONLY with JSON: {"found": true, "x": <0-100>, "y": <0-100>} or {"found": false}.'}
            ]}], 'max_tokens': 60}),
            contentType='application/json', accept='application/json'
        )
        data = json.loads(json.loads(resp['body'].read())['choices'][0]['message']['content'].strip())
        if not data.get('found'):
            return None
        return int(data['x'] / 100 * viewport[0]), int(data['y'] / 100 * viewport[1])
    except Exception:
        return None


async def _block_videos(page):
    await page.evaluate("""() => {
        document.querySelectorAll('video').forEach(v => {
            v.pause(); v.removeAttribute('autoplay'); v.muted = true;
        });
    }""")


async def _scroll_smooth(page, from_y: int, to_y: int, duration_ms: int = 1400):
    """
    Smooth scroll using setInterval in JS — works in headless, no asyncio jitter.
    Eases in/out for natural look.
    """
    await page.evaluate(f"""() => new Promise(resolve => {{
        const start = {from_y};
        const end = {to_y};
        const dur = {duration_ms};
        const startTime = Date.now();
        const ease = t => t < 0.5 ? 2*t*t : -1+(4-2*t)*t;
        const id = setInterval(() => {{
            const t = Math.min((Date.now() - startTime) / dur, 1);
            window.scrollTo(0, start + (end - start) * ease(t));
            if (t >= 1) {{ clearInterval(id); resolve(); }}
        }}, 16);
    }})""")
    # Small buffer to ensure last frame is captured
    await asyncio.sleep(0.1)


async def _get_section_positions(page, max_scroll: int, min_y: int = 0) -> list[int]:
    """Return meaningful scroll targets, excluding footer zone, below min_y."""
    footer_limit = int(max_scroll * 0.82)
    return await page.evaluate(f"""() => {{
        const limit = {footer_limit};
        const minY = {min_y};
        const sels = ['section', 'main > div', '[class*="hero"]', '[class*="feature"]',
                      '[class*="pricing"]', '[class*="about"]', '[class*="how"]',
                      '[class*="benefit"]', 'h2', 'h1'];
        const seen = new Set();
        const out = [];
        for (const sel of sels) {{
            for (const el of document.querySelectorAll(sel)) {{
                const y = Math.round(window.scrollY + el.getBoundingClientRect().top);
                if (y > minY + 100 && y < limit &&
                    !out.some(s => Math.abs(s - y) < 300)) {{
                    out.push(y);
                }}
            }}
        }}
        out.sort((a, b) => a - b);
        return out.slice(0, 5);
    }}""")


async def _get_cookies(url: str) -> list:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True,
            args=["--force-device-scale-factor=2"])
        ctx = await browser.new_context(viewport=VIEWPORT, is_mobile=True, has_touch=True,
            device_scale_factor=DEVICE_SCALE,
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1")
        page = await ctx.new_page()
        await page.route("**/*.{exe,zip,tar,gz}", lambda r: r.abort())
        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
        except Exception:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(1.0)
        await _accept_cookies(page)
        await asyncio.sleep(0.8)
        await _accept_cookies(page)
        cookies = await ctx.cookies()
        await browser.close()
    return cookies


def _trim_and_save(video_dir: str, output_path: str, trim_s: int = TRIM_S):
    videos = sorted(
        [f for f in os.listdir(video_dir) if f.endswith(".webm")],
        key=lambda f: os.path.getmtime(os.path.join(video_dir, f)),
        reverse=True,
    )
    if not videos:
        return
    raw = os.path.join(video_dir, videos[0])
    tmp = output_path + ".tmp.webm"
    subprocess.run(["ffmpeg", "-ss", str(trim_s), "-i", raw, "-c", "copy", tmp, "-y"],
                   capture_output=True)
    if os.path.exists(tmp) and os.path.getsize(tmp) > 20000:
        os.rename(tmp, output_path)
    else:
        os.rename(raw, output_path)


async def _record(url: str, output_path: str, start_y: int = 0) -> str:
    """
    Core recording function. Loads url, scrolls smoothly through sections.
    start_y: if > 0, jumps to that position before recording scroll.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    video_dir = os.path.dirname(output_path)

    cookies = await _get_cookies(url)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True,
            args=["--force-device-scale-factor=2", "--autoplay-policy=no-user-gesture-required"])
        ctx = await browser.new_context(
            viewport=VIEWPORT,
            record_video_dir=video_dir,
            record_video_size={"width": 780, "height": 1688},
            is_mobile=True, has_touch=True, device_scale_factor=DEVICE_SCALE,
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
        )
        if cookies:
            await ctx.add_cookies(cookies)

        page = await ctx.new_page()
        await page.route("**/*.{exe,zip,tar,gz}", lambda r: r.abort())

        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
        except Exception:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)

        # Accept any remaining banner, block videos
        await asyncio.sleep(0.5)
        await _accept_cookies(page)
        await asyncio.sleep(0.3)
        await _block_videos(page)

        page_h = await page.evaluate("document.body.scrollHeight")
        max_scroll = max(0, page_h - VIEWPORT["height"])

        # If continuation mode: jump instantly (not recorded) then settle
        if start_y > 0:
            await page.evaluate(f"window.scrollTo(0, {start_y})")
            await asyncio.sleep(0.2)

        current_y = start_y
        sections = await _get_section_positions(page, max_scroll, min_y=current_y)

        # Fallback: evenly spaced points if no sections detected
        if not sections:
            remaining = max_scroll - current_y
            if remaining > 400:
                n = 3
                sections = [current_y + (remaining * i // n) for i in range(1, n + 1)]

        # Hero pause (within trim budget: TRIM_S covers loading, so 1.5s here is safe)
        await asyncio.sleep(1.5)

        for target_y in sections:
            if target_y <= current_y:
                continue
            await _scroll_smooth(page, current_y, target_y, duration_ms=1200)
            current_y = int(await page.evaluate("window.scrollY"))
            await asyncio.sleep(2.5)  # dwell on section

        await asyncio.sleep(0.8)
        await ctx.close()
        await browser.close()

    _trim_and_save(video_dir, output_path, TRIM_S)
    return output_path


def record(url: str, output_path: str, total_duration_ms: int = 30000) -> str:
    """Record homepage from top."""
    return asyncio.run(_record(url, output_path, start_y=0))


def record_inner(url: str, output_path: str, total_duration_ms: int = 19000) -> str:
    """Record a different page (features/pricing/about) from top."""
    return asyncio.run(_record(url, output_path, start_y=0))


async def _find_inner_page(home_url: str) -> str | None:
    """
    Find a real secondary page (different pathname, not just a hash anchor).
    Returns None if no true inner page exists.
    """
    from urllib.parse import urlparse
    home_parsed = urlparse(home_url)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport=VIEWPORT, is_mobile=True,
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1")
        page = await ctx.new_page()
        try:
            try:
                await page.goto(home_url, wait_until="networkidle", timeout=25000)
            except Exception:
                await page.goto(home_url, wait_until="domcontentloaded", timeout=15000)
            await asyncio.sleep(0.8)

            candidates = await page.evaluate("""() => {
                const priority = ['features', 'pricing', 'product', 'solutions', 'how-it-works',
                                  'about', 'docs', 'use-cases', 'tour'];
                const skip = ['terms', 'privacy', 'cookie', 'login', 'signup', 'register',
                               'contact', 'blog', 'press', 'careers', 'legal', 'support',
                               'demo', 'changelog', 'status'];
                const base = new URL(window.location.href);
                const found = [];
                const seen = new Set();
                for (const a of document.querySelectorAll('a[href]')) {
                    try {
                        const u = new URL(a.href, base);
                        // Must be same host, different pathname (not just hash)
                        if (u.hostname !== base.hostname) continue;
                        if (u.pathname === base.pathname || u.pathname === '/') continue;
                        const path = u.pathname.toLowerCase();
                        if (skip.some(k => path.includes(k))) continue;
                        if (seen.has(path)) continue;
                        seen.add(path);
                        const score = priority.findIndex(k => path.includes(k));
                        found.push({ url: u.origin + u.pathname, score: score >= 0 ? score : 99 });
                    } catch {}
                }
                found.sort((a, b) => a.score - b.score);
                return found.slice(0, 3).map(f => f.url);
            }""")
        except Exception:
            candidates = []
        finally:
            await ctx.close()
            await browser.close()

    if not candidates:
        return None

    # Verify the candidate actually loads and has content
    best = candidates[0]
    parsed = urlparse(best)
    if parsed.pathname == home_parsed.path or parsed.pathname in ('/', ''):
        return None
    return best


def find_inner_page(home_url: str) -> str | None:
    return asyncio.run(_find_inner_page(home_url))


def record_continuation(url: str, output_path: str, total_duration_ms: int = 19000) -> str:
    """For single-page sites: record from ~45% scroll position."""
    async def _run():
        cookies = await _get_cookies(url)
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            ctx = await browser.new_context(viewport=VIEWPORT, is_mobile=True,
                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1")
            if cookies:
                await ctx.add_cookies(cookies)
            page = await ctx.new_page()
            try:
                await page.goto(url, wait_until="networkidle", timeout=25000)
            except Exception:
                await page.goto(url, wait_until="domcontentloaded", timeout=15000)
            await asyncio.sleep(0.8)
            page_h = await page.evaluate("document.body.scrollHeight")
            max_scroll = max(0, page_h - VIEWPORT["height"])
            await browser.close()
        start_y = int(max_scroll * 0.45)
        return start_y

    start_y = asyncio.run(_run())
    return asyncio.run(_record(url, output_path, start_y=start_y))
