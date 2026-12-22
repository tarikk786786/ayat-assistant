"""Regression coverage of actual adaptive routing, not model quality claims."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from core.adaptive_intelligence import plan_turn
from core import multi_brain as mb
from providers.llm_multibrain import MultiBrainLLM


class AdaptiveIntelligenceTests(unittest.TestCase):
    def test_multilingual_intent(self):
        for text, task, fresh in [
            ("hi", "fast", False), ("السلام علیکم", "fast", False),
            ("Git bug fix", "coding", False), ("कोड ठीक करो", "coding", False),
            ("آج موسم کیا ہے", "reasoning", True), ("aaj weather", "reasoning", True),
            ("latest repo", "coding", True), ("digital photo", "vision", False),
            ("digital music", "reasoning", False),
            ("कैसे करूँ", "reasoning", False),
        ]:
            with self.subTest(text=text):
                result = plan_turn(text)
                self.assertEqual((result.task, result.fresh), (task, fresh))

    def test_latest_user_not_history_or_system(self):
        with patch.object(mb, "chat_with_fallback", return_value={"ok": True, "text": "hello"}) as call:
            MultiBrainLLM().complete([
                {"role": "system", "content": "You can code"},
                {"role": "user", "content": "fix python"},
                {"role": "assistant", "content": "fixed bug"},
                {"role": "user", "content": [{"type": "text", "text": "hi"}]},
            ])
        self.assertEqual(call.call_args.kwargs["task_type"], "fast")
        self.assertEqual(call.call_args.kwargs["total_deadline_s"], 12)
        self.assertFalse(call.call_args.kwargs["use_cache"])

    def test_tool_schema_and_user_timeout_forwarded(self):
        tool = {"name": "weather", "description": "Current weather",
                "parameters": {"type": "object", "required": ["city"]}}
        with patch.object(mb, "chat_with_fallback", return_value={"ok": True, "text": "ok"}) as call:
            MultiBrainLLM().complete([{"role": "user", "content": "aaj weather"}],
                                     [tool], timeout=2)
        self.assertIn('"required": ["city"]', call.call_args.args[0])
        self.assertEqual(call.call_args.kwargs["total_deadline_s"], 2)

    def test_default_chain_skips_paid_only_and_unrequested_local(self):
        with patch.object(mb, "_get_keys", return_value=["test-key"]), patch.object(mb, "_cooldowns", {}):
            chain = mb.select_provider_chain("coding")
            self.assertIn("groq", chain)
            self.assertNotIn("deepseek", chain)
            self.assertNotIn("aimlapi", chain)
            self.assertNotIn("ollama", chain)
            self.assertEqual(mb.select_provider_chain("offline"), ["ollama"])

    def test_text_only_route_cannot_answer_image(self):
        with patch.object(mb, "select_provider_chain", return_value=["gemini", "ollama"]), \
             patch.object(mb, "_shared_system_prompt", return_value=""), \
             patch("httpx.Client") as client:
            result = mb.chat_with_fallback("describe", images=[{"url": "https://example.com/a.jpg"}])
        self.assertFalse(result["ok"])
        self.assertIn("image", result["error"])
        client.assert_not_called()

    def test_images_are_forwarded_and_invalid_images_rejected(self):
        with patch.object(mb, "select_provider_chain", return_value=["openrouter"]), \
             patch.object(mb, "_shared_system_prompt", return_value=""), \
             patch.object(mb, "_record_stat"), patch.object(mb, "_next_key", return_value="key"), \
             patch("httpx.Client") as client:
            post = client.return_value.__enter__.return_value.post
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"choices": [{"message": {"content": "OK"}}]}
            result = mb.chat_with_fallback("describe", images=[{"url": "https://example.com/a.jpg"}])
            self.assertTrue(result["ok"])
            self.assertEqual(post.call_args.kwargs["json"]["messages"][1]["content"][1]["image_url"]["url"],
                             "https://example.com/a.jpg")
            post.reset_mock()
            result = mb.chat_with_fallback("describe", images=[{"invalid": True}])
            self.assertFalse(result["ok"])
            post.assert_not_called()

    def test_freshness_and_exclusions_bypass_cache(self):
        with patch.object(mb, "select_provider_chain", return_value=[]), \
             patch.object(mb, "_shared_system_prompt", return_value=""), \
             patch.object(mb, "_cache", {}), patch.object(mb, "_store_cache"):
            # An opt-in fresh request must not even look up a cache entry.
            class Guard(dict):
                def __contains__(self, key):
                    raise AssertionError("fresh/excluded request touched cache")
            with patch.object(mb, "_cache", Guard()):
                self.assertFalse(mb.chat_with_fallback("latest news", use_cache=True)["ok"])
                self.assertFalse(mb.chat_with_fallback("hi", use_cache=True, excluded_providers={"gemini"})["ok"])

    def test_recall_precise_multilingual_words(self):
        from memory import memory_manager as mm
        data = {"preferences": {"food": "biryani", "football": "yes",
                                "नाश्ता": "पराठा", "پسند": "چائے"}}
        with patch.object(mm, "load_memory", return_value=data):
            result = mm.search_memory("what is my food?")
            self.assertIn("biryani", result)
            self.assertNotIn("football", result)
            self.assertIn("पराठा", mm.search_memory("मेरा नाश्ता क्या है"))
            self.assertIn("چائے", mm.search_memory("میری پسند کیا ہے"))
            self.assertIn("Please name", mm.search_memory("what do you remember?"))

    def test_zero_budget_and_preferred_cooldown(self):
        with patch.object(mb, "select_provider_chain", return_value=[]), \
             patch.object(mb, "_shared_system_prompt", return_value=""), \
             patch.object(mb, "_cooldowns", {"groq": float("inf")}), \
             patch.object(mb, "_next_key", return_value="key"), patch("httpx.Client") as client:
            self.assertFalse(mb.chat_with_fallback("hi", preferred="groq")["ok"])
            client.assert_not_called()
        with patch.object(mb, "select_provider_chain", return_value=["groq"]), \
             patch.object(mb, "_shared_system_prompt", return_value=""), patch("httpx.Client") as client:
            self.assertFalse(mb.chat_with_fallback("hi", total_deadline_s=0)["ok"])
            client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
