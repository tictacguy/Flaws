import asyncio
import os
import sys

VIEWPORT = {"width": 390, "height": 844}
DEVICE_SCALE = 2  # 780x1688 effective HD


async def _get_sections(page) -> list[int]:
    return await page.evaluate("""() => {
        const selectors = [
            'section', '[class*="hero"]', '[class*="feature"]',
            '[class*="pricing"]', '[class*="about"]', '[class*="how"]',
            '[class*="benefit"]', '[class*="testimonial"]', 'h2'
        ];
        const seen = new Set();
        const positions = [0];
        for (const sel of selectors) {
            for (const el of document.querySelectorAll(sel)) {
                const rect = el.getBoundingClientRect();
                const y = Math.round(window.scrollY + rect.top);
                if (y > 150 && !Array.from(seen).some(s => Math.abs(s - y) < 250)) {
                    seen.add(y);
                    positions.push(y);
                }
            }
        }
        return positions.sort((a, b) => a - b).slice(0, 10);
    }""")


async def _accept_cookies(page) -> bool:
    """
    Accept cookie banners using two strategies:
    1. Fast JS-based click for known banners
    2. Vision LLM screenshot analysis as fallback
    """
    # Strategy 1: JS-based click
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
        await asyncio.sleep(0.8)
        return True

    # Strategy 2: Vision LLM
    try:
        screenshot = await page.screenshot(type="jpeg", quality=60, full_page=False)
        vp = await page.evaluate("() => [window.innerWidth, window.innerHeight]")
        result = await asyncio.get_event_loop().run_in_executor(
            None, _llm_find_cookie_button, screenshot, vp
        )
        if result:
            x_px, y_px = result
            await page.mouse.click(x_px, y_px)
            await asyncio.sleep(0.8)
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
                {'type': 'text', 'text': 'Find any cookie consent accept button in this screenshot. Respond ONLY with JSON: {"found": true, "x": <x_percent_0_to_100>, "y": <y_percent_0_to_100>} or {"found": false}. x,y = center of the accept/agree button as % of image size.'}
            ]}], 'max_tokens': 60}),
            contentType='application/json', accept='application/json'
        )
        result = json.loads(resp['body'].read())
        text = result['choices'][0]['message']['content']
        m = re.search(r'\{[^}]+\}', text)
        if not m:
            return None
        data = json.loads(m.group())
        if not data.get('found'):
            return None
        w, h = viewport[0], viewport[1]
        return int(data['x'] / 100 * w), int(data['y'] / 100 * h)
    except Exception:
        return None


async def _block_videos(page):
    """Pause autoplay videos — keep them visible with poster."""
    await page.evaluate("""() => {
        document.querySelectorAll('video').forEach(v => {
            v.pause();
            v.removeAttribute('autoplay');
            v.muted = true;
            if (v.poster) {
                v.style.backgroundImage = 'url(' + v.poster + ')';
                v.style.backgroundSize = 'cover';
            }
        });
    }""")


async def record_site(url: str, output_path: str, total_duration_ms: int = 30000) -> str:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    video_dir = os.path.dirname(output_path)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--force-device-scale-factor=2", "--autoplay-policy=no-user-gesture-required"],
        )

        # ── PHASE 1: Load page and accept cookies WITHOUT recording ──────────
        prep_context = await browser.new_context(
            viewport=VIEWPORT,
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
            is_mobile=True,
            has_touch=True,
            device_scale_factor=DEVICE_SCALE,
        )
        prep_page = await prep_context.new_page()
        await prep_page.route("**/*.{exe,zip,tar,gz}", lambda r: r.abort())

        try:
            await prep_page.goto(url, wait_until="networkidle", timeout=30000)
        except Exception:
            await prep_page.goto(url, wait_until="domcontentloaded", timeout=20000)

        await asyncio.sleep(1.5)  # let page settle

        # Accept cookies (multiple attempts)
        await asyncio.sleep(1.0)  # wait for late-loading banners
        accepted = await _accept_cookies(prep_page)
        if not accepted:
            await asyncio.sleep(1.5)
            await _accept_cookies(prep_page)  # second attempt
        await asyncio.sleep(0.8)  # let banner fully disappear

        # Get cookies and localStorage to transfer to recording context
        cookies = await prep_context.cookies()
        await prep_context.close()

        # ── PHASE 2: Start recording with clean page (cookies pre-accepted) ──
        rec_context = await browser.new_context(
            viewport=VIEWPORT,
            record_video_dir=video_dir,
            record_video_size={"width": 780, "height": 1688},
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
            is_mobile=True,
            has_touch=True,
            device_scale_factor=DEVICE_SCALE,
        )

        # Transfer cookies so site thinks consent was already given
        if cookies:
            await rec_context.add_cookies(cookies)

        page = await rec_context.new_page()
        await page.route("**/*.{exe,zip,tar,gz}", lambda r: r.abort())

        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
        except Exception:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)

        await asyncio.sleep(2.5)  # let page fully render
        # Double-check: accept any remaining cookie banner
        await _accept_cookies(page)
        await asyncio.sleep(0.5)

        await _block_videos(page)

        # ── Scroll through sections ───────────────────────────────────────────
        sections = await _get_sections(page)
        page_height = await page.evaluate("document.body.scrollHeight")
        viewport_h = VIEWPORT["height"]

        sections = sections[:6]
        if not sections or sections[-1] < max(0, page_height - viewport_h) - 300:
            sections.append(max(0, page_height - viewport_h))
        sections = sections[:6]

        pause_per_section = 2.5
        current_y = 0

        for i, target_y in enumerate(sections):
            if i == 0:
                await asyncio.sleep(2.0)  # longer pause on hero
                continue

            diff = target_y - current_y
            steps = max(25, abs(diff) // 12)
            step_px = diff / steps
            for _ in range(steps):
                await page.evaluate(f"window.scrollBy({{top: {step_px:.1f}, behavior: 'instant'}})")
                await asyncio.sleep(0.035)

            current_y = target_y
            await asyncio.sleep(pause_per_section)

        await asyncio.sleep(2.0)
        await rec_context.close()
        await browser.close()

    # Rename recorded video
    videos = sorted(
        [f for f in os.listdir(video_dir) if f.endswith(".webm")],
        key=lambda f: os.path.getmtime(os.path.join(video_dir, f)),
        reverse=True,
    )
    if videos:
        raw = os.path.join(video_dir, videos[0])
        # Trim first 9s: extra second for slower sites
        import subprocess as _sp
        tmp = output_path + ".tmp.webm"
        _sp.run(["ffmpeg", "-ss", "12", "-i", raw, "-c", "copy", tmp, "-y"],
                capture_output=True)
        if os.path.exists(tmp) and os.path.getsize(tmp) > 20000:
            os.rename(tmp, output_path)
        else:
            os.rename(raw, output_path)  # fallback: no trim
    return output_path


def record(url: str, output_path: str, total_duration_ms: int = 30000) -> str:
    return asyncio.run(record_site(url, output_path, total_duration_ms))


# Fix missing import
from playwright.async_api import async_playwright


async def _find_inner_page(home_url: str) -> str:
    """Find a secondary page URL (features, pricing, about, docs) from the homepage."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport=VIEWPORT,
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
            is_mobile=True,
        )
        page = await context.new_page()
        try:
            try:
                await page.goto(home_url, wait_until="networkidle", timeout=25000)
            except Exception:
                await page.goto(home_url, wait_until="domcontentloaded", timeout=15000)
            await asyncio.sleep(1.0)
            # Find nav links — also include hash anchors for single-page sites
            candidates = await page.evaluate("""() => {
                const priority = ['feature', 'pricing', 'about', 'product', 'solution', 'how', 'docs', 'use'];
                const skip = ['terms', 'privacy', 'cookie', 'login', 'signup', 'contact', 'blog', 'press', 'careers', 'legal', 'support'];
                const links = [...document.querySelectorAll("a[href]")];
                const base = new URL(window.location.href);
                const found = []; const seen = new Set();
                for (const a of links) {
                    try {
                        const u = new URL(a.href, base);
                        if (u.hostname !== base.hostname) continue;
                        const path = (u.pathname + u.hash).toLowerCase();
                        if (path === "/" || path === "") continue;
                        if (skip.some(k => path.includes(k))) continue;
                        if (seen.has(path)) continue; seen.add(path);
                        const score = priority.findIndex(k => path.includes(k));
                        if (score >= 0) found.push({url: u.href, score});
                        else if (u.hash || u.pathname.split("/").length >= 2) found.push({url: u.href, score: 50});
                    } catch {}
                }
                found.sort((a, b) => a.score - b.score);
                return found.slice(0, 5).map(f => f.url);
            }""")
            await context.close()
            await browser.close()
            if candidates:
                return candidates[0]
            # No real inner page found
            return None
        except Exception:
            await context.close()
            await browser.close()
            return None


def find_inner_page(home_url: str) -> str | None:
    return asyncio.run(_find_inner_page(home_url))


def record_inner(url: str, output_path: str, total_duration_ms: int = 19000) -> str:
    """Record an inner page — same cookie+trim logic as record()."""
    return asyncio.run(record_site(url, output_path, total_duration_ms))


async def _record_continuation(url: str, output_path: str, total_duration_ms: int = 19000,
                                start_from_bottom: bool = False) -> str:
    """
    Record continuing from where the first recording left off (bottom of page).
    Uses slower scroll (2.5s per section) to show different content.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    video_dir = os.path.dirname(output_path)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--force-device-scale-factor=2", "--autoplay-policy=no-user-gesture-required"],
        )
        # Phase 1: accept cookies without recording
        prep_context = await browser.new_context(
            viewport=VIEWPORT,
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
            is_mobile=True, has_touch=True, device_scale_factor=DEVICE_SCALE,
        )
        prep_page = await prep_context.new_page()
        await prep_page.route("**/*.{exe,zip,tar,gz}", lambda r: r.abort())
        try:
            await prep_page.goto(url, wait_until="networkidle", timeout=30000)
        except Exception:
            await prep_page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(1.5)
        await asyncio.sleep(1.0)
        await _accept_cookies(prep_page)
        await asyncio.sleep(0.8)
        cookies = await prep_context.cookies()
        await prep_context.close()

        # Phase 2: record from bottom half of page
        rec_context = await browser.new_context(
            viewport=VIEWPORT,
            record_video_dir=video_dir,
            record_video_size={"width": 780, "height": 1688},
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
            is_mobile=True, has_touch=True, device_scale_factor=DEVICE_SCALE,
        )
        if cookies:
            await rec_context.add_cookies(cookies)
        page = await rec_context.new_page()
        await page.route("**/*.{exe,zip,tar,gz}", lambda r: r.abort())
        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
        except Exception:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(1.5)
        await _accept_cookies(page)
        await asyncio.sleep(0.5)
        await _block_videos(page)

        page_height = await page.evaluate("document.body.scrollHeight")
        viewport_h = VIEWPORT["height"]
        max_scroll = max(0, page_height - viewport_h)

        if start_from_bottom and max_scroll > 0:
            # Jump to 55% of the page (just past where first recording ended)
            start_y = int(max_scroll * 0.55)
            await page.evaluate(f"window.scrollTo(0, {start_y})")
            await asyncio.sleep(1.5)  # pause to show starting position
        else:
            await asyncio.sleep(1.5)

        # Get sections from current position downward
        sections = await _get_sections(page)
        current_y = await page.evaluate("window.scrollY")
        # Only sections below current position
        sections = [s for s in sections if s > current_y + 50][:5]
        if not sections:
            sections = [max_scroll]  # scroll to bottom

        pause_per_section = 2.5  # slower than first recording
        for target_y in sections:
            diff = target_y - current_y
            if diff <= 0:
                continue
            steps = max(30, abs(diff) // 10)
            step_px = diff / steps
            for _ in range(steps):
                await page.evaluate(f"window.scrollBy({{top: {step_px:.1f}, behavior: 'instant'}})")
                await asyncio.sleep(0.04)
            current_y = target_y
            await asyncio.sleep(pause_per_section)

        await asyncio.sleep(1)
        await rec_context.close()
        await browser.close()

    # Rename and trim
    videos = sorted(
        [f for f in os.listdir(video_dir) if f.endswith(".webm")],
        key=lambda f: os.path.getmtime(os.path.join(video_dir, f)), reverse=True,
    )
    if videos:
        raw = os.path.join(video_dir, videos[0])
        import subprocess as _sp
        tmp = output_path + ".tmp.webm"
        _sp.run(["ffmpeg", "-ss", "12", "-i", raw, "-c", "copy", tmp, "-y"], capture_output=True)
        if os.path.exists(tmp) and os.path.getsize(tmp) > 20000:
            os.rename(tmp, output_path)
        else:
            os.rename(raw, output_path)
    return output_path


def record_continuation(url: str, output_path: str, total_duration_ms: int = 19000) -> str:
    """Record the lower half of the same page — for single-page sites."""
    return asyncio.run(_record_continuation(url, output_path, total_duration_ms, start_from_bottom=True))
