import os
import requests
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

PH_API_KEY = os.getenv("PH_API_KEY")
PH_API_SECRET = os.getenv("PH_API_SECRET")

_token_cache = {}

def _get_token() -> str:
    if _token_cache.get("token"):
        return _token_cache["token"]
    resp = requests.post(
        "https://api.producthunt.com/v2/oauth/token",
        json={
            "client_id": PH_API_KEY,
            "client_secret": PH_API_SECRET,
            "grant_type": "client_credentials",
        },
    )
    resp.raise_for_status()
    _token_cache["token"] = resp.json()["access_token"]
    return _token_cache["token"]

QUERY = """
query {
  posts(order: VOTES, postedAfter: "%s", postedBefore: "%s", first: 50) {
    edges {
      node {
        id
        name
        tagline
        description
        url
        website
        votesCount
        topics { edges { node { name } } }
        thumbnail { url }
        media { url type }
      }
    }
  }
}
"""

SKIP_DOMAINS = ("github.com", "gitlab.com", "bitbucket.org", "npmjs.com", "pypi.org")

# Topics that indicate AI/SaaS/productivity tools we want
ALLOW_TOPICS = {
    "artificial intelligence", "machine learning", "productivity", "developer tools",
    "saas", "no-code", "automation", "marketing", "design tools", "analytics",
    "writing", "sales", "customer support", "email", "api", "data",
    "finance", "recruiting", "project management", "education",
}
# Topics/keywords we want to skip
SKIP_TOPICS = {"gaming", "nft", "crypto", "blockchain", "web3", "defi", "metaverse"}
SKIP_KEYWORDS = ("game", "nft", "crypto", "blockchain", "web3", "defi", "metaverse", "casino")


def _fetch_posts(after: str, before: str) -> list[dict]:
    resp = requests.post(
        "https://api.producthunt.com/v2/api/graphql",
        json={"query": QUERY % (after, before)},
        headers={"Authorization": f"Bearer {_get_token()}", "Content-Type": "application/json"},
    )
    resp.raise_for_status()
    return [e["node"] for e in resp.json()["data"]["posts"]["edges"]]


def _is_valid_product(node: dict) -> bool:
    website = node.get("website", "") or ""
    if any(d in website for d in SKIP_DOMAINS):
        return False
    name_tag = (node.get("name", "") + " " + node.get("tagline", "")).lower()
    if any(kw in name_tag for kw in SKIP_KEYWORDS):
        return False
    topics = {t["node"]["name"].lower() for t in (node.get("topics") or {}).get("edges", [])}
    if topics & SKIP_TOPICS:
        return False
    return True


def get_top_launches(limit: int = 1) -> list[dict]:
    """Top N from today (for /top command — manual trigger)."""
    from datetime import date, timedelta
    today = date.today()
    after = today.isoformat() + "T00:00:00Z"
    before = (today + timedelta(days=1)).isoformat() + "T00:00:00Z"
    nodes = _fetch_posts(after, before)
    return [n for n in nodes if _is_valid_product(n)][:limit]


def get_yesterday_top(limit: int = 6) -> list[dict]:
    """Top N from yesterday, filtered to AI/SaaS/tool only."""
    from datetime import date, timedelta
    yesterday = date.today() - timedelta(days=1)
    after = yesterday.isoformat() + "T00:00:00Z"
    before = date.today().isoformat() + "T00:00:00Z"
    nodes = _fetch_posts(after, before)
    return [n for n in nodes if _is_valid_product(n)][:limit]
