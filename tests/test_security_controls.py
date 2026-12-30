import unittest
from unittest.mock import patch

from app import app


class SecurityControlTests(unittest.TestCase):
    def test_request_size_limit_and_security_headers(self):
        self.assertEqual(app.config["MAX_CONTENT_LENGTH"], 5 * 1024 * 1024)

        response = app.test_client().get("/login")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(
            response.headers["Referrer-Policy"],
            "strict-origin-when-cross-origin",
        )

    def test_login_rate_limit_returns_clear_message(self):
        client = app.test_client()
        remote = {"REMOTE_ADDR": "198.51.100.10"}

        for _ in range(8):
            response = client.get("/login", environ_base=remote)
            self.assertNotEqual(response.status_code, 429)

        response = client.get("/login", environ_base=remote)

        self.assertEqual(response.status_code, 429)
        self.assertIn("Demasiadas solicitudes", response.get_data(as_text=True))

    def test_api_rate_limit_returns_json_error(self):
        client = app.test_client()
        remote = {"REMOTE_ADDR": "198.51.100.11"}
        response = None

        for _ in range(61):
            response = client.get(
                "/api/people/lookup?doc=123", environ_base=remote
            )
            if response.status_code == 429:
                break

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.get_json(), {
            "error": "Demasiadas solicitudes. Inténtalo de nuevo más tarde."
        })

    def test_dashboard_metrics_endpoint_returns_only_metric_counts(self):
        metrics = {
            "inside_count": 4,
            "entries_today": 12,
            "denied_today": 2,
        }
        client = app.test_client()
        with client.session_transaction() as browser_session:
            browser_session.update(usuario_id=12, organization_id=3, site_id=7)

        with patch(
            "controllers.dashboard_controller.get_dashboard_metrics",
            return_value=metrics,
        ):
            response = client.get("/api/dashboard/metrics")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), metrics)


if __name__ == "__main__":
    unittest.main()
