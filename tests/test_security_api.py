import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.app.main import app


class SecurityAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_is_available(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")

    def test_recon_requires_authorisation(self):
        response = self.client.post(
            "/api/v1/security/reconnaissance",
            json={"target": "example.com", "authorised": False},
        )
        self.assertEqual(response.status_code, 403)

    def test_vulnerability_analysis_requires_authorisation(self):
        response = self.client.post(
            "/api/v1/security/vulnerability-analysis",
            json={"finding": "Server returned a reflected parameter", "authorised": False},
        )
        self.assertEqual(response.status_code, 403)

    def test_knowledge_status_does_not_require_mutation(self):
        response = self.client.get("/api/v1/knowledge/status")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("chunks", data)
        self.assertIn("sources", data)

    def test_terminal_help_is_available_when_authorised(self):
        response = self.client.post(
            "/api/v1/terminal/execute",
            json={"command": "Get-Command Get-Help", "authorised": True},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("exit_code", response.json())

    def test_terminal_allows_shell_metacharacters(self):
        response = self.client.post(
            "/api/v1/terminal/execute",
            json={"command": "Write-Output first; Write-Output second", "authorised": True},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("first", response.json()["output"])
        self.assertIn("second", response.json()["output"])

    def test_bug_bounty_scope_requires_authorisation(self):
        response = self.client.post(
            "/api/v1/bug-bounty/validate",
            json={"program": "Example", "targets": ["example.com"], "exclusions": [], "authorised": False},
        )
        self.assertEqual(response.status_code, 403)

    def test_bug_bounty_wildcard_scope_accepts_subdomain(self):
        response = self.client.post(
            "/api/v1/bug-bounty/validate",
            json={"program": "Example", "targets": ["api.example.com"], "exclusions": [], "authorised": True},
        )
        self.assertEqual(response.status_code, 200)

    def test_bug_bounty_run_rejects_url_scheme(self):
        response = self.client.post(
            "/api/v1/bug-bounty/run",
            json={"program": "Example", "target": "https://example.com", "scope": ["example.com"], "exclusions": [], "authorised": True},
        )
        self.assertEqual(response.status_code, 400)

    def test_bug_bounty_scope_blocks_excluded_target(self):
        response = self.client.post(
            "/api/v1/bug-bounty/validate",
            json={"program": "Example", "targets": ["example.com", "legacy.example.com"], "exclusions": ["legacy.example.com"], "authorised": True},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("example.com", data["approved_targets"])
        self.assertEqual(len(data["blocked_targets"]), 1)

    def test_global_search_requires_authorisation(self):
        response = self.client.post(
            "/api/v1/global/search",
            json={"country": "United States", "company": "example.com", "limit": 10, "authorised": False},
        )
        self.assertEqual(response.status_code, 403)

    @patch("backend.app.main.GLOBAL_ASSET_PROVIDER", "")
    @patch("backend.app.main.CENSYS_PAT", "")
    @patch("backend.app.main.CENSYS_API_ID", "")
    @patch("backend.app.main.CENSYS_API_SECRET", "")
    @patch("backend.app.main.SHODAN_API_KEY", "")
    def test_global_search_reports_missing_provider(self):
        response = self.client.post(
            "/api/v1/global/search",
            json={"country": "United States", "company": "example.com", "limit": 10, "authorised": True},
        )
        self.assertIn(response.status_code, (503,))

    def test_terminal_network_command_requires_authorisation(self):
        response = self.client.post(
            "/api/v1/terminal/execute",
            json={"command": "dns example.com", "authorised": False},
        )
        self.assertEqual(response.status_code, 403)

    @patch("backend.app.main.generate_response", new_callable=AsyncMock)
    def test_chat_action_requires_confirmation(self, mock_generate):
        mock_generate.return_value = "Confirmation guidance is ready."
        response = self.client.post(
            "/api/v1/chat",
            json={
                "message": "run recon on example.com",
                "admin_authorised": False,
                "scope_confirmed": False,
            },
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["requires_confirmation"])
        self.assertEqual(data["actions"][0]["type"], "confirmation_required")

    @patch("backend.app.main.generate_response", new_callable=AsyncMock)
    def test_chat_authorized_global_asset_action(self, mock_generate):
        mock_generate.return_value = "Asset mapping is ready."
        response = self.client.post(
            "/api/v1/chat",
            json={
                "message": "map example.com",
                "admin_authorised": True,
                "scope_confirmed": True,
            },
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        action_types = [action["type"] for action in data["actions"]]
        self.assertIn("global_asset", action_types)

    @patch("backend.app.main.generate_response", new_callable=AsyncMock)
    def test_chat_bug_bounty_plan(self, mock_generate):
        mock_generate.return_value = "Bug bounty plan is ready."
        response = self.client.post(
            "/api/v1/chat",
            json={
                "message": "create a bug bounty plan on example.com",
                "admin_authorised": True,
                "scope_confirmed": True,
            },
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        action_types = [action["type"] for action in data["actions"]]
        self.assertIn("bug_bounty_plan", action_types)

    @patch("backend.app.main.generate_response", new_callable=AsyncMock)
    def test_chat_authorized_recon_action(self, mock_generate):
        mock_generate.return_value = "Reconnaissance guidance is ready."
        response = self.client.post(
            "/api/v1/chat",
            json={
                "message": "run recon on example.com",
                "admin_authorised": True,
                "scope_confirmed": True,
            },
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        action_types = [action["type"] for action in data["actions"]]
        self.assertIn("reconnaissance", action_types)


if __name__ == "__main__":
    unittest.main()
