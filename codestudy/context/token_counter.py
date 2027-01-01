"""轻量 Token 估算器（无需 tiktoken 即可稳定估算中英文混合文本）。"""

from __future__ import annotations

import re

CJK_RE = re.compile(r"[\u4e00-\u9fff]")


class TokenCounter:
    def count(self, text: str) -> int:
        if not text:
            return 0
        cjk = len(CJK_RE.findall(text))
        rest = len(text) - cjk
        # 中文约 1 字 ≈ 0.8~1.2 token，英文约 4 字符 ≈ 1 token
        return max(1, int(cjk * 1.1 + rest / 3.8))
