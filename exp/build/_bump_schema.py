import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import pathlib
p = pathlib.Path(_R(r"core\schema.py"))
t = p.read_text(encoding="utf-8")

t = t.replace('SCHEMA_VERSION = "1.3.0"', 'SCHEMA_VERSION = "1.4.0"')

# Position: 各 Agent 响应时间
t = t.replace('''    depends_on: list[dict[str, Any]] = Field(default_factory=list)
    timed_out: bool = False''',
'''    depends_on: list[dict[str, Any]] = Field(default_factory=list)
    timed_out: bool = False
    latency_ms: int = 0          # v1.4.0: 该 Agent 本次响应的墙钟时间''')

# RoutingRec: 问题文本 + 干扰项贡献的标签
t = t.replace('''    l23_conf: Optional[float] = None
    ts: str = Field(default_factory=now_utc)''',
'''    l23_conf: Optional[float] = None
    question_text: str = ""                                    # v1.4.0
    distractor_labels: list[list[str]] = Field(default_factory=list)  # v1.4.0
    ts: str = Field(default_factory=now_utc)''')

# QuestionResult: 层级真值 + 每题总 token
t = t.replace('''    agents_used: list[str]
    clusters_used: list[str]
    ts: str = Field(default_factory=now_utc)''',
'''    agents_used: list[str]
    clusters_used: list[str]
    true_labels: list[str] = Field(default_factory=list)   # v1.4.0: 层级标签真值
    total_tokens: int = 0                                   # v1.4.0: 加权 token 合计
    question_text: str = ""                                 # v1.4.0
    ts: str = Field(default_factory=now_utc)''')
p.write_text(t, encoding="utf-8")
print("schema 已升级到 1.4.0，补齐 5 个字段")
