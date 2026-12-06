# Label Studio 标注流程（necessary_domains）

## 启动

```powershell
$env:LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED="true"
& "D:\Anaconda\envs\label-studio\Scripts\label-studio.exe" start --port 8080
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

Project → **Export** → 选 **JSON** → 存为 `$MA_ROOT\ann\ls_export.json`

我会读取后：
1. 把 14 个 `doms_*` 字段合并成 `necessary_domains`
2. 自动算 `is_hidden = necessary_domains ⊄ {surface_domain}`
3. 若有两个人的导出，算 Cohen's κ（<0.6 的题丢弃）
4. 接入门控 L2/L3 训练标签 + 缺口检测精度评测 + 隐藏维度专项集 E5

## 如果不想用 Label Studio

`annotator.html` 是离线备选方案（双击打开，选 `annotate.csv`，导出同名 CSV）。
