"""Builds epg.xml (the show-time guide) for every channel in roku.m3u.
Runs by itself on GitHub every few hours - see .github/workflows/guide.yml.
Channels with no published schedule get one long block with their description."""
import gzip, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

BASE = "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/"
FEEDS = ["PlutoTV/ca", "Plex/ca", "SamsungTVPlus/ca", "PlutoTV/us", "PlutoTV/gb",
         "SamsungTVPlus/us", "SamsungTVPlus/gb", "Roku/all"]
FMT = "%Y%m%d%H%M%S %z"
now = datetime.now(timezone.utc)
first, last = now - timedelta(hours=2), now + timedelta(hours=30)

channels = {}   # id -> (name, type, description)
ext = None
for line in open("roku.m3u", encoding="utf-8"):
    line = line.strip()
    if line.startswith("#EXTINF"):
        name = line.split(",", 1)[1].strip()
        cid = re.search(r'tvg-id="([^"]*)"', line).group(1) or name
        ext = cid
        channels[cid] = (name, "", "")
    elif line.startswith("#DESC:") and ext:
        kind, _, desc = line[6:].partition(" | ")
        channels[ext] = (channels[ext][0], kind, desc)

root = ET.Element("tv")
have, loaded = {}, 0
for feed in FEEDS:
    try:
        raw = gzip.decompress(urllib.request.urlopen(BASE + feed + ".xml.gz", timeout=60).read())
        tree = ET.fromstring(raw)
    except Exception as e:
        print("skipped", feed, e)
        continue
    loaded += 1
    for p in tree.iter("programme"):
        cid = p.get("channel")
        if cid not in channels or have.get(cid, feed) != feed:
            continue
        a, b = (datetime.strptime(p.get(k), FMT) for k in ("start", "stop"))
        if b <= first or a >= last:
            continue
        have[cid] = feed
        q = ET.SubElement(root, "programme", start=p.get("start"), stop=p.get("stop"), channel=cid)
        ET.SubElement(q, "title").text = p.findtext("title") or channels[cid][1]
        d = p.findtext("desc") or ""
        ET.SubElement(q, "desc").text = d if len(d) <= 220 else d[:217].rsplit(" ", 1)[0] + "..."
if not loaded:
    sys.exit("No guide could be downloaded; keeping the old one.")

for cid, (name, kind, desc) in channels.items():
    if cid in have:
        continue
    q = ET.SubElement(root, "programme", channel=cid,
                      start=first.strftime(FMT), stop=(now + timedelta(days=7)).strftime(FMT))
    ET.SubElement(q, "title").text = kind or name
    ET.SubElement(q, "desc").text = desc

ET.ElementTree(root).write("epg.xml", encoding="utf-8", xml_declaration=True)
print(f"{len(channels)} channels, {len(have)} with show times, {len(root)} shows")
