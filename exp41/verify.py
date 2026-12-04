# verify.py: get_outline 回读 + H1/H2/H3 计数比对(带重试,37 期教训:间歇返回 HTML 错误页)
import importlib.util, io, json, os, re, sys, contextlib

SKILL = r"C:\Users\AI\.workbuddy\plugins\cache\workbuddy-builtin\tencent-docs-plugin\5.11.3-wb.43806934.gecace0f7.ha395516167d4\skills\tencent-docs"
FID = sys.argv[1] if len(sys.argv) > 1 else ""
MD = r"D:\myProject\project_interview_ai\java_interview_41_arch_evolution.md"

sys.path.insert(0, SKILL)
spec = importlib.util.spec_from_file_location("tdoc", os.path.join(SKILL, "tencentdocs.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

out = ""
for attempt in range(4):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        mod.main(["tdoc_call", "doc-mcp", "get_outline", json.dumps({"file_id": FID})])
    out = buf.getvalue()
    if '{"jsonrpc"' in out:
        break
    print(f"retry {attempt+1}: no jsonrpc envelope in response")

# 从输出里抠出 JSON(信封括号配平)
start = out.find('{"jsonrpc"')
if start < 0:
    print("FAIL: no json in response")
    print(out[:500])
    sys.exit(1)
depth = 0
end = -1
for i in range(start, len(out)):
    if out[i] == "{":
        depth += 1
    elif out[i] == "}":
        depth -= 1
        if depth == 0:
            end = i
            break
data = json.loads(out[start:end+1])

def walk(nodes, cnt):
    for n in nodes:
        lv = n.get("level", "")
        if lv == "HEADING_LEVEL_1": cnt[0] += 1
        elif lv == "HEADING_LEVEL_2": cnt[1] += 1
        elif lv == "HEADING_LEVEL_3": cnt[2] += 1
        walk(n.get("children", []), cnt)

cnt = [0, 0, 0]
text = json.dumps(data, ensure_ascii=False)
m = re.search(r'"outlines"\s*:\s*(\[.*\])\s*\}', text) or re.search(r'"outlines"\s*:\s*(\[.*)', text)
outlines = None
def find_outlines(o):
    if isinstance(o, dict):
        if "outlines" in o and isinstance(o["outlines"], list):
            return o["outlines"]
        for v in o.values():
            r = find_outlines(v)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o:
            r = find_outlines(v)
            if r is not None:
                return r
    return None
outlines = find_outlines(data)
if outlines is None:
    print("FAIL: outlines not found")
    print(json.dumps(data, ensure_ascii=False)[:800])
    sys.exit(1)
walk(outlines, cnt)

# 本地 md 计数
md = io.open(MD, encoding="utf-8").read()
fence = False
l1 = l2 = l3 = 0
for ln in md.splitlines():
    if ln.strip().startswith("```"):
        fence = not fence
        continue
    if fence:
        continue
    if re.match(r"^# ", ln): l1 += 1
    elif re.match(r"^## ", ln): l2 += 1
    elif re.match(r"^### ", ln): l3 += 1

print(f"cloud H1/H2/H3 = {cnt[0]}/{cnt[1]}/{cnt[2]}")
print(f"local H1/H2/H3 = {l1}/{l2}/{l3}")
print("MATCH" if cnt == [l1, l2, l3] else "MISMATCH")
