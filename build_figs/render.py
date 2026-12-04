import json, os, subprocess, sys

d = os.path.abspath(sys.argv[1])
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
info = json.load(open(os.path.join(d, 'info.json'), encoding='utf-8'))
pngdir = os.path.join(d, 'png')
os.makedirs(pngdir, exist_ok=True)

for x in info:
    idx = x['idx']; w = int(x['w']); h = int(x['h'])
    vw, vh = w + 32, h + 16 + 8 + 24 + 10
    out = os.path.join(pngdir, 'fig%02d.png' % idx)
    url = 'file:///' + os.path.join(d, 'fig%02d.html' % idx).replace('\\', '/')
    cmd = [CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars',
           '--no-sandbox', '--disable-dev-shm-usage',
           '--default-background-color=ffffff', '--force-device-scale-factor=2',
           '--window-size=%d,%d' % (vw, vh),
           '--screenshot=' + out, url]
    r = subprocess.run(cmd, capture_output=True)
    ok = os.path.exists(out)
    print('fig%02d.png %dx%d %s' % (idx, vw, vh, 'OK ' + str(os.path.getsize(out)) if ok else 'FAIL'))
    if not ok:
        print(r.stderr.decode(errors='ignore')[:300])
