import sys, re, xml.etree.ElementTree as ET
ui = sys.stdin.read()
for node in ET.fromstring(ui).iter():
    if node.get("clickable") == "true":
        b = node.get("bounds", "")
        m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", b)
        if m:
            cx = (int(m.group(1)) + int(m.group(3))) // 2
            cy = (int(m.group(2)) + int(m.group(4))) // 2
            t = node.get("text", "")
            d = node.get("content-desc", "")
            rid = node.get("resource-id", "")
            print(f"({cx},{cy}) rid={rid} t={t!r} d={d!r}")
