# SECRETS 管理

## 位置

```
$MA_ROOT\.secrets\deepseek.key        # 明文密钥（首行有 SECRET 标记）
$MA_ROOT\.secrets\flash_model.txt     # 允许使用的模型名（deepseek-flash）
$MA_ROOT\.secrets\thinking_probe.json # 关思考参数探测结果
```

## 规则

1. `.secrets/` 已写入 `.gitignore`，**永不提交**
2. 日志与报告中一律用 `deepseek.mask(key)` -> `sk-2651...986d`
3. 任何异常栈、`json.dumps` 输出前先检查是否含 key
4. 工程其余部分不得硬编码 key，只能 `core/secret.py::load_key()` 读取
5. 轮换：直接覆盖 `.secrets\deepseek.key` 末行即可，无需改代码

## 使用限制（用户明确要求）

| 限制 | 实现 |
|---|---|
| 只能用 flash | `DeepSeekClient.__init__` 断言 `"flash" in model`，否则 `ValueError` |
| 不能开思考 | 强制 `thinking={"type":"disabled"}`；若响应仍含 `reasoning_content` **直接抛错**，不允许静默计费 |

## 实测确认（2026-xx-xx，24 次调用）

- `deepseek-flash` **默认开思考**；可用参数只有 `thinking:{type:"disabled"}` 与 `reasoning_effort:"none"`
- `enable_thinking:false` 与 `chat_template_kwargs` **被服务端静默忽略**（仍在思考）
- 关思考后 `reasoning_tokens` 恒为 0；不关时 reasoning 占输出 92%，prompt 也从 12 涨到 38（约 3–6 倍成本）

## 清理

```
Remove-Item -Recurse $MA_ROOT\.secrets
```
删除后除需真实调用的实验外，其余（占位后端、schema、口径测试）仍可完整运行。
