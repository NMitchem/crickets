"""How many packages depend on yours. Written as npm/name, or pypi/name, cargo/name, maven/name, go/name.

npm's own count comes from its search, and cargo's from crates.io. The others come from deps.dev, which counts
dependents of one version (the current default), so the name shows which.
"""
from ..model import Row
from ..net import NotFound, q


def fetch(s, net):
    system, _, name = s["name"].partition("/")
    if system == "npm":
        got = net.get(f"https://registry.npmjs.org/-/v1/search?text={q(name)}&size=20")["objects"]
        for o in got:
            if o["package"]["name"] == name:
                return [Row("dependents", s["name"], "dependents", net.today, int(o["dependents"]))]
        raise NotFound("not found in npm's search")
    if system == "cargo":
        got = net.get(f"https://crates.io/api/v1/crates/{q(name)}/reverse_dependencies?per_page=1")
        return [Row("dependents", s["name"], "dependents", net.today, got["meta"]["total"])]
    base = f"https://api.deps.dev/v3alpha/systems/{q(system)}/packages/{q(name)}"
    version = next(v["versionKey"]["version"] for v in net.get(base)["versions"] if v.get("isDefault"))
    got = net.get(f"{base}/versions/{q(version)}:dependents")
    if not got["dependentCount"]:       # deps.dev often has nothing yet for a new version, which is not the same as none
        raise NotFound(f"deps.dev lists no dependents of {version}; that may only mean it hasn't counted them")
    return [Row("dependents", f"{s['name']}@{version}", "dependents", net.today, got["dependentCount"])]
