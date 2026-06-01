import os
import random
import requests

# Mixkit CC0 short jingles/outros — varied styles
OUTRO_SFXS = [
    "2869",  # success notification
    "2018",  # positive notification
    "2571",  # achievement bell
    "2572",  # game level up
    "2574",  # interface notification
    "2576",  # positive beep
    "2869",  # success chime
    "1003",  # tada fanfare (longer)
    "2867",  # correct answer
    "2868",  # unlock achievement
]

BASE_URL = "https://assets.mixkit.co/active_storage/sfx/{id}/{id}-preview.mp3"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


def download_outro_sfx(output_path: str) -> str | None:
    """Download a random outro SFX. Returns path or None."""
    sfx_ids = OUTRO_SFXS.copy()
    random.shuffle(sfx_ids)
    for sfx_id in sfx_ids[:4]:  # try up to 4
        try:
            url = BASE_URL.format(id=sfx_id)
            r = requests.get(url, timeout=8, headers=HEADERS)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(r.content)
                print(f"   🔔  SFX downloaded: mixkit-{sfx_id}")
                return output_path
        except Exception:
            continue
    print("   ⚠️  SFX download failed, skipping")
    return None
