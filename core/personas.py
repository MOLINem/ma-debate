"""人格槽位表（PREREG §5；lsdata README §11.1）。

只做「人格模拟」：一句身份断言（你是 chatgpt。）+ 温度。
两臂共用同一张表：slot 即样本序号（C1）或成员序号（C2）。
不写能力/角色描述（避免 persona 变成能力差）。
"""
from __future__ import annotations

# (persona, temp) —— 顺序冻结，不得改
SLOTS = [
    ("claude", 0.6),
    ("chatgpt", 0.7),
    ("gemini", 0.8),
    ("qwen", 0.9),
    ("llama", 0.6),
    ("mistral", 0.7),
    ("deepseek", 0.8),
    ("grok", 0.9),
]
N_SLOTS = len(SLOTS)
N_C1 = 8   # 等预算 self-consistency 的采样数
M_C2 = 4   # 精简版多智能体成员数
R_C2 = 2   # 轮数（1=独立答，2=互看后修正）
TEMP_MAX = 1.0   # 预注册阶梯上限

# B1 接口（2026-12-28）：同源是当前冻结边界；异质模型后续测试可经 model_map 按槽位替换。
DEFAULT_MODEL = "deepseek-flash"


def model_map(arg: str = "") -> list:
    """解析 --models：空 / 单个 / 8 个逗号分隔；返回长度 N_SLOTS 的模型名列表。

    - ""            -> 全槽位 deepseek-flash（当前 B1 冻结）
    - "deepseek-flash" -> 同上
    - "m0,m1,...,m7"   -> 逐槽位（异质接口；未实现前不得声称异质结论）
    """
    if not arg:
        return [DEFAULT_MODEL] * N_SLOTS
    parts = [x.strip() for x in arg.split(",") if x.strip()]
    if len(parts) == 1:
        return parts * N_SLOTS
    if len(parts) != N_SLOTS:
        raise ValueError(f"--models 需要 1 个或 {N_SLOTS} 个模型名，收到 {len(parts)} 个")
    return parts


def model_of(slot_i: int, models=None) -> str:
    if models is None:
        return DEFAULT_MODEL
    return models[int(slot_i)]


def slot(i: int) -> dict:
    if not (0 <= int(i) < N_SLOTS):
        raise IndexError(f"slot {i} out of range [0,{N_SLOTS})")
    name, temp = SLOTS[int(i)]
    return {"slot": int(i), "persona": name, "temp": float(temp)}


def slots(k: int) -> list:
    return [slot(i) for i in range(int(k))]


def prefix(i: int) -> str:
    """身份断言前缀（题面之前的一句）。"""
    return f"你是 {slot(i)['persona']}。\n"


def tag_for_file(i: int) -> str:
    return slot(i)["persona"]