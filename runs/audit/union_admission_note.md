# 并集题入库结论（更正 C-108 的文字结论）

C-108 的提交信息写成「并集入库无收益」，该表述不准确。核对归档后的事实：

| qid | 臂 | 原始答案 | auto | explicit interval |
|---|---|---|---|---|
| holdout:380 | E2/E3 | `0` | None / symbolic_parse_fail | None / interval_parse_fail |
| holdout:380 | E10 | `\((0,9)\cup(9,36)\)` | True / normalized_equal | **True / interval_union_equal** |
| holdout:495 | E2/E3 | `2` | None / symbolic_parse_fail | None / interval_parse_fail |
| holdout:495 | E10 | `\((2,12)\cup(12,102)\)` | True / normalized_equal | **True / interval_union_equal** |
| holdout:435 | — | 不在 690 条归档中（见 union_supplemental_435.json） | — | — |

因此正确结论是：

- **准确率不变**（E2 189/30/11、E3 192/27/11、E10 215/10/5、配对 218/29(24:5) 全部未动），
  因为 E10 的两条并集答案在 auto 下已凭规范化字符串相等判 True；
- **语义覆盖增强**：判定依据由「碰巧同串」升级为集合语义的并集比较，合法变体
  （交换并集项、空白差异）不再依赖 SymPy 的偶然覆盖；
- 标量错误答案 `0` / `2` 的失败类型被明确区分为 `interval_parse_fail`，
  与并集解析失败可区分。

## 覆盖模型（version_chain 现行口径）

```
patch_qids                 15
archive_covered_patch_qids  4  = 307、364、380、495
patch_only_qids            11  = 其余 10 道 + 435
metadata_records           12  = 4 题 × 3 臂
```

两个视图不合并：归档评估集 230 qids / 690 records 有 pred 可重判；补丁准入门 15 qids
只做 gold 自比/等价/反例/不可判，patch-only 题没有归档答案，不能参加逐臂重判。
