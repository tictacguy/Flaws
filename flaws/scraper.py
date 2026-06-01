import os
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

HEADERS = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"}


def resolve_url(url: str) -> str:
    try:
        r = requests.get(url, headers=HEADERS, timeout=10, allow_redirects=True)
        return r.url
    except Exception:
        return url


def _extract_accent_color(soup: BeautifulSoup) -> str:
    for style in soup.find_all("style"):
        text = style.string or ""
        match = re.search(
            r'--(?:primary|accent|brand|color-primary|main)[^:]*:\s*(#[0-9a-fA-F]{3,6})',
            text
        )
        if match:
            return match.group(1).strip()
    for btn in soup.find_all(["a", "button"], class_=re.compile(r"btn|cta|primary", re.I)):
        style_attr = btn.get("style", "")
        match = re.search(r'background(?:-color)?:\s*(#[0-9a-fA-F]{3,6})', style_attr)
        if match:
            return match.group(1)
    return "#6366F1"


def _extract_structure(soup: BeautifulSoup) -> list[dict]:
    structure = []
    candidates = soup.find_all(["section", "article"])
    if len(candidates) < 2:
        candidates = [
            d for d in soup.find_all("div")
            if d.find(["h1", "h2", "h3"]) and len(d.get_text(strip=True)) > 100
        ][:10]

    for el in candidates[:10]:
        heading_el = el.find(["h1", "h2", "h3"])
        heading = heading_el.get_text(strip=True) if heading_el else ""
        text = el.get_text(separator=" ", strip=True)
        if heading:
            text = text.replace(heading, "").strip()
        text = re.sub(r'\s+', ' ', text)[:200]

        section_type = "feature"
        lower = (heading + " " + text).lower()
        if any(w in lower for w in ["hero", "welcome", "introducing", "meet"]):
            section_type = "hero"
        elif any(w in lower for w in ["price", "plan", "free", "pro", "$"]):
            section_type = "pricing"
        elif any(w in lower for w in ["how it work", "step", "get started"]):
            section_type = "how"
        elif any(w in lower for w in ["testimonial", "review", "customer"]):
            section_type = "social_proof"

        if heading or len(text) > 50:
            structure.append({"type": section_type, "heading": heading, "text": text})

    return structure


def scrape(url: str, output_dir: str) -> dict:
    url = resolve_url(url)
    os.makedirs(output_dir, exist_ok=True)

    resp = requests.get(url, headers=HEADERS, timeout=15)
    soup = BeautifulSoup(resp.text, "html.parser")

    title = soup.title.string.strip() if soup.title else ""
    headings = [h.get_text(strip=True) for h in soup.find_all(["h1", "h2", "h3"]) if h.get_text(strip=True)]
    paragraphs = [p.get_text(strip=True) for p in soup.find_all("p") if len(p.get_text(strip=True)) > 40]
    accent_color = _extract_accent_color(soup)
    structure = _extract_structure(soup)

    # Extract video URLs (mp4/webm) from page
    video_urls = []
    for tag in soup.find_all(["video", "source"]):
        for attr in ["src", "data-src"]:
            vsrc = tag.get(attr)
            if vsrc:
                full = urljoin(url, vsrc)
                if any(full.lower().endswith(ext) for ext in [".mp4", ".webm", ".mov"]):
                    video_urls.append(full)
    for meta in soup.find_all("meta", property="og:video"):
        cv = meta.get("content", "")
        if cv:
            video_urls.append(cv)
    video_urls = list(dict.fromkeys(video_urls))[:3]

    return {
        "title": title,
        "headings": headings[:10],
        "paragraphs": paragraphs[:6],
        "accent_color": accent_color,
        "structure": structure,
        "assets": [],
        "video_urls": video_urls,
    }
