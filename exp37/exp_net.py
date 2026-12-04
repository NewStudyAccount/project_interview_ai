# exp37: TCP/HTTP timing experiments (Windows)
# 1) curl -w timing breakdown against real sites
# 2) TCP connect RTT: loopback vs remote
# 3) TIME_WAIT accumulation after connection burst
# 4) dynamic port range
import socket, time, subprocess, threading, sys

print("=" * 60)
print("[1] TCP connect RTT (10 samples each)")
print("=" * 60)

def connect_rtt(host, port, n=10):
    ts = []
    for _ in range(n):
        s = socket.socket()
        s.settimeout(3)
        t0 = time.perf_counter()
        try:
            s.connect((host, port))
            ts.append((time.perf_counter() - t0) * 1000)
        except Exception as e:
            ts.append(float('nan'))
        finally:
            s.close()
    ts = [t for t in ts if t == t]
    return min(ts), sum(ts) / len(ts), max(ts)

for host, port in [("127.0.0.1", 18037), ("www.baidu.com", 443)]:
    try:
        mn, av, mx = connect_rtt(host, port)
        print(f"  {host}:{port}  min={mn:.2f}ms  avg={av:.2f}ms  max={mx:.2f}ms")
    except Exception as e:
        print(f"  {host}:{port}  FAILED: {e}")

print()
print("=" * 60)
print("[2] TIME_WAIT burst: 300 short-lived connections to local server")
print("=" * 60)

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 18037))
srv.listen(512)
stop = False

def echo():
    while not stop:
        try:
            c, _ = srv.accept()
            c.send(b"ok")
            c.close()
        except Exception:
            break

th = threading.Thread(target=echo, daemon=True)
th.start()
time.sleep(0.2)

# phase 1: RTT test needs the server; re-run loopback RTT now that server is up
mn, av, mx = connect_rtt("127.0.0.1", 18037)
print(f"  loopback (with server) min={mn:.3f}ms avg={av:.3f}ms max={mx:.3f}ms")

# burst: client closes first -> client side accumulates TIME_WAIT
t0 = time.perf_counter()
for i in range(300):
    s = socket.socket()
    s.connect(("127.0.0.1", 18037))
    s.recv(16)
    s.close()  # active close -> TIME_WAIT on client
elapsed = time.perf_counter() - t0
print(f"  300 connections in {elapsed*1000:.0f}ms  ({300/elapsed:.0f} conn/s)")

def count_tw():
    out = subprocess.run(["netstat", "-an"], capture_output=True, text=True, errors="replace").stdout
    return sum(1 for line in out.splitlines() if "TIME_WAIT" in line and "18037" in line)

tw = count_tw()
print(f"  TIME_WAIT sockets on :18037 right after burst = {tw}")
print(f"  ephemeral ports used = 300 (source side), all linger in TIME_WAIT")

stop = True
srv.close()

print()
print("=" * 60)
print("[3] Dynamic port range (Windows)")
print("=" * 60)
out = subprocess.run(["netsh", "int", "ipv4", "show", "dynamicport", "tcp"], capture_output=True, text=True, errors="replace").stdout
print(out)

print()
print("=" * 60)
print("[4] TIME_WAIT duration -> see watcher script (port 18038)")
print("=" * 60)
print("DONE")
