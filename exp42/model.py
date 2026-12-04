# -*- coding: utf-8 -*-
"""exp42 MySQL 面试题数字模型: B+树容量 / 主键宽度敏感性 / 深分页代价 / 间隙锁范围 / MVCC 可见性"""
import json, math

out = {}

# ============ 1. B+ 树扇出与层高容量 ============
PAGE = 16 * 1024  # InnoDB 页 16KB

def fanout(key_bytes, ptr=6):
    return PAGE // (key_bytes + ptr)

def capacity(height, fan, leaf_rows):
    return (fan ** (height - 1)) * leaf_rows

# 聚簇索引: 主键 BIGINT(8B)+ptr(6B) → 扇出 1170; 叶子放整行 1KB → 16 行/页
fan_bigint = fanout(8)
leaf_1k = PAGE // 1024
out["btree"] = {
    "fanout_bigint": fan_bigint,
    "leaf_rows_1k": leaf_1k,
    "h2_rows": capacity(2, fan_bigint, leaf_1k),
    "h3_rows": capacity(3, fan_bigint, leaf_1k),
}

# 主键宽度敏感性: INT(4B) / BIGINT(8B) / CHAR(32) utf8mb4(128B)
for name, kb in (("INT", 4), ("BIGINT", 8), ("CHAR32_utf8mb4", 128)):
    f = fanout(kb)
    out["pk_width_" + name] = {
        "key_bytes": kb,
        "fanout": f,
        "h3_rows": capacity(3, f, leaf_1k),
        "h3_secondary_bigkey": capacity(3, f, PAGE // (8 + 8 + 6)),  # 二级索引 key+PK, 22B 项
    }

# 二级索引叶子: 索引键 BIGINT(8B)+PK(8B) ≈ 16B+头 → 用 22B/项估
sec_entry = 22
out["secondary"] = {
    "entries_per_leaf": PAGE // sec_entry,
    "h3_rows": capacity(3, fan_bigint, PAGE // sec_entry),
}

# ============ 2. 深分页代价 ============
N = 10_000_000          # 表行数
OFFSET = 1_000_000      # LIMIT 1000000, 10
LIMIT = 10
ROW = 500               # 行宽 500B
IDX = 20                # 二级索引项 20B
SCAN_BPS = 200 * 1024 * 1024  # 200MB/s 顺序扫描

def ms(bytes_):
    return bytes_ / SCAN_BPS * 1000

naive_rows = OFFSET + LIMIT
deferred_rows = OFFSET + LIMIT
cursor_rows = LIMIT
out["paging"] = {
    "naive_rows_scanned": naive_rows,
    "naive_bytes": naive_rows * ROW,
    "naive_ms": round(ms(naive_rows * ROW), 1),
    "deferred_index_bytes": deferred_rows * IDX,
    "deferred_row_bytes": LIMIT * ROW,
    "deferred_ms": round(ms(deferred_rows * IDX) + ms(LIMIT * ROW), 1),
    "cursor_rows": cursor_rows,
    "cursor_bytes": cursor_rows * ROW,
    "cursor_ms": round(ms(cursor_rows * ROW), 2),
    "speedup_deferred": round(ms(naive_rows * ROW) / (ms(deferred_rows * IDX) + ms(LIMIT * ROW)), 1),
    "speedup_cursor": round(ms(naive_rows * ROW) / ms(cursor_rows * ROW), 1),
}

# ============ 3. 间隙锁加锁范围 (RR, Next-Key 左开右闭) ============
# 表中 id = 1,5,10,15,20; 会话 A: UPDATE WHERE id=7 → 命中空隙
out["gap"] = {
    "rows": [1, 5, 10, 15, 20],
    "point_id7": "(5,10] Next-Key + 记录锁行为",
    "range_id_gt10_lt16": "(10,15],(15,20] 两段",
    "point_id5_exact": "(1,5] 命中记录后 RC 可提前释放, RR 仍持 Next-Key",
}

# ============ 4. MVCC ReadView 可见性判定 ============
# 版本链: 当前值 trx=100 → trx=90 → trx=80; ReadView{m_ids=[95,100], min=95, max=101, creator=102}
def visible(trx_id, m_ids, min_t, max_t, creator):
    if trx_id == creator:
        return "creator(自己) 可见"
    if trx_id >= max_t:
        return "invisible(>=max_trx_id)"
    if trx_id < min_t:
        return "visible(<min_trx_id)"
    return "invisible(在m_ids)" if trx_id in m_ids else "visible(不在m_ids)"

chain = [100, 90, 80]
rv = {"m_ids": [95, 100], "min": 95, "max": 101, "creator": 102}
vis = []
picked = None
for t in chain:
    r = visible(t, rv["m_ids"], rv["min"], rv["max"], rv["creator"])
    vis.append({"trx": t, "result": r})
    if r.startswith("visible") and picked is None:
        picked = t
out["mvcc"] = {"readview": rv, "chain": chain, "trace": vis, "picked": picked}

# RC vs RR ReadView 生成时机
out["mvcc_timing"] = {
    "RC": "每条语句开始时生成新 ReadView",
    "RR": "事务内第一次快照读时生成, 之后复用",
}

# ============ 5. 最左前缀命中枚举 (索引 (a,b,c)) ============
cases = [
    ("WHERE a=1", "命中", "ref, 完整用索引定位"),
    ("WHERE a=1 AND b=2", "命中", "ref, a+b 定位"),
    ("WHERE a=1 AND b=2 AND c=3", "命中", "ref, 三列全用"),
    ("WHERE b=2", "未命中", "跳过 a, 树无序 → ALL"),
    ("WHERE b=2 AND c=3", "未命中", "同上"),
    ("WHERE a=1 AND c=3", "部分命中", "a 定位, c 仅过滤不定位"),
    ("WHERE a>1 AND b=2", "部分命中", "a 范围扫描(range), b 不参与定位"),
    ("a=1 ORDER BY b,c", "命中且免排序", "等值 a 后索引天然有序, 消除 filesort"),
    ("ORDER BY b,c", "未命中", "无最左列, filesort"),
]
out["leftmost"] = cases

# ============ 6. COUNT 三种写法代价 ============
out["count"] = {
    "count_star": "扫最小二级索引树全量叶子(逻辑计数), 无 WHERE 时 ≈ 全索引扫描",
    "count_1": "与 count(*) 执行计划相同, 不逐列取值",
    "count_col": "逐行取该列并跳过 NULL, 最贵",
    "innodb_no_counter": "InnoDB 无表级行数计数器(MyISAM 有), 大表近似值走 EXPLAIN rows 或维护计数表",
}

# ============ 7. 两阶段提交崩溃窗口 ============
out["2pc"] = {
    "normal": "redo.prepare → 写 binlog → redo.commit (commit 标志在 redo 中)",
    "crash_after_prepare_before_binlog": "恢复时发现无对应 binlog → 回滚, 主从一致",
    "crash_after_binlog_before_commit": "恢复时发现 binlog 完整 → 补 commit, 事务生效",
    "why": "redo 物理循环写 vs binlog 追加写, 两者通过 XID 关联; 顺序颠倒会出现「主库回滚但从库已执行」",
}

# ============ 8. EXPLAIN type 性能阶梯 ============
out["explain_ladder"] = ["system", "const", "eq_ref", "ref", "range", "index", "ALL"]
out["explain_red_flags"] = ["Using filesort", "Using temporary", "type=ALL", "key=NULL", "rows 巨大且 filtered 低"]

# ============ 9. 索引失效场景计数 ============
fail_cases = [
    "对索引列用函数: WHERE YEAR(create_time)=2026",
    "对索引列运算: WHERE amount*1.1>100",
    "隐式类型转换: varchar 列 WHERE phone=13800000000",
    "前模糊匹配: WHERE name LIKE '%三'",
    "OR 连接非索引列: WHERE a=1 OR d=9",
    "NOT IN / != (选择性差时优化器放弃)",
    "联合索引跳最左列",
    "选择性过低(性别等), 优化器全扫更便宜",
    "字符串不加引号(隐式转换)",
]
out["index_fail"] = fail_cases

print(json.dumps(out, ensure_ascii=False, indent=2))
with open("exp42_out.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
