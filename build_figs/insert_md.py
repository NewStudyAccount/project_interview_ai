# -*- coding: utf-8 -*-
"""把已渲染的 PNG 按 figcaption 对应章节插回同名 .md，形成 Markdown 图片引用。"""
import json, os, re, shutil, sys

base = os.path.abspath(sys.argv[1])          # 图目录，如 build_figs/42
md_path = sys.argv[2]                        # 目标 md
img_rel = sys.argv[3]                        # md 中引用的相对路径，如 images/java_interview_42_mysql

info = json.load(open(os.path.join(base, 'info.json'), encoding='utf-8'))
lines = open(md_path, encoding='utf-8').read().split('\n')

for x in reversed(info):                     # 从后往前插，避免行号错位
    head = x['head']
    png = os.path.join(base, 'png', 'fig%02d.png' % x['idx'])
    if not os.path.exists(png):
        print('缺少图片', png); continue
    # 找同名标题
    hidx = None
    for i, ln in enumerate(lines):
        m = re.match(r'^(#{2,3})\s+(.*)$', ln)
        if m and m.group(2).strip() == head:
            hidx = i; break
    if hidx is None:
        print('未找到标题:', head); continue
    # 找该标题下第一个内容块结束位置
    j = hidx + 1
    while j < len(lines) and not lines[j].strip():
        j += 1
    if j < len(lines):
        first = lines[j].strip()
        if not (first.startswith('|') or first.startswith('-') or first.startswith('*')
                or first.startswith('#') or first.startswith('>')):
            # 段落：跳到空行
            while j < len(lines) and lines[j].strip():
                j += 1
    block = ['', '![%s](%s/fig%02d.png)' % (x['cap'], img_rel, x['idx'])]
    lines[j:j] = block
    print('已插入 fig%02d -> %s' % (x['idx'], head))

open(md_path, 'w', encoding='utf-8').write('\n'.join(lines))
