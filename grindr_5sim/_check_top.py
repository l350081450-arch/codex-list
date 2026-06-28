import sys, re, xml.etree.ElementTree as ET
ui = sys.stdin.read()
# Show ALL elements with bounds, sorted by y
elems = []
for node in ET.fromstring(ui).iter():
    b = node.get("bounds", "")
    t = node.get("text", "")
    d = node.get("content-desc", "")
    rid = node.get("resource-id", "")
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", b)
    if m:
        y1 = int(m.group(2))
        y2 = int(m.group(4))
        if y1 < 800:  # top portion only
            cx = (int(m.group(1)) + int(m.group(3))) // 2
            cy = (y1 + y2) // 2
            elems.append((cy, cx, rid, t, d))
elems.sort()
for cy, cx, rid, t, d in elems:
    print(f"y={cy} x={cx} rid={rid[:40]} t={t!r} d={d!r}")
