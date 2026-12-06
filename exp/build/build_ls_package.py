import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""生成 Label Studio 导入包：tasks.json + labeling_config.xml + 使用说明。"""
import csv, json, pathlib, sys
import xml.etree.ElementTree as ET
sys.path.insert(0, _ROOT_S)
from data.taxonomy import TAXONOMY, ancestors

ANN = pathlib.Path(_R(r"ann"))

# ---- 1. tasks.json ----
rows = list(csv.DictReader((ANN / "annotate.csv").open(encoding="utf-8-sig")))
tasks = []
for i, r in enumerate(rows):
    tasks.append({"data": {
        "qid": r["qid"], "question": r["question"], "gold": r["gold"],
        "surface_domain": r["surface_domain"], "source": r["source"],
        "answer_type": r["answer_type"], "idx": i + 1,
    }})
(ANN / "ls_tasks.json").write_text(json.dumps(tasks, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"ls_tasks.json: {len(tasks)} 条")

# ---- 2. labeling_config.xml（按门类分组的独立 Choices）----
roots = [l for l, p in TAXONOMY if p is None]
def root_of(lab):
    a = ancestors(lab)
    return a[-1] if a else lab
groups = {r: [] for r in roots}
for lab, par in TAXONOMY:
    if par is None:
        continue
    groups.setdefault(root_of(lab), []).append(lab)

def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))

parts = ['<View>']
parts.append('  <Style>.q{font-size:16px;line-height:1.7}.meta{color:#888;font-size:12px}'
             '.gold{color:#0a7;font-weight:600}.door{margin-top:12px;font-weight:600;color:#345}'
             '</Style>')
parts.append('  <View style="padding:16px">')
parts.append('    <Text name="meta" value="$idx / $source / 表面学科: $surface_domain" className="meta"/>')
parts.append('    <Text name="question" value="$question" className="q"/>')
parts.append('    <Text name="gold_disp" value="标准答案：$gold" className="gold"/>')
parts.append('  </View>')
parts.append('  <Header value="勾选「答对本题真正需要」的学科（可多选、可跨门类）"/>')
for r in roots:
    leaves = groups.get(r, [])
    if not leaves:
        continue
    parts.append(f'  <View>')
    parts.append(f'    <Header value="{esc(r)}" className="door"/>')
    name = "doms_" + str(roots.index(r))
    parts.append(f'    <Choices name="{name}" toName="question" choice="multiple" showInline="true">')
    for lf in leaves:
        parts.append(f'      <Choice value="{esc(lf)}"/>')
    parts.append('    </Choices>')
    parts.append('  </View>')
parts.append('  <View style="margin-top:16px">')
parts.append('    <TextArea name="extra" toName="question" placeholder="其它学科（分号分隔，可填分类法里没有的）" rows="1" maxSubmissions="1"/>')
parts.append('  </View>')
parts.append('  <Header value="置信度"/>')
parts.append('  <Choices name="confidence" toName="question" choice="single" showInline="true">')
for v in ("high", "mid", "low"):
    parts.append(f'    <Choice value="{v}"/>')
parts.append('  </Choices>')
parts.append('  <View style="margin-top:12px">')
parts.append('    <TextArea name="note" toName="question" placeholder="备注（疑点、不确定的原因）" rows="2" maxSubmissions="1"/>')
parts.append('  </View>')
parts.append('</View>')
xml = "\n".join(parts)

ET.fromstring(xml)          # 校验 well-formed
(ANN / "labeling_config.xml").write_text(xml, encoding="utf-8")
print(f"labeling_config.xml: well-formed OK, {len(xml)} 字节, "
      f"{len(roots)} 门类 / {sum(len(v) for v in groups.values())} 学科选项")

# ---- 3. 使用说明 ----
guide = """# Label Studio 标注流程（necessary_domains）

## 启动

```powershell
$env:LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED="true"
& "D:\\Anaconda\\envs\\label-studio\\Scripts\\label-studio.exe" start --port 8080
```

浏览器打开 <http://localhost:8080>，首次注册一个本地账号（不上传任何数据）。

## 建项目（3 步）

1. **Create Project** → 名称填 `necessary_domains`
2. **Labeling Setup** → 选 `Custom template` → 把 `labeling_config.xml` 的**全部内容**粘进去 → Save
3. **Import** → 上传 `ls_tasks.json`

## 标注时看到什么

- 顶部：序号 / 来源 / 表面学科
- 题目 + 标准答案
- 按 **14 个学科门类** 分组的勾选框（共 162 个学科，可多选、可跨门类）
- 其它学科（手填）、置信度（high/mid/low）、备注

## 判断规则

| 情况 | 怎么标 |
|---|---|
| 只需题面学科 | 只勾 surface_domain 对应项 |
| 还需别的学科（**隐藏维度**） | 同时勾上，这就是我们要找的 |
| 跨门类（物理题需统计力学） | 勾两个门类下的项 |
| 拿不准 | 勾最可能的两项，置信度 low，备注写疑点 |
| 看不懂 | 不勾，置信度 low，备注"无法判断" |

**不要**按答案反推（"答案是 3 所以是数学"），要看**求解过程需要什么**。

## 样本构成（58 题）

- **22 题**：强模型（deepseek-flash）答错的 → 隐藏维度高概率候选
- **16 题**：至少两个成员同时答错的 → 更难的候选
- **20 题**：全部成员答对的 → 对照组

**三组都必须标。** 只标错题会让 `is_hidden` 系统性偏高，后面所有精度指标都会虚高。

## 导出

Project → **Export** → 选 **JSON** → 存为 `G:\\ma-debate\\ann\\ls_export.json`

我会读取后：
1. 把 14 个 `doms_*` 字段合并成 `necessary_domains`
2. 自动算 `is_hidden = necessary_domains ⊄ {surface_domain}`
3. 若有两个人的导出，算 Cohen's κ（<0.6 的题丢弃）
4. 接入门控 L2/L3 训练标签 + 缺口检测精度评测 + 隐藏维度专项集 E5

## 如果不想用 Label Studio

`annotator.html` 是离线备选方案（双击打开，选 `annotate.csv`，导出同名 CSV）。
"""
(ANN / "GUIDE.md").write_text(guide, encoding="utf-8")
print("GUIDE.md 已更新为 Label Studio 流程")
for f in sorted(ANN.iterdir()):
    print(f"  {f.name:22s} {f.stat().st_size:>8} B")
