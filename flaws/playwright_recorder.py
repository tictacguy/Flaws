import asyncio
import os
from playwright.async_api import async_playwright

VIEWPORT = {"width": 390, "height": 844}
DEVICE_SCALE = 2  # 780x1688 effective — HD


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


async def _block_videos(page):
    """Replace video elements with colored placeholders to avoid black frames."""
    await page.add_style_tag(content="""
        video, iframe[src*="youtube"], iframe[src*="vimeo"],
        iframe[src*="loom"], iframe[src*="wistia"] {
            visibility: hidden !important;
        }
        video::before {
            content: '' !important;
            display: block !important;
            background: #1a1a2e !important;
            width: 100% !important;
            height: 100% !important;
        }
    """)
    # Pause all videos
    await page.evaluate("""() => {
        document.querySelectorAll('video').forEach(v => {
            v.pause();
            v.removeAttribute('autoplay');
            v.style.visibility = 'hidden';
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
        context = await browser.new_context(
            viewport=VIEWPORT,
            record_video_dir=video_dir,
            record_video_size={"width": 780, "height": 1688},
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
            is_mobile=True,
            has_touch=True,
            device_scale_factor=DEVICE_SCALE,
        )
        page = await context.new_page()

        # Block heavy resources to speed up load
        await page.route("**/*.{mp4,webm,ogg,mov,avi}", lambda r: r.abort())

        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
        except Exception:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(1.5)  # let hero render

        # Block video elements after load
        await _block_videos(page)

        sections = await _get_sections(page)
        page_height = await page.evaluate("document.body.scrollHeight")
        viewport_h = VIEWPORT["height"]

        # Cap at 5 sections, 1.5s each = ~10s of visible content
        sections = sections[:5]
        if not sections or sections[-1] < max(0, page_height - viewport_h) - 300:
            sections.append(max(0, page_height - viewport_h))
        sections = sections[:5]

        pause_per_section = 1.5  # 1.5s per section
        current_y = 0

        for i, target_y in enumerate(sections):
            if i == 0:
                await asyncio.sleep(2.0)  # 2s on hero
                continue

            diff = target_y - current_y
            steps = max(25, abs(diff) // 12)
            step_px = diff / steps
            for _ in range(steps):
                await page.evaluate(f"window.scrollBy({{top: {step_px:.1f}, behavior: 'instant'}})")
                await asyncio.sleep(0.035)

            current_y = target_y
            await asyncio.sleep(pause_per_section)

        await asyncio.sleep(1)
        await context.close()
        await browser.close()

    videos = sorted(
        [f for f in os.listdir(video_dir) if f.endswith(".webm")],
        key=lambda f: os.path.getmtime(os.path.join(video_dir, f)),
        reverse=True,
    )
    if videos:
        os.rename(os.path.join(video_dir, videos[0]), output_path)
    return output_path


def record(url: str, output_path: str, total_duration_ms: int = 30000) -> str:
    return asyncio.run(record_site(url, output_path, total_duration_ms))
