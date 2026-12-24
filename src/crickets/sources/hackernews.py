"""Stories linking to your URL, found through Algolia's search, and whether one is on the front page now."""
from ..model import Post, Row, utc_time
from ..net import q


def points_to(url, link):
    """True if url is the link or something under it: repo doesn't match repo-extra."""
    url, link = (url or "").lower().split("://")[-1].removeprefix("www."), link.lower()
    return url.startswith(link) and url[len(link):][:1] in ("", "/", "?", "#") or url.rstrip("/") == link + ".git"


def fetch(s, net):
    link = s["url"]
    got = net.get(f"https://hn.algolia.com/api/v1/search_by_date?tags=story&query={q(link)}&restrictSearchableAttributes=url&hitsPerPage=50")
    hits = [h for h in got["hits"] if points_to(h.get("url"), link)]
    out = [Post("hackernews", h.get("title") or "(no title)", f"https://news.ycombinator.com/item?id={h['objectID']}",
                utc_time(h["created_at"]), h.get("points"), h.get("num_comments")) for h in hits]
    if hits:
        top = net.get("https://hacker-news.firebaseio.com/v0/topstories.json")
        ranks = [top.index(int(h["objectID"])) + 1 for h in hits if int(h["objectID"]) in top]
        if ranks and min(ranks) <= 30:
            out.append(Row("hackernews", link, "front_page", net.today, min(ranks)))
    return out
