"""3.3.1 只读冻结快照（C-100）。

数值层 = judge_legacy_331.py 原样重建；其余 tier = 声明的 3.4.0 快照。
本包不得 import core：由 tests 的 AST 门控检查。
旧接口无 reason，REASON_AVAILABLE = False。
"""

LEGACY_JUDGE_VERSION = "3.3.1"
REASON_AVAILABLE = False
