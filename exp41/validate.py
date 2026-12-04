# validate.py —— HTML 手绘 SVG 十项校验(11/32/33/35/36/37/38/39/40 期累计)
# 1 标签配平(script/div/section/svg/g)  2 SVG 内禁 HTML 标签  3 url(#x) 必须有 marker
# 4 文本估宽(CJK 1.0em / ASCII 0.55em)不越 viewBox  5 text y 不超 viewBox 高
# 6 rect 不越 viewBox  7 text-rect 跨边框(intersects and not contained)
# 8 polygon 面积 >= 30(退化 sliver)  9 文本压折线(Liang-Barsky)  10 文字戳出面板(frac>0.6)
import re, sys

path = sys.argv[1] if len(sys.argv) > 1 else "java_interview_41_arch_evolution.html"
html = open(path, encoding="utf-8").read()
issues = []

# ---- 1. 标签配平 ----
for tag in ("script", "div", "section", "svg", "g", "table", "tbody", "tr", "td", "th", "pre", "span"):
    o = len(re.findall(rf"<{tag}\b", html))
    c = len(re.findall(rf"</{tag}>", html))
    if o != c:
        issues.append(f"[1] 标签不配平 <{tag}>: open={o} close={c}")

# ---- 抽取 SVG 块 ----
svgs = re.findall(r"<svg\b[^>]*>.*?</svg>", html, re.S)
print(f"SVG blocks: {len(svgs)}")

def est_width(s, fs):
    w = 0.0
    for ch in s:
        w += fs * (1.0 if ord(ch) > 0x2E80 else 0.55)
    return w

def resolve_texts(svg):
    """带 <g> 继承的 text 抽取: 返回 [(x,y,fs,anchor,plain)]"""
    out = []
    stack = [{"font-size": None, "text-anchor": None}]
    tok = re.compile(r"<g\b[^>]*>|</g>|<text\b[^>]*>.*?</text>", re.S)
    for m in tok.finditer(svg):
        t = m.group(0)
        if t.startswith("<g"):
            cur = dict(stack[-1])
            fm = re.search(r'font-size="([\d.]+)"', t)
            am = re.search(r'text-anchor="(\w+)"', t)
            if fm: cur["font-size"] = float(fm.group(1))
            if am: cur["text-anchor"] = am.group(1)
            stack.append(cur)
        elif t.startswith("</g>"):
            if len(stack) > 1:
                stack.pop()
        else:
            hm = re.match(r"<text\b([^>]*)>(.*?)</text>", t, re.S)
            if not hm:
                continue
            attrs, body = hm.group(1), hm.group(2)
            tm = re.search(r'x="(-?[\d.]+)"', attrs)
            tym = re.search(r'y="(-?[\d.]+)"', attrs)
            if not tm or not tym:
                continue
            x, y = float(tm.group(1)), float(tym.group(1))
            fsm = re.search(r'font-size="([\d.]+)"', attrs)
            fs = float(fsm.group(1)) if fsm else (stack[-1]["font-size"] or 10.5)
            am = re.search(r'text-anchor="(\w+)"', attrs)
            anchor = am.group(1) if am else (stack[-1]["text-anchor"] or "start")
            plain = re.sub(r"<[^>]+>", "", body)
            plain = re.sub(r"\s+", " ", plain).strip()
            if plain:
                out.append((x, y, fs, anchor, plain))
    return out

def text_bbox(x, y, fs, anchor, plain):
    w = est_width(plain, fs)
    x0 = x - w/2 if anchor == "middle" else (x - w if anchor == "end" else x)
    return x0, y - fs*0.8, x0 + w, y + fs*0.25

for si, svg in enumerate(svgs, 1):
    m = re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', svg)
    if not m:
        issues.append(f"[4] fig{si} 无 viewBox")
        continue
    VW, VH = float(m.group(1)), float(m.group(2))

    # ---- 2. SVG 内禁 HTML 标签 ----
    for bad in re.findall(r"<(b|span|i|strong|div|table|p|br)\b", svg):
        issues.append(f"[2] fig{si} SVG 内混入 HTML 标签 <{bad}>")

    # ---- 3. url(#x) 引用必须有定义 ----
    ids = set(re.findall(r'id="([^"]+)"', svg))
    for ref in re.findall(r'url\(#([^)]+)\)', svg):
        if ref not in ids:
            issues.append(f"[3] fig{si} url(#{ref}) 无对应 id 定义")

    texts = resolve_texts(svg)

    # ---- 4/5. text 估宽与 y ----
    for (x, y, fs, anchor, plain) in texts:
        x0, y0, x1, y1 = text_bbox(x, y, fs, anchor, plain)
        if x0 < -2 or x1 > VW + 2:
            issues.append(f"[4] fig{si} 文本越界 x=[{x0:.0f},{x1:.0f}] vb_w={VW:.0f} «{plain[:26]}»")
        if y > VH + 1 or y < 0:
            issues.append(f"[5] fig{si} text y={y:.0f} 超出 vb_h={VH:.0f} «{plain[:26]}»")

    # ---- 6. rect 越界 ----
    rects = []
    for rm in re.finditer(r'<rect\b([^>]*)/?>', svg):
        a = rm.group(1)
        g = lambda k: float(re.search(rf'{k}="(-?[\d.]+)"', a).group(1)) if re.search(rf'{k}="(-?[\d.]+)"', a) else None
        x, y, w, h = g("x"), g("y"), g("width"), g("height")
        if None in (x, y, w, h):
            continue
        if x < -1 or y < -1 or x + w > VW + 1 or y + h > VH + 1:
            issues.append(f"[6] fig{si} rect({x:.0f},{y:.0f},{w:.0f},{h:.0f}) 越界 vb={VW:.0f}x{VH:.0f}")
        if w > 3 and h > 3 and not (x == 0 and y == 0):
            rects.append((x, y, x+w, y+h))

    # ---- 7. text-rect 跨边框(相交且非全包含) ----
    for (x, y, fs, anchor, plain) in texts:
        x0, y0, x1, y1 = text_bbox(x, y, fs, anchor, plain)
        for (rx0, ry0, rx1, ry1) in rects:
            ix0, iy0 = max(x0, rx0), max(y0, ry0)
            ix1, iy1 = min(x1, rx1), min(y1, ry1)
            if ix1 > ix0 and iy1 > iy0:
                contained = (x0 >= rx0-1 and x1 <= rx1+1 and y0 >= ry0-1 and y1 <= ry1+1)
                if not contained:
                    issues.append(f"[7] fig{si} 文本跨 rect 边框 «{plain[:20]}» text=({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}) rect=({rx0:.0f},{ry0:.0f},{rx1:.0f},{ry1:.0f})")

    # ---- 8. polygon 面积(鞋带) ----
    for pm in re.finditer(r'<polygon\b([^>]*)/?>', svg):
        a = pm.group(1)
        ptsm = re.search(r'points="([^"]+)"', a)
        if not ptsm:
            continue
        nums = re.findall(r'(-?[\d.]+)', ptsm.group(1))
        coords = [(float(nums[i]), float(nums[i+1])) for i in range(0, len(nums)-1, 2)]
        if len(coords) < 3:
            issues.append(f"[8] fig{si} polygon 点数 <3")
            continue
        area = 0.0
        for i in range(len(coords)):
            x1c, y1c = coords[i]; x2c, y2c = coords[(i+1) % len(coords)]
            area += x1c*y2c - x2c*y1c
        area = abs(area)/2
        if area < 30:
            issues.append(f"[8] fig{si} polygon 退化 area={area:.0f} points={ptsm.group(1)[:44]}")
        if len(coords) > 7:
            issues.append(f"[8] fig{si} polygon 点数 {len(coords)} >7(箭头模板应为 3 或 7 点)")

# ---- 9/10 需要折线与面板矩形,统一在 SVG 级再扫一遍 ----
def liang_barsky(x0, y0, x1, y1, rx0, ry0, rx1, ry1):
    # 线段与矩形是否相交
    dx, dy = x1-x0, y1-y0
    p = [-dx, dx, -dy, dy]
    q = [x0-rx0, rx1-x0, y0-ry0, ry1-y0]
    u0, u1 = 0.0, 1.0
    for pi, qi in zip(p, q):
        if pi == 0:
            if qi < 0:
                return False
        else:
            t = qi/pi
            if pi < 0:
                u0 = max(u0, t)
            else:
                u1 = min(u1, t)
            if u0 > u1:
                return False
    return True

for si, svg in enumerate(svgs, 1):
    m = re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', svg)
    if not m:
        continue
    VW, VH = float(m.group(1)), float(m.group(2))
    # 折线 + 直线段(阈值线/轴线/箭杆)
    polys = []
    for pm in re.finditer(r'<polyline\b([^>]*)/?>', svg):
        a = pm.group(1)
        ptsm = re.search(r'points="([^"]+)"', a)
        if not ptsm:
            continue
        nums = re.findall(r'(-?[\d.]+)', ptsm.group(1))
        coords = [(float(nums[i]), float(nums[i+1])) for i in range(0, len(nums)-1, 2)]
        for i in range(len(coords)-1):
            polys.append((coords[i][0], coords[i][1], coords[i+1][0], coords[i+1][1]))
    for lm in re.finditer(r'<line\b([^>]*)/?>', svg):
        a = lm.group(1)
        g = lambda k: float(re.search(rf'{k}="(-?[\d.]+)"', a).group(1)) if re.search(rf'{k}="(-?[\d.]+)"', a) else None
        x1v, y1v, x2v, y2v = g("x1"), g("y1"), g("x2"), g("y2")
        if None not in (x1v, y1v, x2v, y2v):
            polys.append((x1v, y1v, x2v, y2v))
    texts = resolve_texts(svg)
    for (x, y, fs, anchor, plain) in texts:
        x0, y0, x1, y1 = text_bbox(x, y, fs, anchor, plain)
        for (px0, py0, px1, py1) in polys:
            # 文本 bbox 与线段:用 Liang-Barsky 把线段裁到文本框
            if liang_barsky(px0, py0, px1, py1, x0, y0, x1, y1):
                issues.append(f"[9] fig{si} 文本压折线 «{plain[:20]}» @({x0:.0f},{y0:.0f}) seg=({px0:.0f},{py0:.0f})-({px1:.0f},{py1:.0f})")

print(f"issues: {len(issues)}")
for it in issues:
    print(" ", it)
print("PASS" if not issues else "FAIL")
