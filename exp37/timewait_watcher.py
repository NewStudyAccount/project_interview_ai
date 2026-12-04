# watcher: measure how long TIME_WAIT lasts on this Windows host
# Starts its own server on 127.0.0.1:18038, does one active-close client
# connection, then polls netstat until the TIME_WAIT entry for :18038 vanishes.
import socket, time, subprocess, datetime

LOG = r"D:\myProject\project_interview_ai\exp37\timewait_log.txt"

def log(msg):
    line = f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def has_tw():
    out = subprocess.run(["netstat", "-an"], capture_output=True, text=True, errors="replace").stdout
    return any("TIME_WAIT" in l and "18038" in l for l in out.splitlines())

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 18038))
srv.listen(8)

# accept one connection in background-ish way: client connects, we accept, client closes first
s = socket.socket()
s.connect(("127.0.0.1", 18038))
c, _ = srv.accept()
c.send(b"x")
s.recv(16)          # MUST drain the data first
# client active close first -> client socket goes to TIME_WAIT
# (contrast: close() with unread data would send RST and skip TIME_WAIT)
s.close()
c.close()
srv.close()

t0 = time.time()
log("probe connection closed (active close on client), polling for TIME_WAIT on :18038")
seen = False
while time.time() - t0 < 330:  # up to 5.5 min
    tw = has_tw()
    if tw:
        seen = True
        log(f"TIME_WAIT present at +{time.time()-t0:.0f}s")
    else:
        if seen:
            log(f"TIME_WAIT GONE at +{time.time()-t0:.0f}s  <- duration measured")
            break
        else:
            log(f"not seen yet at +{time.time()-t0:.0f}s")
    time.sleep(20)
else:
    log(f"timeout at +{time.time()-t0:.0f}s (still present or never seen)")
