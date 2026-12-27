"""Curated local artwork for the Open Road starter only.

Resolve against already-visible runtime profiles. Defaults never write to the
world registry and never override manually imported or assigned artwork.
"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

ART_ROOT = Path(__file__).resolve().parents[2] / "docs/design/artwork/the-open-road"
# Flow truncated some filenames with a Unicode ellipsis. Match the stable
# exporter suffix instead of depending on the original filename encoding.
ASSETS = {
    ("location", "stoneglass harbor"): "stoneglass-harbor.png",
    ("location", "tidewatch pier"): "*_ea94f37f.jpg",
    ("location", "lantern market"): "*_c3a23a5c.jpg",
    ("npc", "mara kell"): "*_2493a830.jpg",
    ("npc", "tomas vorn"): "*_b634386f.jpg",
    ("npc", "old bram"): "*_4408ad76.jpg",
    ("creature", "brinecrawler"): "*_6c72adb1.jpg",
    ("item", "ashwood spear"): "*_1c194587.jpg",
    ("item", "watch cloak"): "*_88c2faa4.jpg",
}


@lru_cache(maxsize=32)
def _digest(path: Path, modified: int, size: int) -> str:
    return sha256(path.read_bytes()).hexdigest()


def bundled_asset(profile, starter_id):
    if starter_id != "open_road":
        return None
    pattern = ASSETS.get((profile.kind, profile.name.strip().casefold()))
    if not pattern:
        return None
    matches = list(ART_ROOT.glob(pattern))
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError(f"Ambiguous bundled artwork: {pattern}")
    path = matches[0]
    stat = path.stat()
    return path, _digest(path, stat.st_mtime_ns, stat.st_size)
