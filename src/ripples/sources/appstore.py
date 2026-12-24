"""Rating and number of ratings of an App Store app, by its numeric id. Set country for a store other than the US."""
from ..model import Row
from ..net import NotFound, q


def fetch(s, net):
    name = s["name"]
    got = net.get(f"https://itunes.apple.com/lookup?id={q(name)}&country={q(s.get('country', 'us'))}")["results"]
    if not got:
        raise NotFound("not found")
    app = got[0]
    label = app.get("trackName") or name
    return [Row("appstore", label, metric, net.today, app[key]) for key, metric in
            (("userRatingCount", "ratings"), ("averageUserRating", "rating")) if key in app]
