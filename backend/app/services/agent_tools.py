from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.models import RetrievalResult


PRIMARY_DOMAINS: dict[str, dict[str, Any]] = {
    "presales_feature": {
        "label": "售前 · 产品功能",
        "full_label": "售前咨询 / 产品功能",
        "en_label": "Pre-Sales & Features",
        "sub_scenarios": [
            "feature_display_optics",
            "feature_device_compat",
            "feature_scenario_match",
            "feature_competitor_compare",
        ],
    },
    "tech_usage": {
        "label": "使用 · 投屏排障",
        "full_label": "使用指导 / 故障排查",
        "en_label": "Usage & Troubleshooting",
        "sub_scenarios": [
            "tech_connection_setup",
            "tech_troubleshoot_display",
            "tech_osd_3d_control",
        ],
    },
    "aftersales_return": {
        "label": "售后 · 退换质保",
        "full_label": "售后服务 / 退换货与质保",
        "en_label": "Returns & Warranty",
        "sub_scenarios": [
            "aftersales_return_refund",
            "aftersales_warranty_repair",
            "aftersales_missing_damage",
        ],
    },
    "order_logistics": {
        "label": "订单 · 物流配件",
        "full_label": "订单物流 / 包装与定制",
        "en_label": "Orders & Logistics",
        "sub_scenarios": [
            "order_shipping_tracking",
            "order_package_custom",
        ],
    },
}

SUB_SCENARIOS: dict[str, dict[str, Any]] = {
    "feature_display_optics": {
        "domain": "presales_feature",
        "label": "画质与光学参数专家",
        "categories": {"spec", "product"},
        "sop_instruction": (
            "【二级专家指令：画质与光学参数】精准列出 0.6\" Micro-OLED、201\"@6m、120Hz/<1ms、900 nits、100000:1、"
            "≥98% DCI-P3、47° FOV、62g/67g 重量与 0-600° 双目独立近视调节参数；区分 ACA5231(定焦) 与 ACA5251(调焦) 差异。"
        ),
    },
    "feature_device_compat": {
        "domain": "presales_feature",
        "label": "设备适配核验专家",
        "categories": {"connection", "product"},
        "sop_instruction": (
            "【二级专家指令：设备适配核验】优先依据【设备适配工具核验结果】给出“能否一线直连 / 是否需转接器”的明确结论，"
            "提醒必须使用标配全功能 Type-C 视频线，并补充 PD 边充边玩扩展建议。"
        ),
    },
    "feature_scenario_match": {
        "domain": "presales_feature",
        "label": "场景选型导购专家",
        "categories": {"scenario", "product", "spec"},
        "sop_instruction": (
            "【二级专家指令：场景选型导购】围绕用户提及的办公/学习/商旅飞机/电竞/居家/户外场景，结合 201 英寸巨幕、"
            "平视护颈、近耳私密声场与 900 nits 亮点给出差异化推荐；若提及跑步/骑行等动态场景，务必给出现实安全提示。"
        ),
    },
    "feature_competitor_compare": {
        "domain": "presales_feature",
        "label": "竞品与品牌优势专家",
        "categories": {"product", "spec"},
        "sop_instruction": (
            "【二级专家指令：竞品与品牌对比】客观突出 AOC 90 年显示底蕴、连续 21 年全球显示器第一、62g 轻量化、"
            "0-600° 独立近视调节与 900 nits/120Hz 优势；严禁拉踩友商或编造未经核实的友商参数与实时售价。"
        ),
    },
    "tech_connection_setup": {
        "domain": "tech_usage",
        "label": "投屏连线与盒子专家",
        "categories": {"connection", "troubleshooting"},
        "sop_instruction": (
            "【二级专家指令：投屏连线指引】按编号 1-2-3 给出清晰的连线或转接器/投屏盒子供电接通顺序，"
            "明确区分直连口、5V 供电口与全功能视频线要求。"
        ),
    },
    "tech_troubleshoot_display": {
        "domain": "tech_usage",
        "label": "黑屏/模糊/无声排障专家",
        "categories": {"troubleshooting", "connection"},
        "sop_instruction": (
            "【二级专家指令：故障诊断排障】严格按 1-2-3 优先排查顺序引导用户：查全功能线 → 查 DP Alt Mode 接口 → "
            "调 0-600° 近视旋钮与鼻托出瞳区 → 查 2D/3D 模式误触与音频输出设备切换。"
        ),
    },
    "tech_osd_3d_control": {
        "domain": "tech_usage",
        "label": "灵动岛 OSD 与 2D/3D 专家",
        "categories": {"troubleshooting", "spec"},
        "sop_instruction": (
            "【二级专家指令：OSD 与按键操控】准确说明镜腿按键操作：短按【选择键】切亮度/音量、短按【+/-键】加减、"
            "长按【-键】3 秒切换 2D/3D 模式（兼容苹果空间视频与左右 3D 片源）。"
        ),
    },
    "aftersales_return_refund": {
        "domain": "aftersales_return",
        "label": "退货退款 SOP 与挽留专家",
        "categories": {"after_sales", "troubleshooting"},
        "sop_instruction": (
            "【二级专家指令：退货退款 SOP】先表达理解并共情；若用户是因为插上无画面、画面发虚或误以为不兼容而想退货，"
            "先温柔提供 30 秒快速排查方案尝试当场解决；同时绝不推诿或刁难，清晰列出平台订单页提交退货、保持原装全功能线与配件完整寄回的完整 SOP。"
        ),
    },
    "aftersales_warranty_repair": {
        "domain": "aftersales_return",
        "label": "一年质保与维修换新专家",
        "categories": {"after_sales", "troubleshooting"},
        "sop_instruction": (
            "【二级专家指令：质保维修】明确告知 AOC 官方一年质保政策，列出需准备的订单凭证、机身 SN 序列号与故障现象描述，"
            "区分非人为质保免费检测/维修/换新与人为损坏付费维修边界。"
        ),
    },
    "aftersales_missing_damage": {
        "domain": "aftersales_return",
        "label": "破损/缺件应急处理专家",
        "categories": {"after_sales", "order_logistics"},
        "sop_instruction": (
            "【二级专家指令：破损/缺件应急】第一时间致歉安抚，列出需要拍摄的 3 项留证（外箱面单、内包装配件、破损/缺件特写），"
            "指导通过订单页联系人工客服优先补发配件或极速换新。"
        ),
    },
    "order_shipping_tracking": {
        "domain": "order_logistics",
        "label": "订单与跨境物流专家",
        "categories": {"order_logistics", "after_sales"},
        "sop_instruction": (
            "【二级专家指令：订单与物流】礼貌说明智能客服不直接读取个人订单隐私系统，引导用户在 Amazon/购买平台订单页查看实时单号与送达时间，"
            "说明跨境清关与大促期间可能的时效波动，严禁编造库存数量或物流底价。"
        ),
    },
    "order_package_custom": {
        "domain": "order_logistics",
        "label": "包装清单与企业定制专家",
        "categories": {"order_logistics", "product"},
        "sop_instruction": (
            "【二级专家指令：包装配件与定制】清晰列出标配包装物品（眼镜本体、全功能 Type-C 视频线、收纳保护与说明书）以及可选配件"
            "（快拆近视镜片、HDMI 供电转接器、PD 边充边玩转接器）；若涉及企业/颜色定制，说明支持定制并引导商务对接。"
        ),
    },
}


@dataclass(frozen=True)
class IntentAnalysis:
    primary_domain: str
    primary_domain_label: str
    sub_scenario: str
    sub_scenario_label: str
    intent: str  # Kept for backwards-compatible telemetry / metrics
    intent_label: str
    language: str
    scenarios: list[str]
    detected_devices: list[str]
    rewritten_query: str
    used_history_rewrite: bool
    sop_instruction: str
    preferred_categories: set[str]


@dataclass(frozen=True)
class DeviceCompatibilityCheck:
    device: str
    status: str  # direct_dp | needs_adapter | check_port
    status_label: str
    connection_method: str
    notes: str

    def to_dict(self) -> dict[str, str]:
        return {
            "device": self.device,
            "status": self.status,
            "status_label": self.status_label,
            "connection_method": self.connection_method,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class ServiceSOPCard:
    sop_type: str  # return_refund | warranty_repair | missing_damage | shipping_tracking | package_custom
    title: str
    badge: str
    retention_tip: str
    checklist: list[str]
    channel_hint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "sop_type": self.sop_type,
            "title": self.title,
            "badge": self.badge,
            "retention_tip": self.retention_tip,
            "checklist": self.checklist,
            "channel_hint": self.channel_hint,
        }


@dataclass(frozen=True)
class CompressionReport:
    text: str
    kept_count: int
    raw_chars: int
    compressed_chars: int
    saved_pct: int


class IntentRouter:
    """Two-level hierarchical customer-service router: Stage 1 Primary Domain -> Stage 2 Sub-Scenario Specialist."""

    _DEVICE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
        ("iPhone 15 / 16 / 17", re.compile(r"iphone\s*(15|16|17)|苹果\s*(15|16|17)", re.I)),
        ("iPhone 14 及更早 (Lightning)", re.compile(r"iphone\s*(14|13|12|11|x|se)|苹果\s*(14|13|12|11)|lightning", re.I)),
        ("iPhone (需确认机型)", re.compile(r"\biphone\b|苹果手机", re.I)),
        ("MacBook", re.compile(r"macbook|\bmac\b|苹果电脑", re.I)),
        ("iPad (USB-C)", re.compile(r"\bipad\b", re.I)),
        ("Steam Deck", re.compile(r"steam\s*deck", re.I)),
        ("ROG Ally / Legion Go", re.compile(r"rog\s*ally|legion\s*go|拯救者掌机|win掌机", re.I)),
        ("Nintendo Switch", re.compile(r"\bswitch\b|任天堂", re.I)),
        ("PS5 / Xbox 主机", re.compile(r"\bps5\b|\bps4\b|\bxbox\b|游戏主机", re.I)),
        ("华为旗舰 (Mate / Pura)", re.compile(r"华为|huawei|mate\s*\d+|pura\s*\d+", re.I)),
        ("三星旗舰 (Galaxy S / Fold)", re.compile(r"三星|samsung|galaxy\s*(s|z|fold|flip)|dex", re.I)),
        ("小米 / OPPO / vivo / 荣耀", re.compile(r"小米|xiaomi|红米|redmi|oppo|vivo|荣耀|honor|一加|oneplus|安卓|android", re.I)),
        ("Windows 笔记本 / PC", re.compile(r"windows|win11|win10|台式机|笔记本|电脑|thinkpad|laptop|\bpc\b", re.I)),
    ]

    _SCENARIO_KEYWORDS: dict[str, tuple[str, ...]] = {
        "office": ("办公", "演示", "会议", "汇报", "ppt", "报表", "写代码", "文档", "office", "work", "presentation", "meeting"),
        "study": ("学习", "网课", "备考", "阅读", "论文", "study", "lecture"),
        "travel": ("出差", "差旅", "飞机", "高铁", "通勤", "旅行", "航班", "travel", "flight", "plane", "train"),
        "gaming": ("游戏", "电竞", "掌机", "延迟", "高刷", "120hz", "gaming", "game", "fps", "steam", "switch", "ps5"),
        "movie": ("观影", "电影", "追剧", "影院", "imax", "3d", "空间视频", "居家", "躺看", "movie", "cinema", "video"),
        "outdoor_fitness": ("跑步", "骑行", "运动", "户外", "直播", "提词", "健身", "running", "cycling", "outdoor", "live"),
    }

    _FOLLOWUP_CUES = (
        "那", "这个", "这款", "它", "支持吗", "行不行", "可以吗", "怎么调", "多少钱", "重量呢", "亮度呢", "近视呢",
        "怎么退", "保修呢", "what about", "how about", "does it", "can it", "and ",
    )

    def analyze(self, message: str, history: list[dict[str, str]] | None = None) -> IntentAnalysis:
        text = message.strip()
        lower = text.lower()
        language = self._detect_language(text)
        detected_devices = self._extract_devices(text)
        scenarios = [
            key for key, words in self._SCENARIO_KEYWORDS.items() if any(word in lower for word in words)
        ]

        rewritten_query = text
        used_history_rewrite = False
        if history and self._looks_like_followup(text, lower):
            prev_users = [item["content"].strip() for item in history if item.get("role") == "user" and item.get("content")]
            if prev_users:
                anchor = prev_users[-1][:90]
                rewritten_query = f"{anchor} {text}"
                used_history_rewrite = True
                if not detected_devices:
                    detected_devices = self._extract_devices(anchor)

        primary_domain, sub_scenario = self._route_two_level(lower, rewritten_query.lower(), detected_devices, scenarios)
        domain_meta = PRIMARY_DOMAINS[primary_domain]
        sub_meta = SUB_SCENARIOS[sub_scenario]

        return IntentAnalysis(
            primary_domain=primary_domain,
            primary_domain_label=domain_meta["label"],
            sub_scenario=sub_scenario,
            sub_scenario_label=sub_meta["label"],
            intent=primary_domain,
            intent_label=f"{domain_meta['label']} · {sub_meta['label']}",
            language=language,
            scenarios=scenarios,
            detected_devices=detected_devices,
            rewritten_query=rewritten_query,
            used_history_rewrite=used_history_rewrite,
            sop_instruction=sub_meta["sop_instruction"],
            preferred_categories=set(sub_meta["categories"]),
        )

    def _route_two_level(
        self,
        lower: str,
        rewritten_lower: str,
        devices: list[str],
        scenarios: list[str],
    ) -> tuple[str, str]:
        # =================================================================
        # LEVEL 1: PRIMARY CUSTOMER DOMAIN CLASSIFICATION
        # =================================================================

        # Domain A: After-Sales / Returns / Warranty / Damage
        damage_words = ("破损", "摔坏", "压扁", "碎了", "划痕", "少件", "缺配件", "缺少", "少了", "漏发", "发错货", "damaged", "broken", "missing", "scratched")
        return_words = ("退货", "退款", "退换", "换货", "退掉", "退回", "不想要", "不满意", "七天无理由", "30天", "return", "refund", "exchange")
        warranty_words = ("保修", "质保", "维修", "坏了", "售后", "换新", "修一下", "warranty", "repair", "after-sales", "aftersales")

        if any(w in lower for w in damage_words):
            return "aftersales_return", "aftersales_missing_damage"
        if any(w in lower for w in return_words):
            return "aftersales_return", "aftersales_return_refund"
        if any(w in lower for w in warranty_words):
            return "aftersales_return", "aftersales_warranty_repair"

        # Domain B: Order / Shipping / Package / Customization
        shipping_words = ("物流", "快递", "发货", "什么时候到", "几天到", "单号", "运单", "清关", "关税", "派送", "配送", "shipping", "delivery", "tracking", "order status")
        package_words = ("包装里", "配件清单", "带什么配件", "包含什么", "配了什么", "定制颜色", "企业定制", "大宗采购", "发票", "box contents", "what's in the box", "accessories")

        if any(w in lower for w in shipping_words):
            return "order_logistics", "order_shipping_tracking"
        if any(w in lower for w in package_words):
            return "order_logistics", "order_package_custom"

        # Domain C: Usage Guidance / Troubleshooting / OSD & 3D
        troubleshoot_words = (
            "黑屏", "无画面", "没画面", "不亮", "没声音", "无声", "模糊", "发虚", "重影", "花屏", "闪烁",
            "排查", "故障", "连不上", "点不亮", "no display", "black screen", "blurry", "no sound", "troubleshoot",
        )
        osd_words = ("osd", "灵动岛", "按键", "怎么调", "调节亮度", "调音量", "切换3d", "切3d", "2d", "3d模式", "长按", "button", "switch to 3d")
        setup_words = ("怎么连", "如何连接", "怎么接", "连接步骤", "投屏盒子怎么用", "转接器怎么接", "应该怎么连接", "how to connect", "setup guide")

        if any(w in lower for w in troubleshoot_words):
            return "tech_usage", "tech_troubleshoot_display"
        if any(w in lower for w in osd_words):
            return "tech_usage", "tech_osd_3d_control"
        if any(w in lower for w in setup_words):
            return "tech_usage", "tech_connection_setup"

        # Domain D: Pre-Sales Consultation / Features / Compatibility / Scenarios / Comparison
        compare_words = ("竞品", "对比", "比较", "友商", "雷鸟", "xreal", "rokid", "viture", "vision pro", "meta quest", "评测", "测评", "compare", "vs", "better than")
        compat_words = ("适配", "兼容", "直连", "支持吗", "能连", "能用吗", "type-c", "type c", "usb-c", "displayport", "dp", "hdmi", "转接", "compatible", "work with")
        spec_words = (
            "参数", "规格", "亮度", "nits", "尼特", "分辨率", "1080", "刷新率", "120hz", "重量", "多重", "几克",
            "62g", "67g", "近视", "散光", "屈光度", "度数", "瞳距", "视场角", "fov", "对比度", "色域",
            "oled", "birdbath", "麦克风", "扬声器", "供电", "续航", "充电", "5231", "5251", "3274", "区别", "型号", "spec", "weight", "myopia", "brightness",
        )

        if any(w in lower for w in compare_words):
            return "presales_feature", "feature_competitor_compare"
        if devices or any(w in lower for w in compat_words):
            return "presales_feature", "feature_device_compat"
        if any(w in lower for w in spec_words):
            return "presales_feature", "feature_display_optics"
        if scenarios or any(w in lower for w in ("适合", "推荐", "场景", "体验", "怎么样", "好用吗", "good for", "recommend")):
            return "presales_feature", "feature_scenario_match"

        # Fallback using rewritten query for short contextual follow-ups
        if rewritten_lower != lower:
            if any(w in rewritten_lower for w in return_words):
                return "aftersales_return", "aftersales_return_refund"
            if any(w in rewritten_lower for w in osd_words):
                return "tech_usage", "tech_osd_3d_control"
            if devices:
                return "presales_feature", "feature_device_compat"

        return "presales_feature", "feature_scenario_match"

    def _detect_language(self, text: str) -> str:
        zh_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
        en_chars = len(re.findall(r"[A-Za-z]", text))
        if zh_chars == 0 and en_chars > 0:
            return "en"
        return "zh"

    def _extract_devices(self, text: str) -> list[str]:
        found: list[str] = []
        for label, pattern in self._DEVICE_PATTERNS:
            if pattern.search(text):
                if label == "iPhone (需确认机型)" and any(item.startswith("iPhone ") for item in found):
                    continue
                found.append(label)
        return found[:3]

    def _looks_like_followup(self, text: str, lower: str) -> bool:
        if len(text) <= 14:
            return True
        return any(lower.startswith(cue) for cue in self._FOLLOWUP_CUES)


class DeviceCompatibilityTool:
    """Deterministic hardware compatibility verification tool for AOC Glasses."""

    _MATRIX: dict[str, tuple[str, str, str, str]] = {
        "iPhone 15 / 16 / 17": (
            "direct_dp",
            "Type-C DP 原生直连",
            "使用标配全功能 Type-C 视频线直连即插即用",
            "支持 DisplayPort Alt Mode 与空间视频 3D 播放；如需边看边充电，可搭配带 PD 供电的一分二转接器。",
        ),
        "iPhone 14 及更早 (Lightning)": (
            "needs_adapter",
            "需转接器 / 投屏盒子",
            "Lightning 数字影音转接器 + HDMI 转 Type-C(带供电) 转接器，或使用便携无线投屏盒子",
            "Lightning 接口不原生支持 Type-C DP 输出，且转接链路需提供 5V 供电以点亮眼镜。",
        ),
        "iPhone (需确认机型)": (
            "check_port",
            "按接口分情况支持",
            "iPhone 15 及更新机型可 Type-C 直连；iPhone 14 及更早 Lightning 机型需配转接器或投屏盒子",
            "建议先确认用户的具体 iPhone 型号。",
        ),
        "MacBook": (
            "direct_dp",
            "雷电 / Type-C 原生直连",
            "直接插入 MacBook 任意雷电/USB-C 接口即可扩展或镜像 201 英寸巨幕",
            "支持 1920×1080 最高 120Hz 刷新率，适合移动多屏办公与演示。",
        ),
        "iPad (USB-C)": (
            "direct_dp",
            "Type-C DP 原生直连",
            "USB-C 接口的 iPad Pro / iPad Air / iPad mini 6+ 可使用标配线直连",
            "M 系列 iPad 还可搭配台前调度获得接近桌面级的扩展大屏体验。",
        ),
        "Steam Deck": (
            "direct_dp",
            "Type-C DP 原生直连",
            "标配全功能线直连顶部 USB-C 接口即插即用",
            "120Hz 刷新率 + <1ms 响应，躺玩大屏体验出色；长时间游玩建议配 PD 边充边玩转接器。",
        ),
        "ROG Ally / Legion Go": (
            "direct_dp",
            "Type-C DP 原生直连",
            "直连机身全功能 USB-C / USB4 接口即插即用",
            "支持高帧率低延迟大屏输出，眼镜由掌机 5V/0.5A 供电免充电。",
        ),
        "Nintendo Switch": (
            "needs_adapter",
            "需专用转接器 / 底座",
            "搭配 Switch 便携投屏底座或支持 Switch 协议的带供电 Type-C 转接器（或原装底座 + HDMI 转 Type-C 供电线）",
            "Switch 原生 C 口采用非标准 DP 供电协议，无法用单根普通线直接点亮眼镜。",
        ),
        "PS5 / Xbox 主机": (
            "needs_adapter",
            "需 HDMI 转 Type-C(带供电) 适配器",
            "主机 HDMI 口 → HDMI 转 Type-C 带 5V 供电转接器 → 眼镜全功能线",
            "务必确认转接器为 HDMI(输入) 转 Type-C(输出) 方向，并接入 5V 电源供电。",
        ),
        "华为旗舰 (Mate / Pura)": (
            "direct_dp",
            "Type-C DP 原生直连",
            "华为 Mate / Pura 系列旗舰大多支持 USB 3.1/DP 输出，支持一线直连及电脑模式",
            "部分畅享/nova 中端机型可能仅支持 USB 2.0，需核对是否支持 DP 视频输出。",
        ),
        "三星旗舰 (Galaxy S / Fold)": (
            "direct_dp",
            "Type-C DP 原生直连 (支持 DeX)",
            "三星 S 系列与 Fold 系列支持 Type-C DP 一线直连，并可自动启动 Samsung DeX 桌面模式",
            "A 系列中端机型通常不支持 DP 输出，需搭配投屏盒子。",
        ),
        "小米 / OPPO / vivo / 荣耀": (
            "check_port",
            "需核对机型是否支持 USB-C DP 输出",
            "部分搭载 USB 3.2 + DP Alt Mode 的高端旗舰（如小米 Ultra/数字高配、荣耀 Magic 旗舰、vivo X 系列等）可直连；仅 USB 2.0 机型需配无线投屏盒子",
            "引导用户提供具体手机型号，以便精准确认是否需要投屏盒子。",
        ),
        "Windows 笔记本 / PC": (
            "check_port",
            "雷电 / 全功能 C 口直连，HDMI 口需转接",
            "带闪电(雷电)或 DP 图标的 Type-C 接口可直接插用；若电脑只有 HDMI 或普通充电 C 口，需 HDMI 转 Type-C(带供电) 适配器",
            "若笔记本有多个 C 口却黑屏，优先切换至带雷电/DP 标志的接口测试。",
        ),
    }

    def check(self, devices: list[str]) -> list[DeviceCompatibilityCheck]:
        results: list[DeviceCompatibilityCheck] = []
        for device in devices:
            entry = self._MATRIX.get(device)
            if entry:
                results.append(
                    DeviceCompatibilityCheck(
                        device=device,
                        status=entry[0],
                        status_label=entry[1],
                        connection_method=entry[2],
                        notes=entry[3],
                    )
                )
        return results


class AfterSalesSOPTool:
    """Deterministic SOP tool for Returns, Warranty, Damaged Delivery, and Order Logistics."""

    def build_sop(self, analysis: IntentAnalysis, message: str) -> ServiceSOPCard | None:
        sub = analysis.sub_scenario
        lower = message.lower()
        if sub == "aftersales_return_refund":
            tech_symptom = any(w in lower for w in ("黑屏", "没画面", "无画面", "模糊", "连不上", "不兼容", "不会用", "不好用"))
            return ServiceSOPCard(
                sop_type="return_refund",
                title="退货退款标准 SOP 指引",
                badge="体验排查 + 透明退换",
                retention_tip=(
                    "检测到可能属于连线/调焦可秒解问题：建议先核对标配全功能线与 0-600° 近视旋钮，若仍决定退货可按下方流程办理。"
                    if tech_symptom
                    else "如在平台无理由退换窗口期内，可直接在订单页自助发起申请。"
                ),
                checklist=[
                    "确认眼镜主体外观完好、镜片无明显人为划伤",
                    "将原装全功能 Type-C 视频线、收纳盒、鼻托及说明书完整装回原盒",
                    "在 Amazon / 购买平台“我的订单”中选择退货/换货原因并获取退货标签",
                ],
                channel_hint="具体退货期限、运费归属及退款到账时间以订单所在电商站点实时规则为准。",
            )
        if sub == "aftersales_warranty_repair":
            return ServiceSOPCard(
                sop_type="warranty_repair",
                title="AOC 官方一年质保服务 SOP",
                badge="官方一年质保",
                retention_tip="非人为损坏的显示、音频或按键异常均支持一年质保检测与维修/换新。",
                checklist=[
                    "准备购买平台订单号 / 购买凭证截图",
                    "记录镜腿内侧或外包装上的机身 SN 序列号",
                    "拍摄 10 秒故障现象短视频（如无画面/单眼异常/按键无响应）以便快速定损",
                ],
                channel_hint="请通过购买渠道订单页发起售后工单或联系官方客服登记寄修。",
            )
        if sub == "aftersales_missing_damage":
            return ServiceSOPCard(
                sop_type="missing_damage",
                title="收货破损 / 缺件极速处理 SOP",
                badge="优先补发 / 换新",
                retention_tip="请保留原快递外箱，避免丢弃面单与内衬，以便物流理赔与极速补发。",
                checklist=[
                    "拍摄清晰快递外箱及物流面单照片",
                    "拍摄开箱内部全部物品全家福（标注缺失或破损处）",
                    "提供平台订单号给订单页人工客服，优先安排配件补发或免费换新",
                ],
                channel_hint="核实留证后通常可走极速补发或换新通道。",
            )
        if sub == "order_shipping_tracking":
            return ServiceSOPCard(
                sop_type="shipping_tracking",
                title="订单进度与跨境物流查询指引",
                badge="平台实时轨迹",
                retention_tip="为保护隐私，AI 客服不直接读取个人订单号；订单页可查看承运商实时节点。",
                checklist=[
                    "打开购买平台（如 Amazon Orders）进入对应订单详情",
                    "查看承运商单号与预计送达日期（Estimated Delivery）",
                    "若超预计送达时间仍无物流更新，请在订单页一键联系平台/店铺人工核查",
                ],
                channel_hint="跨境物流可能受海关清关与旺季运力影响，以承运商实时状态为准。",
            )
        if sub == "order_package_custom":
            return ServiceSOPCard(
                sop_type="package_custom",
                title="标准配件清单与定制说明",
                badge="配件核对 / 支持定制",
                retention_tip="请妥善保存随附的全功能 Type-C 视频线，普通手机充电线无法替代传视频。",
                checklist=[
                    "标配清单：AOC 智能眼镜主机、全功能 Type-C 视频线、收纳保护、说明书",
                    "可选搭配：快拆定制近视/散光镜片、HDMI 转 Type-C 供电线、PD 一分二边充边玩转接器",
                    "企业/渠道颜色定制：支持按需定制，可留言数量与需求转商务对接",
                ],
                channel_hint="具体版本附赠配件以商品详情页 SKU 规格表为准。",
            )
        return None


class ContextCompressor:
    """Compresses retrieved knowledge context to stay within token budget and reduce prompt cost ~20%-35%."""

    def compress(
        self,
        sources: list[RetrievalResult],
        max_chunks: int = 5,
        enabled: bool = True,
    ) -> CompressionReport:
        selected = sources[: max(1, max_chunks)]
        raw_parts = [
            f"[{idx + 1}] {item.chunk.title}（来源：{item.chunk.source}，标签：{'/'.join(item.chunk.tags)}）\n{item.chunk.body}"
            for idx, item in enumerate(selected)
        ]
        raw_text = "\n\n".join(raw_parts)
        raw_chars = len(raw_text)

        if not selected:
            return CompressionReport(text="", kept_count=0, raw_chars=0, compressed_chars=0, saved_pct=0)

        if not enabled:
            return CompressionReport(
                text=raw_text,
                kept_count=len(selected),
                raw_chars=raw_chars,
                compressed_chars=raw_chars,
                saved_pct=0,
            )

        compact_parts: list[str] = []
        seen_sentences: set[str] = set()
        for idx, item in enumerate(selected):
            sentences = [seg.strip() for seg in re.split(r"(?<=[。！？；\.\!\?])", item.chunk.body) if seg.strip()]
            kept_sentences: list[str] = []
            max_sentences = 4 if idx < 2 else 2
            for sentence in sentences:
                norm = re.sub(r"\s+", "", sentence)
                if norm and norm not in seen_sentences:
                    seen_sentences.add(norm)
                    kept_sentences.append(sentence)
                if len(kept_sentences) >= max_sentences:
                    break
            body_compact = "".join(kept_sentences) or item.chunk.body[:180]
            compact_parts.append(f"[{idx + 1}] {item.chunk.title}：{body_compact}")

        compressed_text = "\n".join(compact_parts)
        compressed_chars = len(compressed_text)
        saved_pct = max(0, round((1 - compressed_chars / max(raw_chars, 1)) * 100))
        return CompressionReport(
            text=compressed_text,
            kept_count=len(selected),
            raw_chars=raw_chars,
            compressed_chars=compressed_chars,
            saved_pct=saved_pct,
        )


class FollowupGenerator:
    """Generates contextual next-step suggestion chips matched to the 2-level specialist route."""

    def suggest(self, analysis: IntentAnalysis) -> list[str]:
        if analysis.language == "en":
            by_domain = {
                "aftersales_return": [
                    "Let's troubleshoot my display issue first before returning",
                    "What accessories must be included for a return?",
                    "How does the 1-year official AOC warranty work?",
                ],
                "order_logistics": [
                    "What comes inside the standard package?",
                    "Check if my phone or laptop supports USB-C DP",
                    "Do you support custom colors or bulk orders?",
                ],
                "tech_usage": [
                    "How do I switch between 2D and 3D mode?",
                    "Why is the image slightly blurry near the edges?",
                    "Can I charge my phone while using the glasses?",
                ],
            }
            return by_domain.get(
                analysis.primary_domain,
                [
                    "Check compatibility with my iPhone 15 / Steam Deck",
                    "How does the 0-600° myopia adjustment work?",
                    "What is the return & 1-year warranty policy?",
                ],
            )

        by_sub: dict[str, list[str]] = {
            "aftersales_return_refund": [
                "帮我先 30 秒排查一下是不是线材或接口问题",
                "退货寄回时需要保留哪些原装配件？",
                "如果只是想换货或走一年质保怎么处理？",
            ],
            "aftersales_warranty_repair": [
                "一年质保具体涵盖哪些故障范围？",
                "机身 SN 序列号在哪里查看？",
                "收货发现镜片划痕或缺少视频线怎么办？",
            ],
            "aftersales_missing_damage": [
                "退货和直接换新哪个处理更快？",
                "标配包装原本应该包含哪些配件？",
                "官方一年质保是怎么保障的？",
            ],
            "order_shipping_tracking": [
                "包装里都带什么配件？需要额外买线吗？",
                "收到货后 iPhone 15 / MacBook 怎么直连？",
                "如果不适合我，支持退货或质保吗？",
            ],
            "order_package_custom": [
                "想边玩边给手机充电需要搭配什么转接器？",
                "ACA5231 和 ACA5251 两款型号怎么选？",
                "官方一年质保和退换货政策是什么？",
            ],
            "tech_troubleshoot_display": [
                "如何确认我的笔记本 C 口支持 DP 视频输出？",
                "画面重影是不是误触了 3D 模式？怎么切回 2D？",
                "排查后如果还是不亮，如何申请换新或退货？",
            ],
            "tech_osd_3d_control": [
                "插上之后黑屏或没声音怎么排查？",
                "支持苹果 iPhone 拍摄的 3D 空间视频吗？",
                "0-600° 近视调节旋钮怎么调最清晰？",
            ],
            "tech_connection_setup": [
                "插上没画面黑屏该按哪几步排查？",
                "怎么用镜腿按键调亮度和切换 3D 模式？",
                "Switch 和 PS5 分别需要什么转接器？",
            ],
            "feature_device_compat": [
                "边看边给手机/掌机充电怎么接？",
                "我有 400 度近视，需要额外配镜片吗？",
                "如果买回去不兼容，退货方便吗？",
            ],
            "feature_display_optics": [
                "我的 iPhone 15 / MacBook 能一线直连吗？",
                "ACA5231 定焦版和 ACA5251 调焦版怎么选？",
                "白昼或飞机靠窗环境 900 nits 够亮吗？",
            ],
        }
        return by_sub.get(
            analysis.sub_scenario,
            [
                "帮我核验 iPhone 15 / Switch / MacBook 能否直连",
                "201 英寸巨幕和 0-600° 近视调节详细参数",
                "不合适怎么退货？官方一年质保怎么保？",
            ],
        )


def build_architecture_blueprint(
    model_name: str,
    thinking_mode: str,
    retrieval_engine: str,
    safety_enabled: bool,
    web_search_enabled: bool,
    web_search_available: bool,
    context_compression: bool,
) -> dict[str, Any]:
    """Two-level hierarchical customer-service Agent blueprint for the interactive UI flowchart."""
    return {
        "name": "AOC Smart Glasses 2-Level Hierarchical Service Agent",
        "version": "2.1",
        "domains": PRIMARY_DOMAINS,
        "sub_scenarios": {
            key: {"domain": val["domain"], "label": val["label"]}
            for key, val in SUB_SCENARIOS.items()
        },
        "nodes": [
            {
                "id": "input_guardrail",
                "label": "输入安全护栏",
                "en_label": "Input Guardrail",
                "role": "Prompt 注入 / 密钥 / 底价合规拦截",
                "enabled": safety_enabled,
                "kind": "guard",
            },
            {
                "id": "primary_classifier",
                "label": "一级场景分类",
                "en_label": "L1 Domain Router",
                "role": "先分 4 大客户场景：售前功能 / 使用排障 / 售后退换 / 订单物流（结合 6 轮记忆）",
                "enabled": True,
                "kind": "router",
            },
            {
                "id": "sub_scenario_router",
                "label": "二级专家细分",
                "en_label": "L2 Sub-Scenario",
                "role": "按一级大类精准派发至 12 个细分专家 SOP（如退货挽留、黑屏排障、设备适配、光学规格）",
                "enabled": True,
                "kind": "specialist",
            },
            {
                "id": "pdf_spec_rag",
                "label": "PDF 手册 RAG",
                "en_label": "PDF Spec RAG",
                "role": f"当询问产品细节/规格/使用排障时触发：{retrieval_engine} 按页召回 PDF 技术手册并标注页码溯源",
                "enabled": True,
                "kind": "retrieval",
            },
            {
                "id": "specialist_tool",
                "label": "专家工具与知识库",
                "en_label": "Tools & SOP KB",
                "role": "按细分场景协同：通用知识库 + 设备 DP 适配核验工具 / 售后退换 SOP 工具 / 联网搜索",
                "enabled": True,
                "kind": "tool",
            },
            {
                "id": "llm_synthesis",
                "label": "DeepSeek 合成",
                "en_label": "DeepSeek Engine",
                "role": f"{model_name} · 思考:{thinking_mode}" + (" · 上下文压缩" if context_compression else ""),
                "enabled": True,
                "kind": "llm",
            },
            {
                "id": "output_guardrail",
                "label": "输出复检与入库",
                "en_label": "Output & Trace",
                "role": "敏感脱敏 · 来源溯源 · 智能追问 · SQLite 记忆持久化",
                "enabled": True,
                "kind": "output",
            },
        ],
    }
