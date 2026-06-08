import unittest
from pathlib import Path

from idc_compare.runtime import run_fixture, summarize
from idc_compare.template import TemplateValidationError, load_template, validate_template_dict

ROOT = Path(__file__).resolve().parents[1]


class CoreTests(unittest.TestCase):
    def test_template_fixture_normalizes_products(self):
        template = load_template(ROOT / "templates/examples/generic_card_fixed.yaml")
        html = (ROOT / "tests/fixtures/list.html").read_text(encoding="utf-8")
        result = run_fixture(template, html)
        summary = summarize(result)
        self.assertEqual(summary["raw_product_count"], 2)
        first = summary["products"][0]
        self.assertEqual(first["name"], "香港 CN2 VPS")
        self.assertEqual(first["compute"]["cpu_cores"], 2)
        self.assertEqual(first["compute"]["cpu_frequency_ghz"], 2.6)
        self.assertEqual(first["memory"]["memory_gb"], 4)
        self.assertEqual(first["network"]["uplink_mbps"], 10)
        self.assertEqual(first["network"]["downlink_mbps"], 30)
        self.assertIsNone(first["network"]["traffic_gb"])
        self.assertEqual(first["location"]["region"], "香港")
        self.assertEqual(first["line"]["line_type"], "CN2")
        self.assertEqual(first["promotion"]["coupons"][0]["code"], "NEW20")
        self.assertEqual(first["pricing"]["reseller_prices"][0]["amount"], 35)
        self.assertEqual(first["probes"]["test_ips"], ["203.0.113.10"])
        second = summary["products"][1]
        self.assertEqual(second["stock_status"], "sold_out")

    def test_template_safety_rejects_dangerous_url(self):
        bad = {
            "id": "bad",
            "version": "1",
            "type": "html",
            "provider_key": "x",
            "base_url": "https://example.com",
            "safety": {"readonly": True, "allowed_methods": ["GET"]},
            "request": {"entrypoints": [{"name": "x", "url": "/checkout", "method": "GET", "response_type": "html"}]},
            "parser": {"list": {"type": "html", "product_container": ".p", "fields": {"name": {"type": "text", "selector": ".n", "required": True}, "price_text": {"type": "text", "selector": ".p", "required": True}}}},
        }
        with self.assertRaises(TemplateValidationError) as ctx:
            validate_template_dict(bad)
        self.assertIn("dangerous", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
