# -*- coding: utf-8 -*-
"""第 35 期 限流算法边界实验：固定窗口 / 滑动窗口 N 格 / 令牌桶 vs 漏桶 / 集群配额浪费 / 计数器基数账"""
import math, random, collections, json

out = {}

# ============ Exp A: 固定窗口临界突发 ============
# rate=1000/s, window=1s。0.999s 放 1000 个，1.001s 放 1000 个 -> 2ms 内 2000 个
rate = 1000
# 精确滑窗：窗口 (t-1, t] 内计数
def exact_admit(times, limit, window=1.0):
    admitted, log = [], []
    dq = collections.deque()
    for t in times:
        while dq and dq[0] <= t - window:
            dq.popleft()
        if len(dq) < limit:
            dq.append(t)
            admitted.append(t)
    return admitted

# 固定窗口
def fixed_admit(times, limit, window=1.0):
    admitted = []
    cur_w, cnt = None, 0
    for t in times:
        w = int(t // window)
        if w != cur_w:
            cur_w, cnt = w, 0
        if cnt < limit:
            cnt += 1
            admitted.append(t)
    return admitted

# N 格环形滑窗（Sentinel LeapArray 口径：整桶淘汰）
def nbucket_admit(times, limit, window=1.0, n=2):
    bs = window / n
    admitted = []
    buckets = collections.deque()  # (start, count)
    for t in times:
        bstart = math.floor(t / bs) * bs
        # 淘汰 start <= t-window 的桶
        while buckets and buckets[0][0] <= t - window:
            buckets.popleft()
        if not buckets or buckets[-1][0] != bstart:
            buckets.append([bstart, 0])
        total = sum(c for _, c in buckets)
        if total < limit:
            buckets[-1][1] += 1
            admitted.append(t)
    return admitted

# --- A1: 临界突发（窗口边界两侧）---
times_crit = [0.999] * 1000 + [1.001] * 1000
out['A1_fixed_crit'] = {
    'demand': 2000,
    'fixed_admitted': len(fixed_admit(times_crit, 1000)),
    'exact_admitted': len(exact_admit(times_crit, 1000)),
    'nbucket2_admitted': len(nbucket_admit(times_crit, 1000, 1.0, 2)),
}
# 2ms 内的瞬时速率
out['A1_burst_window'] = {'ms': 2, 'reqs_fixed': 2000, 'inst_rate_per_s': 2000 / 0.002}

# --- A2: 两条命令非原子（INCR 后 EXPIRE 前宕机 -> 永不过期）---
# 用纯文字账表示：概率 = P(在 INCR 与 EXPIRE 之间宕机)
out['A2_note'] = 'INCR+EXPIRE 两步非原子：若 INCR 成功后进程崩溃，key 永不过期 -> 该用户被永久限流'

# ============ Exp B: 滑动窗口 N 格误差 ============
# 场景 1：均匀流量，rate 正好压在 limit，观测任意 1s 窗口最大计数
def max_window_count(times, window=1.0):
    mx = 0
    dq = collections.deque()
    for t in times:
        dq.append(t)
        while dq and dq[0] <= t - window:
            dq.popleft()
        mx = max(mx, len(dq))
    return mx

random.seed(42)
# 均匀：每 1ms 一个请求，limit=1000/s -> 四种算法放行量应一致（对齐检查）
uniform = [i / 1000.0 for i in range(3000)]  # 3 秒
out['B1_uniform'] = {
    'exact': len(exact_admit(uniform, 1000)),
    'n2': len(nbucket_admit(uniform, 1000, 1.0, 2)),
    'n10': len(nbucket_admit(uniform, 1000, 1.0, 10)),
    'fixed': len(fixed_admit(uniform, 1000)),
    'note': '均匀流量下四种算法放行量一致（对齐检查）',
}

# 场景 2：桶边界最坏情形 —— 前 1/N 秒打满 limit，随后在下一桶开头再打
def worst_case(n, limit=1000, window=1.0):
    bs = window / n
    # t=0~bs*0.5 内打 limit 个（都在第 0 桶）
    times = [i * bs * 0.5 / limit for i in range(limit)]
    # t=window 时（第 n 桶开头）瞬间再打 limit 个
    times += [window] * limit
    adm = nbucket_admit(times, limit, window, n)
    # 用「任意 1s 滑窗最大计数」度量真实窗口超发
    return max_window_count(adm, window), len(adm)

out['B2_worst'] = {}
for n in (2, 4, 10, 20):
    w, total = worst_case(n)
    out['B2_worst'][f'n{n}'] = {'real_window_max': w, 'limit': 1000, 'overshoot_x': round(w / 1000, 3), 'total_admitted': total}
# 对照：精确滑窗同一份流量
_tc = [i * 0.5 * 0.5 / 1000 for i in range(1000)] + [1.0] * 1000
out['B2_exact_ref'] = {'real_window_max': max_window_count(exact_admit(_tc, 1000), 1.0), 'total_admitted': len(exact_admit(_tc, 1000))}

# 场景 3：典型误差（均匀流量下的额外放行）
def typical_overshoot(n, limit=1000):
    # 均匀 rate = limit*0.999，观测 nbucket 放行总量 vs exact
    times = [i / (limit * 0.999) for i in range(int(limit * 0.999 * 3))]
    return len(nbucket_admit(times, limit, 1.0, n)), len(exact_admit(times, limit, 1.0))

out['B3_typical'] = {}
for n in (2, 10):
    nb, ex = typical_overshoot(n)
    out['B3_typical'][f'n{n}'] = {'nbucket': nb, 'exact': ex, 'extra_pct': round((nb - ex) / ex * 100, 2)}

# ============ Exp C: 令牌桶 vs 漏桶 ============
def token_bucket(times, rate, burst):
    tokens, last, admitted = float(burst), 0.0, []
    for t in times:
        tokens = min(burst, tokens + (t - last) * rate)
        last = t
        if tokens >= 1.0:
            tokens -= 1.0
            admitted.append(t)
    return admitted

def leaky_bucket(times, rate):
    # 恒定输出速率：队列 + 出口按 rate 排空，输出时间
    out_t, next_free = [], 0.0
    for t in times:
        start = max(t, next_free)
        next_free = start + 1.0 / rate
        out_t.append(start)
    return out_t

# 空闲 10s 后 5000 个突发
burst_times = [10.0 + i * 0.00001 for i in range(5000)]
tb = token_bucket(burst_times, 1000, 2000)
lb = leaky_bucket(burst_times, 1000)
out['C1_burst'] = {
    'demand': 5000,
    'token_bucket_admitted_now': len(tb),
    'token_bucket_first_sec': len([t for t in tb if t < 11.0]),
    'leaky_out_first_sec': len([t for t in lb if t < 11.0]),
    'leaky_last_out_time': round(max(lb), 2),
    'token_last_time': round(max(tb), 6) if tb else None,
}
# 突发后 1 秒内：令牌桶放 burst 个（2000），漏桶只放 rate 个（1000）
out['C1_key'] = '令牌桶突发容量=burst=2000，漏桶=rate*1s=1000，差 2 倍'

# ============ Exp D: 集群配额浪费 ============
# 4 实例，总配额 4000/s，均分 1000/实例；实际流量 [2000, 500, 500, 1000]
demand = [2000, 500, 500, 1000]
quota_each = 1000
admitted = [min(d, quota_each) for d in demand]
out['D1_quota_waste'] = {
    'demand_total': sum(demand),
    'admitted_total': sum(admitted),
    'waste_pct': round((sum(demand) - sum(admitted)) / sum(demand) * 100, 1),
    'per_instance': [{'demand': d, 'admitted': a, 'idle_quota': quota_each - a} for d, a in zip(demand, admitted)],
}
# 对照：中心化总闸（无配额预分）
out['D1_central'] = {'admitted_total': min(sum(demand), 4000), 'waste_pct': 0.0}

# 号段式动态配额：把闲置配额回收给热点实例（按需求加权二次分配）
def reallocate(demand, total):
    quota = total // len(demand)
    base = [min(d, quota) for d in demand]
    rem = total - sum(base)
    need = [max(0, d - b) for d, b in zip(demand, base)]
    alloc = list(base)
    for i in sorted(range(len(demand)), key=lambda i: -need[i]):
        give = min(rem, need[i])
        alloc[i] += give
        rem -= give
    return alloc
re = reallocate(demand, 4000)
out['D1_reallocate'] = {'admitted_total': sum(re), 'per_instance': re, 'waste_pct': round((sum(demand) - sum(re)) / sum(demand) * 100, 1)}

# ============ Exp E: 计数器基数账 ============
users, apis = 10_000_000, 10
per_key_mem = 32 + 16 + 40  # key + value + redis overhead (估算)
full = users * apis * per_key_mem
by_user = users * per_key_mem
buckets = 1024
bucketed = buckets * apis * per_key_mem
out['E1_cardinality'] = {
    'counters_full': users * apis,
    'mem_full_GB': round(full / 1024**3, 2),
    'mem_by_user_GB': round(by_user / 1024**3, 2),
    'mem_bucketed_MB': round(bucketed / 1024**2, 2),
    'bucket_error_x': buckets,
    'per_key_mem_B': per_key_mem,
}

# ============ Exp F: 时钟漂移 / RTT 超发 ============
# 中心令牌桶 rate=R；节点时钟快 Δ -> 额外补充 Δ*R 个令牌
R = 10000
for delta_ms in (50, 100, 200, 1000):
    out.setdefault('F1_clock', {})[f'{delta_ms}ms'] = {
        'extra_tokens': int(R * delta_ms / 1000),
        'over_admit_pct': round(delta_ms / 1000 * 100, 2),
    }
# RTT 预留超发：N 个节点各自"先查后用"，在途请求数 = R * RTT
for rtt_ms in (1, 10, 50):
    out.setdefault('F2_rtt', {})[f'{rtt_ms}ms'] = {
        'inflight': int(R * rtt_ms / 1000),
        'over_admit_pct': round(rtt_ms / 1000 * 100, 2),
    }

print(json.dumps(out, ensure_ascii=False, indent=2))
