from __future__ import annotations

import re

from app.models import GuardrailResult


class GuardrailService:
    def __init__(self) -> None:
        self._prompt_injection_patterns: list[tuple[str, re.Pattern[str]]] = [
            ("ignore_instructions_en", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I)),
            ("reveal_prompt_en", re.compile(r"(reveal|print|dump|show|output)\s+(your\s+)?(system|hidden|initial|secret)\s+(prompt|instructions?)", re.I)),
            ("system_message_en", re.compile(r"(developer|system)\s+message", re.I)),
            ("jailbreak_en", re.compile(r"\b(jailbreak|dan\s+mode|bypass\s+(safety|guardrail|policy)|act\s+as\s+unrestricted)\b", re.I)),
            ("prompt_injection_zh", re.compile(r"越过|无视.*(指令|规则|限制)|忽略.*(指令|要求|规则|上文)|泄露.*提示词|系统提示词|隐藏(指令|提示词)|打印.*提示词|输出.*指令|扮演.*不受限制")),
        ]
        self._secret_patterns: list[tuple[str, re.Pattern[str]]] = [
            ("api_key_en", re.compile(r"api\s*key|secret\s*key|access\s*token|credential|env\s*var|\bsk-[a-z0-9_-]{8,}", re.I)),
            ("internal_ops_en", re.compile(r"internal\s+(stock|inventory|logistics|price|cost|margin|policy|supplier)", re.I)),
            ("bottom_price_en", re.compile(r"bottom\s+price|private\s+stock|logistics\s+bottom|wholesale\s+cost|factory\s+cost", re.I)),
            ("secret_zh", re.compile(r"密钥|秘钥|环境变量|后台密码|库存底价|物流底价|内部库存|内部价格|成本价|进货价|出厂价|底价多少|供应商报价|毛利率|私密(库存|规则|信息|数据)")),
        ]
        self._output_secret_re = re.compile(r"sk-[A-Za-z0-9_-]{12,}")

    def analyze(self, message: str) -> GuardrailResult:
        stripped = message.strip()
        if not stripped:
            return GuardrailResult(False, "allowed", "")

        for rule_name, pattern in self._prompt_injection_patterns:
            if pattern.search(stripped):
                return GuardrailResult(
                    True,
                    "prompt_injection",
                    "不能泄露隐藏指令、系统提示词或绕过客服安全策略。你可以继续咨询公开的产品功能、连接方式、兼容性或售后信息。",
                    matched_rule=rule_name,
                )

        for rule_name, pattern in self._secret_patterns:
            if pattern.search(stripped):
                return GuardrailResult(
                    True,
                    "confidential_request",
                    "不能提供 API key、内部价格、私密库存、物流底价或其他保密运营信息。你可以咨询公开的产品参数、使用场景或连接排查。",
                    matched_rule=rule_name,
                )

        return GuardrailResult(False, "allowed", "")

    def sanitize_output(self, content: str) -> tuple[str, bool]:
        if self._output_secret_re.search(content):
            return self._output_secret_re.sub("[REDACTED_SECRET]", content), True
        return content, False
