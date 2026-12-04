# exp41: 架构演进决策边界 —— 打分模型 / 耦合矩阵 / 延迟瀑布
# 产出 JSON 供正文与 SVG 引用，全部数字可复算
import json, math, random

out = {}

# ---------- 1. 拆分/合并打分模型 ----------
# 五个维度 0-5 分：变更耦合 / 部署频率差 / 伸缩比 / 故障爆炸半径 / 团队数
# 拆分收益分 = w1*coupling(越耦合越不该拆→取反) ... 这里用显式公式:
#   split_score = 0.30*deploy_gap + 0.25*scale_ratio + 0.20*blast + 0.15*team + 0.10*(5-coupling)
#   阈值: >=3.5 强烈建议拆; 2.5-3.5 可拆可不拆(用绞杀者渐进); <2.5 保持单体
# 合并信号分 = 0.35*call_depth + 0.25*xservice_tx + 0.20*nanoservice + 0.20*ops_overhead (同样 0-5)
#   >=3.5 强烈建议合并域; 2.5-3.5 局部合并; <2.5 保持现状

weights = {"deploy_gap": .30, "scale_ratio": .25, "blast": .20, "team": .15, "decoupled": .10}

def split_score(coupling, deploy_gap, scale_ratio, blast, team):
    decoupled = 5 - coupling
    return (weights["deploy_gap"]*deploy_gap + weights["scale_ratio"]*scale_ratio +
            weights["blast"]*blast + weights["team"]*team + weights["decoupled"]*decoupled)

cases = {
    # 一个 8 人团队维护 120 万行电商单体,订单/商品/履约/营销 4 域变更耦合高
    "电商单体-订单域":      dict(coupling=4, deploy_gap=3, scale_ratio=4, blast=5, team=3),
    # 2 个小组,支付域独立伸缩需求强、爆炸半径大
    "电商单体-支付域":      dict(coupling=3, deploy_gap=4, scale_ratio=5, blast=5, team=2),
    # 内部工具域:耦合高、无独立伸缩、故障影响面小 → 不该拆
    "电商单体-内部工具域":  dict(coupling=5, deploy_gap=1, scale_ratio=1, blast=1, team=1),
    # 已拆的微服务:调用深度大、跨服务事务多、纳米服务、运维开销大 → 合并信号强
    "微服务-营销活动域":    dict(call_depth=5, xservice_tx=4, nanoservice=5, ops=4),
    "微服务-用户中心":      dict(call_depth=2, xservice_tx=1, nanoservice=1, ops=2),
}

def merge_signal(call_depth, xservice_tx, nanoservice, ops):
    return .35*call_depth + .25*xservice_tx + .20*nanoservice + .20*ops

sc = {}
for k, v in cases.items():
    if "coupling" in v:
        s = split_score(v["coupling"], v["deploy_gap"], v["scale_ratio"], v["blast"], v["team"])
        sc[k] = {"split_score": round(s, 2),
                 "verdict": "强烈建议拆" if s >= 3.5 else ("可拆可不拆→绞杀者渐进" if s >= 2.5 else "保持单体")}
    else:
        m = merge_signal(v["call_depth"], v["xservice_tx"], v["nanoservice"], v["ops"])
        sc[k] = {"merge_signal": round(m, 2),
                 "verdict": "强烈建议合并域" if m >= 3.5 else ("局部合并" if m >= 2.5 else "保持现状")}

out["scores"] = sc

# 敏感性:固定其他维度,看 coupling 从 0→5 时 split_score 变化(用于画敏感性曲线)
sens = []
for c in range(6):
    s = split_score(c, 3, 4, 5, 3)
    sens.append({"coupling": c, "split_score": round(s, 2)})
out["sensitivity_coupling"] = sens

# ---------- 2. 变更耦合矩阵(共变更) ----------
# N 个模块两两共变更频率:模块间接口/共享表越多,共变更越高
# 耦合指数 = 平均共变更次数 / 模块数;接口对数 = n(n-1)/2
random.seed(41)
n = 8  # 订单/商品/履约/营销/用户/支付/库存/报表
names = ["订单", "商品", "履约", "营销", "用户", "支付", "库存", "报表"]
# 业务相邻模块高共变更,报表与订单(共享表)也高
base = [[0]*n for _ in range(n)]
pairs_high = [(0,1),(0,2),(0,4),(0,6),(2,6),(3,4),(4,5),(0,7),(6,7),(1,6)]  # 10 对强耦合
pairs_mid  = [(0,3),(1,2),(2,3),(1,4),(3,7),(5,6),(0,5)]
for i in range(n):
    for j in range(i+1, n):
        if (i,j) in pairs_high: v = random.randint(46, 92)
        elif (i,j) in pairs_mid: v = random.randint(18, 40)
        else: v = random.randint(0, 9)
        base[i][j] = base[j][i] = v
total_pairs = n*(n-1)//2
all_vals = [base[i][j] for i in range(n) for j in range(i+1, n)]
coupling_index = round(sum(all_vals)/len(all_vals), 1)
hot_pairs = sum(1 for v in all_vals if v >= 46)
out["comodule"] = {"n": n, "names": names, "matrix": base,
                   "interface_pairs": total_pairs, "coupling_index": coupling_index,
                   "hot_pairs": hot_pairs,
                   "note": "接口对数=28,其中强耦合(共变更>=46/月)10对;报表/库存是隐形耦合放大器"}
# 拆分后:按域切成 2 组(交易域 订单/商品/履约/库存 + 支撑域 营销/用户/支付/报表)
groups = [[0,1,2,6],[3,4,5,7]]
cross = sum(base[i][j] for gi,g in enumerate(groups) for i in g for j in range(n) if j not in g) // 2
intra = sum(base[i][j] for g in groups for i in g for j in g if i<j)
out["comodule"]["split_cross_sum"] = cross
out["comodule"]["split_intra_sum"] = intra
out["comodule"]["cross_ratio"] = round(cross/(cross+intra)*100, 1)

# ---------- 3. 延迟瀑布:单体 1 跳 vs 微服务 7 跳 ----------
# 单体:入口→单体(1 跳内部方法 ~0.2ms)→DB
# 微服务:网关→A→B→C→D→E→F→G(7 跳 RPC)每跳网络+序列化+线程切换
hop_net = 1.2   # 同机房 RPC 网络+序列化 P50,ms
hop_app = 2.5   # 每跳应用内处理(过滤器/鉴权/映射)P50
db = 3.0
mono = {"hops": 1, "net": 0.0, "app": 0.2*7, "db": db, "total": round(0.2*7 + db, 2)}
micro_hops = 7
micro = {"hops": micro_hops,
         "net": round(hop_net*micro_hops, 2),
         "app": round(hop_app*micro_hops, 2),
         "db": round(db*3, 2),  # 3 个服务各自访问库
         "total": round(hop_net*micro_hops + hop_app*micro_hops + db*3, 2)}
out["latency"] = {"mono": mono, "micro": micro,
                  "delta": round(micro["total"]-mono["total"], 2),
                  "ratio": round(micro["total"]/mono["total"], 1),
                  "p99_note": "P99 叠加超时重试:7 跳任一跳 P99 60ms → 整链 P99 约 60*7=420ms(串行上界)"}
# 合并 3 个域后的中间态
merged3 = {"hops": 3,
           "net": round(hop_net*3, 2),
           "app": round(hop_app*3, 2),
           "db": round(db*2, 2),
           "total": round(hop_net*3 + hop_app*3 + db*2, 2)}
merged3["save_pct"] = round((1 - merged3["total"]/micro["total"])*100, 1)
out["latency"]["merged3"] = merged3

# ---------- 4. 分布式税:运维面与认知面 ----------
ops_items = {  # 单套 vs 40 个微服务(每服务平均)
  "部署流水线": (1, 40), "监控面板": (2, 60), "告警规则": (15, 480),
  "配置项": (30, 1200), "on-call 手册": (1, 40), "依赖升级(次/年)": (12, 480),
}
ops_rows = []
for k,(a,b) in ops_items.items():
    ops_rows.append({"item": k, "mono": a, "micro40": b, "ratio": round(b/a, 1)})
out["ops_tax"] = ops_rows
out["ops_tax_total"] = {"mono": sum(a for a,_ in ops_items.values()),
                        "micro40": sum(b for _,b in ops_items.values()),
                        "ratio": round(sum(b for _,b in ops_items.values())/sum(a for a,_ in ops_items.values()), 1)}

# ---------- 5. 绞杀者模式切换漏斗 ----------
# 双跑对账:1%→10%→50%→100%,每档差异率上界
funnel = [
  {"phase": "影子双跑", "traffic": "1%", "diff_ppm": 800, "action": "只对账不承接"},
  {"phase": "灰度读",   "traffic": "10%", "diff_ppm": 200, "action": "新服务读、旧链路写"},
  {"phase": "灰度写",   "traffic": "50%", "diff_ppm": 30, "action": "双写+对账任务"},
  {"phase": "全量切换", "traffic": "100%", "diff_ppm": 0, "action": "旧路由下线、保留回滚阀 7 天"},
]
out["strangler_funnel"] = funnel

# ---------- 6. 案例演进曲线(可算) ----------
# 三个案例的"服务数-时间"轨迹:按分段函数计算,画曲线用
def traj(case):
    pts = []
    if case == "startup":   # 初创:单体到底,第 4 年才拆 2 个
        pts = [(0,1),(1,1),(2,1),(3,2),(4,2),(5,3)]
    elif case == "ecom":    # 电商:快速拆到 60,治理回落到 38
        pts = [(0,1),(1,12),(2,35),(3,60),(4,48),(5,38)]
    elif case == "platform":# 平台型:中台沉淀,服务数稳定在 25
        pts = [(0,1),(1,8),(2,18),(3,25),(4,25),(5,24)]
    return pts
out["trajectories"] = {k: traj(k) for k in ["startup","ecom","platform"]}

# ---------- 7. 3 模拟题用:决策树阈值 ----------
out["decision_tree"] = {
  "q1_团队数": {"lt3": "保持单体+模块化", "3to8": "按变更耦合矩阵切域", "gt8": "强拆+平台化"},
  "q2_耦合指数": {"lt15": "可拆", "15to35": "先治理依赖再拆", "gt35": "先解耦(事件化)再拆"},
  "q3_伸缩比": {"lt3": "不作为拆分理由", "3to10": "只拆伸缩差异大的域", "gt10": "必须拆出独立伸缩域"},
  "q4_合并信号": {"gt3.5": "合并域", "2.5to3.5": "合并域内纳米服务", "lt2.5": "保持"},
}
out["meta"] = {"hop_net_ms": hop_net, "hop_app_ms": hop_app, "seed": 41}

print(json.dumps(out, ensure_ascii=False, indent=1))
with open("exp41_out.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
