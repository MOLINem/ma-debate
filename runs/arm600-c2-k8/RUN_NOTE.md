# arm600-c2-k8 —— 中断，仅 139/600，禁止进入配对分析

- 状态：2026-12-28T10:34Z 左右被中断；questions 139 / rounds 278 / samples 1112（139×8，整除，停在干净点）。
- 原因：成本闸未接（core/ledger.py 未 import），用户按实付中断；C1 已 ~¥10。
- 已有 139 题的 profile（部分）：calls 862，in 105,357，out 21,987，表内 .0208。
  C2 的 out 均 26 token/次（round2 带「不超过 120 字」约束），远低于 C1 的 261。
- 处理：不与 C1 配对，不跑 analyze_all.py。若以后要复活，直接同参数重跑 run_arm.py
  （run_arm 以 questions.jsonl 里已完成的 qid 作断点，会自动从第 140 题续）。
- 预估整轮成本：约 ¥2–3（按 C1 实付汇率折算）。