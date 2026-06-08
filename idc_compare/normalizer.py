"""Normalize template raw fields into comparable IDC offers."""
from __future__ import annotations

import hashlib
import re
from typing import Any

LOCATION_KEYWORDS = {
    "香港": ["香港", "HK", "Hong Kong"],
    "美国": ["美国", "洛杉矶", "圣何塞", "US", "Los Angeles", "San Jose"],
    "日本": ["日本", "东京", "大阪", "JP", "Tokyo", "Osaka"],
    "新加坡": ["新加坡", "SG", "Singapore"],
    "台湾": ["台湾", "台北", "TW", "Taiwan"],
}
LINE_KEYWORDS = {
    "CN2": ["CN2", "CN2 GIA", "GIA"],
    "CMI": ["CMI", "移动优化", "移动直连"],
    "AS9929": ["9929", "AS9929", "联通精品"],
    "BGP": ["BGP", "多线"],
    "SoftBank": ["软银", "SoftBank"],
    "Cera": ["Cera", "CERA"],
    "IPLC": ["IPLC", "专线"],
}


def normalize(raw: dict[str, Any], template: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = list(raw.get("_warnings", []))
    hints = template.get("normalizer", {}).get("hints", {})
    text = _joined_text(raw)
    name = str(raw.get("name") or "未命名产品")
    url = raw.get("detail_url") or raw.get("product_url")
    provider_key = template["provider_key"]
    external_id = raw.get("external_id")
    product_key = _product_key(provider_key, external_id, name, url)

    prices = _parse_prices(raw, hints, warnings)
    offer = {
        "product_key": product_key,
        "provider_key": provider_key,
        "external_id": external_id,
        "name": name,
        "category": raw.get("category") or hints.get("category"),
        "location": {
            "region": _keyword_match(text, LOCATION_KEYWORDS) or "unknown",
            "country_or_area": None,
            "city": None,
            "datacenter": raw.get("datacenter") or _first_regex(text, [r"([A-Z]{2,}-?\d+)\s*机房", r"机房[:：]?\s*([^/\s]+)"]),
        },
        "line": {
            "line_type": _keyword_match(text, LINE_KEYWORDS) or "unknown",
            "china_optimized": None,
        },
        "compute": {
            "cpu_cores": _number(text, [r"(\d+)\s*(?:核|核心|vCPU|CPU)", r"(\d+)C"]),
            "cpu_model": raw.get("cpu_model"),
            "cpu_frequency_ghz": _number(text, [r"(\d+(?:\.\d+)?)\s*(?:GHz|G)\s*(?:主频|频率)?", r"主频[:：]?\s*(\d+(?:\.\d+)?)\s*(?:GHz|G)"]),
            "dedicated_cpu": None,
            "virtualization": _first_regex(text, [r"\b(KVM|Xen|OpenVZ|Hyper-V|VMware)\b"]),
        },
        "memory": {"memory_gb": _number(text, [r"(\d+(?:\.\d+)?)\s*(?:G|GB)\s*(?:内存|RAM)", r"内存[:：]?\s*(\d+(?:\.\d+)?)\s*(?:G|GB)"])},
        "storage": _storage(text),
        "network": {
            "bandwidth_mbps": _number(text, [r"(\d+(?:\.\d+)?)\s*(?:M|Mbps)\s*带宽", r"带宽[:：]?\s*(\d+(?:\.\d+)?)\s*(?:M|Mbps)"]),
            "uplink_mbps": _number(text, [r"上行(?:带宽)?[:：]?\s*(\d+(?:\.\d+)?)\s*(?:M|Mbps)"]),
            "downlink_mbps": _number(text, [r"下行(?:带宽)?[:：]?\s*(\d+(?:\.\d+)?)\s*(?:M|Mbps)"]),
            "traffic_gb": _traffic_gb(text),
            "ip_count": _number(text, [r"(\d+)\s*个?\s*(?:IPv4|IP)", r"IP[:：]?\s*(\d+)"]),
            "ipv6_count": _number(text, [r"IPv6[:：]?\s*(\d+)"]),
        },
        "security": {
            "defense_gbps": _number(text, [r"(\d+(?:\.\d+)?)\s*(?:G|Gbps)\s*(?:防御|防护|DDoS|DDOS)", r"防御[:：]?\s*(\d+(?:\.\d+)?)\s*(?:G|Gbps)"]),
            "firewall_note": raw.get("firewall_note"),
        },
        "os": {"available": _os_options(text), "default": None},
        "prices": prices,
        "promotion": {"coupons": _coupons(raw)},
        "pricing": {"reseller_prices": _reseller_prices(raw, hints)},
        "stock_status": _stock_status(raw),
        "stock": {"quantity": _number(_raw_value(raw, "stock_text"), [r"库存[:：]?\s*(\d+)", r"剩余[:：]?\s*(\d+)\s*(?:台|个|件)?"]), "raw_text": raw.get("stock_text")},
        "probes": {"test_ips": _test_ips(raw), "speedtest": None, "ip_quality": None, "firewall_connectivity": None},
        "source": {
            "url": url,
            "provider_key": provider_key,
            "upstream_provider": raw.get("upstream_provider"),
            "reseller_level": raw.get("reseller_level"),
            "template_id": template["id"],
            "template_version": template["version"],
        },
        "raw_fields": raw,
    }
    _warn_missing_core(offer, warnings)
    return offer, warnings


def _joined_text(raw: dict[str, Any]) -> str:
    keys = ["name", "summary", "full_spec_text", "detail_text", "detail_price_text", "datacenter_text", "cpu_frequency_text", "os_text"]
    return " / ".join(str(raw.get(key)) for key in keys if raw.get(key))


def _raw_value(raw: dict[str, Any], key: str) -> str:
    return str(raw.get(key) or "")


def _product_key(provider_key: str, external_id: Any, name: str, url: Any) -> str:
    base = "|".join([provider_key, str(external_id or ""), name.strip().lower(), str(url or "")])
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:24]


def _keyword_match(text: str, mapping: dict[str, list[str]]) -> str | None:
    lowered = text.lower()
    for value, keywords in mapping.items():
        if any(keyword.lower() in lowered for keyword in keywords):
            return value
    return None


def _first_regex(text: str, patterns: list[str]) -> str | None:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1)
    return None


def _number(text: str, patterns: list[str]) -> float | None:
    found = _first_regex(text, patterns)
    if found is None:
        return None
    try:
        number = float(found)
    except ValueError:
        return None
    return int(number) if number.is_integer() else number


def _traffic_gb(text: str) -> float | None:
    patterns = [
        r"流量[:：]?\s*(\d+(?:\.\d+)?)\s*(G|GB|T|TB)",
        r"(\d+(?:\.\d+)?)\s*(G|GB|T|TB)\s*流量",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        value = float(match.group(1))
        unit = match.group(2).upper()
        if unit in {"T", "TB"}:
            value *= 1024
        return int(value) if value.is_integer() else value
    return None


def _storage(text: str) -> dict[str, Any]:
    system_disk = _number(text, [r"(\d+(?:\.\d+)?)\s*(?:G|GB)\s*(?:SSD|NVMe|HDD|硬盘|系统盘)", r"系统盘[:：]?\s*(\d+(?:\.\d+)?)\s*(?:G|GB)"])
    data_disk = _number(text, [r"数据盘[:：]?\s*(\d+(?:\.\d+)?)\s*(?:G|GB)"])
    disk_type = _first_regex(text, [r"\b(NVMe|SSD|HDD)\b"])
    total = sum(v for v in [system_disk, data_disk] if isinstance(v, (int, float))) or None
    items = []
    if system_disk:
        items.append({"role": "system", "size_gb": system_disk, "type": disk_type})
    if data_disk:
        items.append({"role": "data", "size_gb": data_disk, "type": disk_type})
    return {"system_disk_gb": system_disk, "data_disk_gb": data_disk, "total_disk_gb": total, "disk_type": disk_type, "items": items}


def _os_options(text: str) -> list[str]:
    options = []
    for os_name in ["CentOS", "Debian", "Ubuntu", "Windows", "AlmaLinux", "Rocky"]:
        if os_name.lower() in text.lower():
            options.append(os_name)
    return options


def _parse_prices(raw: dict[str, Any], hints: dict[str, Any], warnings: list[str]) -> list[dict[str, Any]]:
    source = " / ".join(str(raw.get(k)) for k in ["price_text", "detail_price_text"] if raw.get(k))
    currency = hints.get("default_currency", "CNY")
    patterns = {
        "monthly": (1, [r"¥?\s*(\d+(?:\.\d+)?)\s*/\s*月", r"月付[:：]?\s*¥?\s*(\d+(?:\.\d+)?)", r"(\d+(?:\.\d+)?)\s*元\s*/\s*月"]),
        "quarterly": (3, [r"季付[:：]?\s*¥?\s*(\d+(?:\.\d+)?)"]),
        "semiannually": (6, [r"半年付[:：]?\s*¥?\s*(\d+(?:\.\d+)?)"]),
        "annually": (12, [r"年付[:：]?\s*¥?\s*(\d+(?:\.\d+)?)", r"¥?\s*(\d+(?:\.\d+)?)\s*/\s*年"]),
    }
    prices = []
    for cycle, (months, cycle_patterns) in patterns.items():
        amount = _number(source, cycle_patterns)
        if amount is not None:
            prices.append({"billing_cycle": cycle, "months": months, "amount": amount, "currency": currency, "effective_monthly_price": round(amount / months, 4), "raw_text": source})
    if not prices:
        amount = _number(source, [r"¥\s*(\d+(?:\.\d+)?)", r"(\d+(?:\.\d+)?)\s*元"])
        default_cycle = hints.get("default_billing_cycle")
        if amount is not None and default_cycle:
            months = {"monthly": 1, "quarterly": 3, "semiannually": 6, "annually": 12}.get(default_cycle, 1)
            prices.append({"billing_cycle": default_cycle, "months": months, "amount": amount, "currency": currency, "effective_monthly_price": round(amount / months, 4), "raw_text": source})
        elif amount is not None:
            prices.append({"billing_cycle": "unknown", "months": None, "amount": amount, "currency": currency, "effective_monthly_price": None, "raw_text": source})
            warnings.append("price amount found without billing cycle")
        else:
            warnings.append("price not recognized")
    return prices


def _stock_status(raw: dict[str, Any]) -> str:
    text = str(raw.get("stock_text") or raw.get("detail_text") or "")
    if any(word in text for word in ["缺货", "售罄", "已售完", "补货中", "无货"]):
        return "sold_out"
    if any(word in text for word in ["暂停销售", "不可购买", "维护中"]):
        return "disabled"
    if any(word in text for word in ["立即购买", "购买", "开通", "有货", "库存", "订购"]):
        return "onsale"
    return "unknown"


def _coupons(raw: dict[str, Any]) -> list[dict[str, Any]]:
    text = str(raw.get("coupon_text") or "")
    if not text:
        return []
    code = _first_regex(text, [r"优惠码[:：]?\s*([A-Za-z0-9_-]+)", r"\b([A-Z0-9]{4,})\b"])
    return [{"code": code, "description": text, "raw_text": text}] if code else [{"code": None, "description": text, "raw_text": text}]


def _reseller_prices(raw: dict[str, Any], hints: dict[str, Any]) -> list[dict[str, Any]]:
    text = str(raw.get("reseller_price_text") or raw.get("agent_price") or "")
    amount = _number(text, [r"代理价[:：]?\s*¥?\s*(\d+(?:\.\d+)?)", r"¥?\s*(\d+(?:\.\d+)?)\s*/?月"])
    if amount is None:
        return []
    return [{"level": raw.get("reseller_level") or "agent", "billing_cycle": "monthly", "amount": amount, "currency": hints.get("default_currency", "CNY"), "raw_text": text}]


def _test_ips(raw: dict[str, Any]) -> list[str]:
    text = str(raw.get("test_ip_text") or raw.get("test_ip") or "")
    return re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)


def _warn_missing_core(offer: dict[str, Any], warnings: list[str]) -> None:
    if offer["compute"]["cpu_cores"] is None:
        warnings.append("cpu_cores not recognized")
    if offer["memory"]["memory_gb"] is None:
        warnings.append("memory_gb not recognized")
    if offer["network"]["bandwidth_mbps"] is None and offer["network"]["uplink_mbps"] is None and offer["network"]["downlink_mbps"] is None:
        warnings.append("bandwidth not recognized")
