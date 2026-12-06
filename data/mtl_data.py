from __future__ import annotations
import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
"""第一层门控的训练数据：多任务样本构建。

标签全部来自已有数据，不新造标注：
  Task-1 学科多标签  <- C-Eval 52 学科 / MATH-500 学科 / MMLU-Pro 类目  （TheoremQA 无标签 -> mask）
  Task-2 答案类型    <- 题库 answer_type 字段（全量可用）
  Task-3 难度        <- MATH-500 level 1..5（其余 mask）
"""
import json
import re
from pathlib import Path

import sys
sys.path.insert(0, _ROOT_S)
from data.taxonomy import ALL_LABELS, ALIAS

QE = _R(r"data\questions.jsonl")

CEVAL_MAP = {
    "accountant": "工商管理", "advanced_mathematics": "数学", "art_studies": "艺术学",
    "basic_medicine": "基础医学", "business_administration": "工商管理",
    "chinese_language_and_literature": "中国语言文学", "civil_servant": "公共管理",
    "clinical_medicine": "临床医学", "college_chemistry": "化学",
    "college_biology": "生物学", "college_physics": "物理学",
    "college_programming": "软件工程", "computer_architecture": "计算机科学与技术",
    "computer_network": "信息与通信工程", "data_structure": "计算机科学与技术",
    "discrete_mathematics": "数学", "economy": "应用经济学", "education": "教育学原理",
    "electrical_engineer": "电气工程", "environmental_impact_assessment": "环境科学与工程",
    "fire_engineering": "土木工程", "high_school_biology": "生物学",
    "high_school_chemistry": "化学", "high_school_physics": "物理学",
    "high_school_mathematics": "数学", "high_school_chinese": "中国语言文学",
    "high_school_history": "中国史", "high_school_geography": "地理学",
    "high_school_politics": "政治学", "ideological_and_moral_cultivation": "政治学",
    "law": "法学", "legal_professional": "法学", "logic": "数理逻辑",
    "management": "管理科学与工程", "marketing": "工商管理", "marxism": "政治学",
    "metrology_engineer": "仪器科学与技术", "modern_chinese_history": "中国史",
    "operating_system": "计算机科学与技术", "philosophy": "哲学",
    "physician": "临床医学", "plant_protection": "农学", "polymer_chemistry": "化学",
    "probability_and_statistics": "统计学", "professional_tour_guide": "管理学",
    "psychology": "心理学", "sociology": "社会学", "sports_science": "教育学",
    "tax_accountant": "应用经济学", "urban_and_rural_planner": "土木工程",
    "veterinary_medicine": "畜牧学", "world_religions": "哲学",
}
MATH500_MAP = {
    "precalculus": "数学", "algebra": "数学", "intermediate_algebra": "数学",
    "number_theory": "数学", "counting_&_probability": "统计学", "geometry": "数学",
    "prealgebra": "数学",
}
MMLUPRO_MAP = {
    "business": "工商管理", "chemistry": "化学", "computer science": "计算机科学与技术",
    "economics": "应用经济学", "engineering": "工学", "health": "临床医学",
    "history": "历史学", "law": "法学", "math": "数学", "philosophy": "哲学",
    "physics": "物理学", "psychology": "心理学", "biology": "生物学",
    "other": None,
}
AT_TYPES = ["numeric", "choice", "symbolic", "open"]


def discipline_of(row: dict) -> str | None:
    s = row["source"]
    lab = row.get("surface_domain") or ""
    if s == "ceval":
        key = (row.get("meta") or {}).get("subject_key") or lab
        return CEVAL_MAP.get(key)
    if s == "math500":
        return MATH500_MAP.get(str(lab).lower())
    if s == "mmlupro":
        return MMLUPRO_MAP.get(str(lab).lower())
    if lab in ALL_LABELS:
        return lab
    if lab in ALIAS:
        return ALIAS[lab]
    return None


def build():
    rows = [json.loads(l) for l in open(QE, encoding="utf-8")]
    labels = sorted({d for d in (discipline_of(r) for r in rows) if d})
    lab2i = {l: i for i, l in enumerate(labels)}
    samples = []
    for r in rows:
        d = discipline_of(r)
        diff = (r.get("meta") or {}).get("level")
        samples.append({
            "qid": r["qid"], "source": r["source"], "split": r["split"],
            "text": r["question"][:600],
            "y_disc": lab2i[d] if d in lab2i else -1,
            "y_at": AT_TYPES.index(r["answer_type"]) if r["answer_type"] in AT_TYPES else -1,
            "y_diff": (int(diff) - 1) if isinstance(diff, int) and 1 <= int(diff) <= 5 else -1,
        })
    stat = {
        "n": len(samples), "n_labels": len(labels), "labels": labels,
        "disc_labeled": sum(1 for s in samples if s["y_disc"] >= 0),
        "at_labeled": sum(1 for s in samples if s["y_at"] >= 0),
        "diff_labeled": sum(1 for s in samples if s["y_diff"] >= 0),
    }
    return samples, stat


if __name__ == "__main__":
    s, st = build()
    print(f"样本 {st['n']}  学科标签类数 {st['n_labels']}")
    print(f"  Task-1 学科有标注: {st['disc_labeled']} ({st['disc_labeled']/st['n']:.1%})")
    print(f"  Task-2 答案类型  : {st['at_labeled']} ({st['at_labeled']/st['n']:.1%})")
    print(f"  Task-3 难度      : {st['diff_labeled']} ({st['diff_labeled']/st['n']:.1%})")
    print("  标签:", st["labels"])
    Path(_R(r"data\mtl_labels.json")).write_text(
        json.dumps(st["labels"], ensure_ascii=False), encoding="utf-8")
