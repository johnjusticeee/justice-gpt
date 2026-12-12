import unittest

from backend.app.main import ChatRequest, should_use_rag


class RAGRoutingTests(unittest.TestCase):
    def test_automatic_routing(self):
        cases = (
            ("Hello, how are you?", False),
            ("Explain SQL injection", True),
            ("How does penetration testing work?", True),
            ("What is the weather today?", False),
            ("Explain the OWASP Top 10", True),
            ("Search my documents for security policies", True),
        )

        for message, expected in cases:
            with self.subTest(message=message):
                self.assertEqual(should_use_rag(message), expected)

    def test_request_rag_override(self):
        self.assertIsNone(ChatRequest(message="Hello").use_rag)
        self.assertTrue(ChatRequest(message="Hello", use_rag=True).use_rag)
        self.assertFalse(
            ChatRequest(message="Explain SQL injection", use_rag=False).use_rag
        )


if __name__ == "__main__":
    unittest.main()
