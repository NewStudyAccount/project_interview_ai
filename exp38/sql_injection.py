#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""exp38-A: SQL 注入 —— 字符串拼接 vs 预编译参数绑定（sqlite3 内存库，安全演示）"""
import sqlite3, time

con = sqlite3.connect(":memory:")
cur = con.cursor()
cur.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, pw TEXT, balance INTEGER)")
cur.executemany("INSERT INTO users(name,pw,balance) VALUES (?,?,?)",
                [("alice", "a123", 1000), ("bob", "b123", 2000), ("carol", "c123", 3000)])
con.commit()

print("=== 表内容 ===")
for r in cur.execute("SELECT id,name,balance FROM users"):
    print(r)

# --- 场景 1：字符串拼接（漏洞写法） ---
user_input = "alice' OR '1'='1"
sql = f"SELECT id,name,balance FROM users WHERE name = '{user_input}'"
print(f"\n[拼接] 生成 SQL: {sql}")
rows = cur.execute(sql).fetchall()
print(f"[拼接] 返回行数 = {len(rows)}  <- 注入成功，全表被拖出")
for r in rows:
    print("   ", r)

# --- 场景 2：预编译参数绑定（安全写法） ---
sql2 = "SELECT id,name,balance FROM users WHERE name = ?"
print(f"\n[预编译] SQL 模板: {sql2}   参数: {user_input!r}")
rows2 = cur.execute(sql2, (user_input,)).fetchall()
print(f"[预编译] 返回行数 = {len(rows2)}  <- 参数被当作纯文本字面量，注入失效")

# --- 场景 3：实测两种写法的执行计划差异 ---
print("\n=== EXPLAIN QUERY PLAN 对比 ===")
print("[拼接]  ", cur.execute(f"EXPLAIN QUERY PLAN SELECT * FROM users WHERE name = '{user_input}'").fetchall())
print("[预编译]", cur.execute("EXPLAIN QUERY PLAN SELECT * FROM users WHERE name = ?", (user_input,)).fetchall())

# --- 场景 4：二次注入（存储的恶意数据在后续拼接中爆发） ---
print("\n=== 二次注入演示 ===")
evil_name = "nobody' OR balance > 0--"
cur.execute("INSERT INTO users(name,pw,balance) VALUES (?, 'x', 5)", (evil_name,))  # 预编译存入
con.commit()
print(f"[存储] 用预编译把 {evil_name!r} 存进 users 表（看似无害，参数绑定安全存入）")
# 后续某处开发忘了参数化，把取出的值拼进 SQL
stored = cur.execute("SELECT name FROM users WHERE balance=5").fetchone()[0]
sql3 = f"UPDATE users SET balance = 999 WHERE name = '{stored}'"
print(f"[爆发] 拼接生成: {sql3}")
cur.execute(sql3)
row = cur.execute("SELECT name,balance FROM users WHERE balance=999").fetchall()
print(f"[爆发] balance=999 的行数 = {len(row)}  <- 'OR balance>0' 改写了 WHERE 语义，全表中招")
for r in row:
    print("   ", r)

con.close()
print("\n结论：注入的根源是『SQL 语法与数据混在同一个字符串』；参数绑定让数据永远不进语法层。")
