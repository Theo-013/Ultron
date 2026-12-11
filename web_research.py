"""Opt-in public web sources. Attachments stay inside Ultron."""

import html
import json
import re
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

WIKI_SEARCH = "https://en.wikipedia.org/w/rest.php/v1/search/page"


def search_web(query, fetch=urlopen):
    query = " ".join(query.split())[:350]
    if not query:
        raise ValueError("Enter a public search query for web research.")
    request = Request(WIKI_SEARCH + "?" + urlencode({"q": query, "limit": 5}), headers={
        "User-Agent": "Ultron/1.0 (https://github.com/Theo-013/Ultron)",
        "Accept": "application/json",
    })
    try:
        with fetch(request, timeout=15) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        raise ValueError("Wikipedia search is unavailable. Try again or use local documents.") from error
    sources = []
    for page in data.get("pages", [])[:5]:
        key = page.get("key")
        excerpt = html.unescape(re.sub(r"<[^>]*>", "", page.get("excerpt") or "")).strip()
        if key and excerpt:
            url = "https://en.wikipedia.org/wiki/" + quote(key, safe="")
            name = f"{page.get('title') or key} ({url})"
            sources.append((name, excerpt, ""))
    if not sources:
        raise ValueError("Wikipedia returned no readable results for that search.")
    return sources
