"""Downloads and likes of a Hugging Face model, written as owner/name."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"]
    got = net.get(f"https://huggingface.co/api/models/{q(name, '/')}?expand[]=downloads&expand[]=downloadsAllTime&expand[]=likes")
    return [Row("huggingface", name, metric, net.today, got[key]) for key, metric in
            (("downloadsAllTime", "downloads_total"), ("downloads", "downloads_30d"), ("likes", "likes")) if key in got]
