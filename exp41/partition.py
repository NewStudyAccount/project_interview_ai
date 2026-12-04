# exp41b: 枚举 8 模块均衡二分的所有切法,比较跨域共变更质量
# 结论素材:同一个单体,切法不同,跨域耦合差几倍 → "先看耦合矩阵再画边界"
import json, itertools

names = ["订单", "商品", "履约", "营销", "用户", "支付", "库存", "报表"]
base = [[0,70,67,25,56,30,82,90],
        [70,0,27,8,26,6,92,9],
        [67,27,0,18,3,0,74,2],
        [25,8,18,0,55,5,2,26],
        [56,26,3,55,0,87,9,9],
        [30,6,0,5,87,0,19,1],
        [82,92,74,2,9,19,0,83],
        [90,9,2,26,9,1,83,0]]
n = 8
total = sum(base[i][j] for i in range(n) for j in range(i+1,n))

results = []
for combo in itertools.combinations(range(n), 4):
    if 0 not in combo:   # 去重:固定模块 0 在 A 组
        continue
    A = set(combo); B = set(range(n)) - A
    cross = sum(base[i][j] for i in A for j in B)
    intra = total - cross
    results.append({
        "A": [names[i] for i in sorted(A)],
        "B": [names[j] for j in sorted(B)],
        "cross": cross, "intra": intra,
        "cross_pct": round(cross/total*100, 1)
    })
results.sort(key=lambda r: r["cross"])
print("== 最优 3 切法(跨域共变更最小) ==")
for r in results[:3]:
    print(f"  {'+'.join(r['A'])} | {'+'.join(r['B'])}  cross={r['cross']} ({r['cross_pct']}%)")
print("== 最差 3 切法 ==")
for r in results[-3:]:
    print(f"  {'+'.join(r['A'])} | {'+'.join(r['B'])}  cross={r['cross']} ({r['cross_pct']}%)")
print(f"全部 {len(results)} 种均衡切法;共变更总质量={total};最优/最差比={results[-1]['cross']/results[0]['cross']:.2f}x")

# 按"业务直觉"切:交易域(订单商品履约库存) vs 支撑域(营销用户支付报表)
A = {0,1,2,6}; B = {3,4,5,7}
cross = sum(base[i][j] for i in A for j in B)
print(f"\n直觉切法(交易|支撑): cross={cross} ({cross/total*100:.1f}%)")
# 库存其实是耦合放大器(与商品 92/订单 82/履约 74/报表 83),把它换到支撑域试试
A2 = {0,1,2,7}; B2 = {3,4,5,6}
cross2 = sum(base[i][j] for i in A2 for j in B2)
print(f"把库存换出交易域(订单商品报表|其余): cross={cross2} ({cross2/total*100:.1f}%) —— 更差")

# 事件化解耦后:把跨域边打散(模拟把同步调用改事件),假设 60% 跨域依赖降为 0
ev = {}
for r in results[:1]:
    ev["optimal_cross_before"] = r["cross"]
    ev["optimal_cross_after_eventize"] = round(r["cross"]*0.4)
    ev["note"] = "事件化把跨域共变更质量砍 60% 后再拆,拆分风险大幅下降"
print("\n事件化后:", ev)

with open("exp41b_out.json","w",encoding="utf-8") as f:
    json.dump({"best": results[:3], "worst": results[-3:],
               "n_cuts": len(results), "total": total,
               "ratio_worst_best": round(results[-1]["cross"]/results[0]["cross"],2),
               "naive_trade_support": {"cross": cross, "pct": round(cross/total*100,1)},
               "worse_swap": {"cross": cross2, "pct": round(cross2/total*100,1)},
               "eventize": ev}, f, ensure_ascii=False, indent=1)
