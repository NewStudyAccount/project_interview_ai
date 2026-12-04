# mdcheck v2: 上传前体检 —— 标题计数 / 围栏外尖括号 / H2 误解析风险段
# 风险段规则(11/32/33/35/36/37 期踩坑总结):
#   A. 以 **加粗** 开头且带正文的整段(纯加粗行=Q 题干,已验证安全,豁免)
#   B. 章节尾部整段(heading/---/EOF 前的最后一段正文)句首 26 字内全角括号组
#   C. `**标签**：正文` 式段末整句(35 期 Q14 踩坑形态)——被规则 A 覆盖
#   `---` 分隔符视为段落边界(37 期教训)
# 修复法:改成 `- **标签**：正文` 列表项,或改写为普通文本开头
import re, sys

path = sys.argv[1] if len(sys.argv) > 1 else "java_interview_41_arch_evolution.md"
text = open(path, encoding="utf-8").read()
lines = text.splitlines()

h1 = h2 = h3 = 0
fence = False
fences = 0
outside_angles = []
risk_segs = []
paras = []   # (start_line, text, kind) kind: prose|list|head|table|hr

def is_prose(s):
    t = s.strip()
    return t and not t.startswith(("- ", "* ", "> ", "|", "#", "```"))

buf, buf_start = [], 0
def flush():
    global buf, buf_start
    if buf:
        paras.append((buf_start, " ".join(buf).strip(), "prose"))
    buf = []

for i, ln in enumerate(lines, 1):
    if ln.strip().startswith("```"):
        fence = not fence
        if fence: fences += 1
        flush()
        continue
    if fence:
        continue
    if re.match(r"^# ", ln):   h1 += 1; flush(); paras.append((i, ln.strip(), "head")); continue
    if re.match(r"^## ", ln):  h2 += 1; flush(); paras.append((i, ln.strip(), "head")); continue
    if re.match(r"^### ", ln): h3 += 1; flush(); paras.append((i, ln.strip(), "head")); continue
    # 围栏外尖括号(先剥行内代码再查,反引号内豁免)
    bare = re.sub(r"`[^`]*`", "", ln)
    if "<" in bare:
        outside_angles.append((i, ln.strip()[:80]))
    s = ln.strip()
    if s == "" or s == "---" or s.startswith(("- ", "* ", "> ", "|")) or re.match(r"^\d+\. ", s):
        flush()
        if s == "---":
            paras.append((i, s, "hr"))
        elif s.startswith(("- ", "* ")) or re.match(r"^\d+\. ", s):
            paras.append((i, s[:60], "list"))
        continue
    if not buf:
        buf_start = i
    buf.append(ln)
flush()

# 逐段判定
for idx, (i, t, kind) in enumerate(paras):
    if kind != "prose":
        continue
    # 规则 A: **开头且带正文(非纯加粗行)
    if t.startswith("**"):
        pure_bold = t.endswith("**") and t.count("**") == 2
        if not pure_bold:
            risk_segs.append((i, "A 加粗开头带正文", t[:70]))
            continue
    # 规则 B: 本节尾部独立整句(不以全角冒号结尾的引导句豁免,33 期实证)句首 26 字内全角括号开组
    end = idx + 1
    while end < len(paras) and paras[end][2] not in ("head", "hr"):
        end += 1
    section_after = [k for _,_,k in paras[idx+1:end]]
    tail = "prose" not in section_after
    if tail and re.search(r"（", t[:26]) and not t.rstrip().endswith(("：", ":")):
        risk_segs.append((i, "B 尾段前26字全角括号", t[:70]))

print(f"H1={h1} H2={h2} H3={h3} fences={fences}")
print(f"围栏外尖括号: {len(outside_angles)}")
for i, s in outside_angles[:20]:
    print(f"  L{i}: {s}")
print(f"H2 误解析风险段: {len(risk_segs)}")
for i, k, s in risk_segs[:30]:
    print(f"  L{i} [{k}]: {s}")
ok = (h1 == 1 and not outside_angles and not risk_segs)
print("CLEAN" if ok else "NEEDS_FIX")
