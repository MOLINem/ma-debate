import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os, json, re, sys, collections, pathlib
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
from datasets import load_dataset, get_dataset_config_names

OUT = pathlib.Path(_R(r"data"))
OUT.mkdir(parents=True, exist_ok=True)

# ---------------- C-Eval：52 config ----------------
cfgs = get_dataset_config_names("ceval/ceval-exam")
print(f"C-Eval configs: {len(cfgs)}")
ceval_rows = []
for i, c in enumerate(cfgs):
    try:
        d = load_dataset("ceval/ceval-exam", name=c, split="val")
    except Exception as e:
        print("  skip", c, type(e).__name__)
        continue
    for j, r in enumerate(d):
        ceval_rows.append({
            "qid": f"ceval:val:{c}:{j}", "source": "ceval", "split": "eval",
            "question": r["question"],
            "choices": [r["A"], r["B"], r["C"], r["D"]],
            "gold": r["answer"], "answer_type": "choice",
            "surface_domain": c,
            "necessary_domains": [], "is_hidden": None,
            "meta": {"subject_key": c},
        })
print(f"C-Eval rows: {len(ceval_rows)}  subjects={len(set(r['surface_domain'] for r in ceval_rows))}")

# ---------------- TheoremQA ----------------
th = load_dataset("TIGER-Lab/TheoremQA", split="test")
print("TheoremQA Answer_type dist:", collections.Counter(th["Answer_type"]))
def th_type(t):
    t = str(t).lower()
    if t in ("integer", "float"): return "numeric"
    if t == "bool": return "choice"
    return "symbolic"
th_rows = []
for j, r in enumerate(th):
    th_rows.append({
        "qid": f"theoremqa:test:{j}", "source": "theoremqa", "split": "eval",
        "question": r["Question"], "choices": None,
        "gold": str(r["Answer"]), "answer_type": th_type(r["Answer_type"]),
        "surface_domain": "unlabeled",
        "necessary_domains": [], "is_hidden": None,
        "meta": {"answer_type_raw": r["Answer_type"], "has_picture": r["Picture"] is not None},
    })
print(f"TheoremQA rows: {len(th_rows)}")

# ---------------- MATH-500：拆 calib / holdout ----------------
m5 = load_dataset("HuggingFaceH4/MATH-500", split="test")
NUM = re.compile(r"^[-+]?\d+(?:\.\d+)?$")
m5_rows = []
for j, r in enumerate(m5):
    ans = str(r["answer"]).strip()
    at = "numeric" if NUM.match(ans) else "symbolic"
    seg = "calib" if j < 300 else "holdout"
    m5_rows.append({
        "qid": f"math500:{seg}:{j}", "source": "math500", "split": seg,
        "question": r["problem"], "choices": None,
        "gold": ans, "answer_type": at,
        "surface_domain": str(r["subject"]).lower().replace(" ", "_"),
        "necessary_domains": [], "is_hidden": None,
        "meta": {"level": r["level"], "unique_id": r["unique_id"]},
    })
n_num = sum(1 for r in m5_rows if r["answer_type"] == "numeric")
print(f"MATH-500 rows: {len(m5_rows)} (calib=300 holdout=200) numeric={n_num} symbolic={len(m5_rows)-n_num}")

# ---------------- MMLU-Pro：控制集采样 ----------------
mp = load_dataset("TIGER-Lab/MMLU-Pro", split="test")
mp_rows = []
for j, r in enumerate(mp):
    if j % 40 != 0:
        continue
    mp_rows.append({
        "qid": f"mmlupro:control:{r['question_id']}", "source": "mmlupro", "split": "control",
        "question": r["question"], "choices": list(r["options"]),
        "gold": r["answer"], "answer_type": "choice",
        "surface_domain": str(r["category"]).lower(),
        "necessary_domains": [], "is_hidden": None,
        "meta": {"src": r["src"], "answer_index": r["answer_index"]},
    })
print(f"MMLU-Pro control rows: {len(mp_rows)}")

allrows = ceval_rows + th_rows + m5_rows + mp_rows
p = OUT / "questions.jsonl"
with p.open("w", encoding="utf-8") as f:
    for r in allrows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"\nTOTAL {len(allrows)} -> {p}  ({p.stat().st_size/1024:.0f} KB)")

by = collections.Counter((r["source"], r["split"], r["answer_type"]) for r in allrows)
print("\n按 (source, split, answer_type):")
for k, v in sorted(by.items()):
    print(f"  {k[0]:10s} {k[1]:8s} {k[2]:9s} {v:5d}")

qids = [r["qid"] for r in allrows]
assert len(qids) == len(set(qids)), "qid duplicated!"
print("\nqid uniqueness: OK")
print("splits:", dict(collections.Counter(r["split"] for r in allrows)))
