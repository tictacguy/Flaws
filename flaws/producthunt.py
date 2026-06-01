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
  posts(order: VOTES, postedAfter: "%s", first: 20) {
    edges {
      node {
        id
        name
        tagline
        description
        url
        website
        votesCount
        thumbnail { url }
        media { url type }
      }
    }
  }
}
"""

def get_top_launches(limit: int = 1) -> list[dict]:
    from datetime import date
    today = date.today().isoformat() + "T00:00:00Z"
    resp = requests.post(
        "https://api.producthunt.com/v2/api/graphql",
        json={"query": QUERY % today},
        headers={"Authorization": f"Bearer {_get_token()}", "Content-Type": "application/json"},
    )
    resp.raise_for_status()
    edges = resp.json()["data"]["posts"]["edges"]
    # Filter out GitHub repos and other non-product sites
    SKIP_DOMAINS = ("github.com", "gitlab.com", "bitbucket.org", "npmjs.com", "pypi.org")
    products = []
    for e in edges:
        node = e["node"]
        website = node.get("website", "") or ""
        if any(d in website for d in SKIP_DOMAINS):
            continue
        products.append(node)
        if len(products) >= limit:
            break
    return products
