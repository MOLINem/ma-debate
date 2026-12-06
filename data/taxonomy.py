from __future__ import annotations
"""学科分类法（外部分类法种子，缺口检测的坐标系）。

来源（全部在树内，不依赖网络，可版本化）：
  1) 中国教育部学科门类（14）+ 一级学科子集
  2) arXiv 一级/二级类目
  3) C-Eval 52 学科（作为中文叶子别名）
版本：taxonomy-v1.0
"""
TAXONOMY = [
    # (label, parent)
    # ---- 教育部 14 门类 ----
    ("哲学", None), ("经济学", None), ("法学", None), ("教育学", None),
    ("文学", None), ("历史学", None), ("理学", None), ("工学", None),
    ("农学", None), ("医学", None), ("军事学", None), ("管理学", None),
    ("艺术学", None), ("交叉学科", None),
    # ---- 理学一级 ----
    ("数学", "理学"), ("物理学", "理学"), ("化学", "理学"), ("天文学", "理学"),
    ("地理学", "理学"), ("大气科学", "理学"), ("海洋科学", "理学"),
    ("地球物理学", "理学"), ("地质学", "理学"), ("生物学", "理学"),
    ("系统科学", "理学"), ("科学技术史", "理学"), ("生态学", "理学"),
    ("统计学", "理学"), ("心理学", "理学"),
    # ---- 工学一级（子集）----
    ("计算机科学与技术", "工学"), ("软件工程", "工学"), ("信息与通信工程", "工学"),
    ("电子科学与技术", "工学"), ("控制科学与工程", "工学"), ("机械工程", "工学"),
    ("材料科学与工程", "工学"), ("动力工程及工程热物理", "工学"),
    ("电气工程", "工学"), ("土木工程", "工学"), ("化学工程与技术", "工学"),
    ("航空宇航科学与技术", "工学"), ("船舶与海洋工程", "工学"),
    ("核科学与技术", "工学"), ("环境科学与工程", "工学"), ("生物医学工程", "工学"),
    ("光学工程", "工学"), ("仪器科学与技术", "工学"), ("冶金工程", "工学"),
    # ---- 经济/管理/法/文/史/医 子集 ----
    ("理论经济学", "经济学"), ("应用经济学", "经济学"),
    ("管理科学与工程", "管理学"), ("工商管理", "管理学"),
    ("公共管理", "管理学"), ("图书情报与档案管理", "管理学"),
    ("法学理论", "法学"), ("社会学", "法学"), ("政治学", "法学"),
    ("中国语言文学", "文学"), ("外国语言文学", "文学"), ("新闻传播学", "文学"),
    ("中国史", "历史学"), ("世界史", "历史学"), ("考古学", "历史学"),
    ("基础医学", "医学"), ("临床医学", "医学"), ("公共卫生与预防医学", "医学"),
    ("药学", "医学"), ("中医学", "医学"),
    ("教育学原理", "教育学"), ("心理学教育", "教育学"),
    ("作物学", "农学"), ("林学", "农学"), ("畜牧学", "农学"),
    ("音乐与舞蹈学", "艺术学"), ("设计学", "艺术学"),
    # ---- 交叉（本项目的核心长尾区）----
    ("生物信息学", "交叉学科"), ("计算语言学", "交叉学科"),
    ("计量经济学", "交叉学科"), ("经济物理学", "交叉学科"),
    ("信息论", "交叉学科"), ("统计力学", "交叉学科"),
    ("控制论", "交叉学科"), ("运筹学", "交叉学科"),
    ("科学计算", "交叉学科"), ("认知科学", "交叉学科"),
    ("环境经济学", "交叉学科"), ("金融数学", "交叉学科"),
    ("数理逻辑", "交叉学科"), ("博弈论", "交叉学科"),
    ("网络科学", "交叉学科"), ("复杂系统", "交叉学科"),
    # ---- arXiv 主干 ----
    ("cs.AI", "计算机科学与技术"), ("cs.LG", "计算机科学与技术"),
    ("cs.CL", "计算语言学"), ("cs.CV", "计算机科学与技术"),
    ("cs.CR", "计算机科学与技术"), ("cs.DB", "计算机科学与技术"),
    ("cs.DS", "计算机科学与技术"), ("cs.SE", "软件工程"),
    ("cs.IT", "信息论"), ("cs.NI", "信息与通信工程"),
    ("math.AG", "数学"), ("math.AP", "数学"), ("math.CO", "数学"),
    ("math.LO", "数理逻辑"), ("math.NA", "科学计算"),
    ("math.OC", "运筹学"), ("math.PR", "数学"), ("math.ST", "统计学"),
    ("stat.ML", "统计学"), ("stat.ME", "统计学"),
    ("physics.class-ph", "物理学"), ("physics.comp-ph", "科学计算"),
    ("quant-ph", "物理学"), ("cond-mat.stat-mech", "统计力学"),
    ("hep-th", "物理学"), ("astro-ph", "天文学"),
    ("q-bio.BM", "生物信息学"), ("q-bio.GN", "生物信息学"),
    ("q-bio.NC", "认知科学"), ("q-bio.PE", "生态学"),
    ("econ.EM", "计量经济学"), ("econ.TH", "博弈论"),
    ("eess.SP", "信息与通信工程"), ("eess.SY", "控制论"),
    ("nlin.CD", "复杂系统"), ("q-fin.MF", "金融数学"),
    # ---- C-Eval 中文叶子别名 ----
    ("advanced_mathematics", "数学"), ("college_physics", "物理学"),
    ("college_chemistry", "化学"), ("college_biology", "生物学"),
    ("computer_network", "信息与通信工程"), ("operating_system", "计算机科学与技术"),
    ("computer_architecture", "计算机科学与技术"), ("data_structure", "计算机科学与技术"),
    ("college_programming", "软件工程"), ("discrete_mathematics", "数学"),
    ("probability_and_statistics", "统计学"), ("linear_algebra", "数学"),
    ("high_school_mathematics", "数学"), ("high_school_physics", "物理学"),
    ("high_school_chemistry", "化学"), ("high_school_biology", "生物学"),
    ("clinical_medicine", "临床医学"), ("basic_medicine", "基础医学"),
    ("anatomy", "基础医学"), ("pharmacology", "药学"),
    ("civil_servant", "公共管理"), ("business_administration", "工商管理"),
    ("marketing", "工商管理"), ("accountant", "工商管理"),
    ("economy", "应用经济学"), ("law", "法学"), ("legal_professional", "法学"),
    ("education", "教育学原理"), ("psychology", "心理学"),
    ("logic", "数理逻辑"), ("logistics", "运筹学"),
    ("management", "管理科学与工程"), ("marxism", "政治学"),
    ("modern_chinese_history", "中国史"), ("chinese_language_and_literature", "中国语言文学"),
    ("world_religions", "哲学"), ("professional_tour_guide", "管理学"),
    ("sports_science", "教育学"), ("art_studies", "艺术学"),
    ("agronomy", "农学"), ("plant_protection", "农学"),
    ("urban_and_rural_planner", "土木工程"), ("environmental_impact_assessment", "环境科学与工程"),
    ("fire_engineering", "土木工程"), ("metrology_engineer", "仪器科学与技术"),
    ("tax_accountant", "应用经济学"), ("veterinary_medicine", "畜牧学"),
    ("trustworthy_ai", "cs.AI"), ("advanced_ai", "cs.AI"),
]

LEAVES = [l for l, p in TAXONOMY if p is not None]
ALL_LABELS = [l for l, _ in TAXONOMY]
PARENT = {l: p for l, p in TAXONOMY}

ALIAS = {
    "数学": "数学", "物理": "物理学", "化学": "化学", "生物": "生物学",
    "计算机": "计算机科学与技术", "编程": "软件工程", "统计": "统计学",
    "概率": "统计学", "信息论": "信息论", "熵": "信息论",
    "热力学": "物理学", "统计力学": "统计力学", "经济": "应用经济学",
    "金融": "金融数学", "心理": "心理学", "语言": "计算语言学",
    "逻辑": "数理逻辑", "优化": "运筹学", "控制": "控制论",
}


def expand_alias(token: str) -> list[str]:
    out = [token] if token in ALL_LABELS else []
    if token in ALIAS and ALIAS[token] not in out:
        out.append(ALIAS[token])
    return out


def ancestors(label: str) -> list[str]:
    out, cur = [], label
    while cur in PARENT and PARENT[cur]:
        cur = PARENT[cur]
        out.append(cur)
    return out


if __name__ == "__main__":
    print("nodes:", len(ALL_LABELS), "leaves:", len(LEAVES))
    print("roots:", sum(1 for _, p in TAXONOMY if p is None))
    print("sample ancestors of 生物信息学:", ancestors("生物信息学"))
