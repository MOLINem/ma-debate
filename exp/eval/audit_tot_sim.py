# -*- coding: utf-8 -*-
"""按 tree-of-thought-llm 的 bfs.py::solve() 原样复刻循环结构，
   用 mock 模型验证「n_select_sample=1 时树是否分叉」。
   不调用任何 API。"""
import itertools
import random
random.seed(0)

class MockTask:
    steps = 2
    stops = ['\nPassage:\n', None]
    def get_input(self, idx): return 'PROMPT'
    def cot_prompt_wrap(self, x, y=''): return f'{x}|{y}'
    def vote_prompt_wrap(self, x, ys): return f'{x}|{ys}'
    def vote_outputs_unwrap(self, outs, n):   # 随机票，模拟真实评分
        r = [0]*n
        for _ in outs:
            r[random.randrange(n)] += 1
        return r

CALLS = {'gen': 0, 'vote': 0, 'completions': 0}

def gpt(prompt, n=1, stop=None):
    # 区分生成/评分调用
    if '|[' in prompt or prompt.count("Choice") > 0:
        CALLS['vote'] += 1
    else:
        CALLS['gen'] += 1
    CALLS['completions'] += n
    return [f"sample{i}_" for i in range(n)]

def get_samples(task, x, y, n_gen, stop):
    return [y + s for s in gpt(task.cot_prompt_wrap(x, y), n=n_gen, stop=stop)]

def get_votes(task, x, ys, n_eval):
    vals = task.vote_outputs_unwrap(gpt(task.vote_prompt_wrap(x, ys), n=n_eval), len(ys))
    return vals

def solve(task, x, n_gen=5, n_eval=5, n_select=1, trace=False):
    ys = ['']
    node_counts = [len(ys)]
    for step in range(task.steps):
        new_ys = [get_samples(task, x, y, n_gen, task.stops[step]) for y in ys]
        new_ys = list(itertools.chain(*new_ys))
        ids = list(range(len(new_ys)))
        values = get_votes(task, x, new_ys, n_eval)
        # greedy
        select_ids = sorted(ids, key=lambda i: values[i], reverse=True)[:n_select]
        select_new_ys = [new_ys[i] for i in select_ids]
        if trace:
            print(f"    步{step}: 展开 {len(new_ys)} 个 -> 选 {len(select_new_ys)} 个 -> 下一步起点 {len(select_new_ys)}")
        ys = select_new_ys
        node_counts.append(len(ys))
    return ys, node_counts

print("=" * 70)
print("验证 1：bfs.sh 的实际配置（n_generate=5, n_select=1）")
print("=" * 70)
for k in CALLS: CALLS[k] = 0
ys, nc = solve(MockTask(), 'PROMPT', n_gen=5, n_eval=5, n_select=1, trace=True)
print(f"  各步后节点数: {nc}")
print(f"  最大同时存活节点数: {max(nc)}")
print(f"  是否曾分叉（任一时刻 >1 个节点）: {max(nc) > 1}")
print(f"  调用: gen={CALLS['gen']} vote={CALLS['vote']} completions={CALLS['completions']}")

print()
print("=" * 70)
print("验证 2：对照 —— 若 n_select_sample=3（才是真树搜索）")
print("=" * 70)
for k in CALLS: CALLS[k] = 0
ys3, nc3 = solve(MockTask(), 'PROMPT', n_gen=5, n_eval=5, n_select=3, trace=True)
print(f"  各步后节点数: {nc3}")
print(f"  最大同时存活节点数: {max(nc3)}")
print(f"  是否分叉: {max(nc3) > 1}")
print(f"  调用: gen={CALLS['gen']} vote={CALLS['vote']} completions={CALLS['completions']}")

print()
print("=" * 70)
print("结论")
print("=" * 70)
print(f"  n_select=1 -> 节点数序列 {nc} -> 无分叉，等价于两步 best-of-{5}")
print(f"  n_select=3 -> 节点数序列 {nc3} -> 有分叉")
print(f"  成本比（completions）: n_select=1 为 {nc and 20} 个；n_select=3 为多轮累积")
