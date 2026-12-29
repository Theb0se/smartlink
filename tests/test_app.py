import unittest
from datetime import timedelta

from app import create_app, db
from app.models.click import Click
from app.models.url import URL, utcnow_naive
from app.services import url_service
from config import TestingConfig


class SmartLinkTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestingConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_dashboard_empty_state(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"No shortened links yet", resp.data)
        self.assertIn(b"No click activity yet", resp.data)

    def test_health_endpoint(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["status"], "ok")

    def test_url_validation_rejects_bad_inputs(self):
        bad_urls = [
            "",
            "   ",
            "javascript:alert(1)",
            "ftp://example.com/file",
            "not-a-url",
            "https://invalid_host_without_dot",
            "https://example.com/has space",
        ]
        for bad in bad_urls:
            with self.assertRaises(url_service.URLValidationError, msg=f"Should reject {bad!r}"):
                url_service.validate_and_normalize_url(bad)

    def test_create_redirect_and_track_clicks(self):
        resp = self.client.post(
            "/links/new",
            data={
                "original_url": "https://example.com/docs/smartlink",
                "title": "SmartLink Docs",
                "custom_code": "docs2026",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Short Link Ready", resp.data)
        self.assertIn(b"docs2026", resp.data)

        # Desktop Chrome click
        r1 = self.client.get(
            "/docs2026",
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
            },
        )
        self.assertEqual(r1.status_code, 302)
        self.assertEqual(r1.headers["Location"], "https://example.com/docs/smartlink")

        # Mobile iPhone Safari click
        r2 = self.client.get(
            "/docs2026",
            headers={
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 Version/17.5 Mobile/15E148 Safari/604.1",
            },
        )
        self.assertEqual(r2.status_code, 302)

        # Verify SQLite records
        u = URL.query.filter_by(short_code="docs2026").first()
        self.assertIsNotNone(u)
        clicks = Click.query.filter_by(url_id=u.id).order_by(Click.id.asc()).all()
        self.assertEqual(len(clicks), 2)
        self.assertEqual(clicks[0].device_type, "desktop")
        self.assertEqual(clicks[0].browser, "Chrome")
        self.assertEqual(clicks[0].country, "Local Network")
        self.assertEqual(clicks[1].device_type, "mobile")

        # Analytics & details pages render cleanly with real data
        self.assertEqual(self.client.get(f"/links/{u.id}").status_code, 200)
        self.assertEqual(self.client.get("/analytics").status_code, 200)

    def test_ip_geolocation_public_and_private(self):
        from unittest.mock import MagicMock, patch
        import json

        from app.services import analytics_service

        # Private/local IPs never call external API
        self.assertEqual(
            analytics_service.lookup_ip_geolocation("127.0.0.1")["country"],
            "Local Network",
        )
        self.assertEqual(
            analytics_service.lookup_ip_geolocation("192.168.1.10")["country"],
            "Local Network",
        )

        # Public IP lookup parsed cleanly
        fake_resp = MagicMock()
        fake_resp.status = 200
        fake_resp.read.return_value = json.dumps(
            {"status": "success", "country": "India", "regionName": "Chhattisgarh", "city": "Bhilai"}
        ).encode("utf-8")
        fake_resp.__enter__.return_value = fake_resp
        with patch("app.services.analytics_service.urlopen", return_value=fake_resp):
            geo = analytics_service.lookup_ip_geolocation("8.8.8.8")
            self.assertEqual(geo["country"], "India")
            self.assertEqual(geo["region"], "Chhattisgarh")
            self.assertEqual(geo["city"], "Bhilai")

    def test_duplicate_and_reserved_codes(self):
        url_service.create_short_url("https://example.com/one", custom_code="mycode")
        with self.assertRaises(url_service.URLValidationError):
            url_service.create_short_url("https://example.com/two", custom_code="mycode")
        with self.assertRaises(url_service.URLValidationError):
            url_service.create_short_url("https://example.com/three", custom_code="analytics")

    def test_unknown_short_code_returns_404(self):
        resp = self.client.get("/nonexistent999")
        self.assertEqual(resp.status_code, 404)
        self.assertIn(b"Short link not found", resp.data)

    def test_inactive_link_blocks_redirect(self):
        u = url_service.create_short_url("https://example.com/toggle-test", custom_code="toggle1")
        self.client.post(f"/links/{u.id}/toggle")
        resp = self.client.get("/toggle1")
        self.assertEqual(resp.status_code, 410)
        self.assertIn(b"currently disabled", resp.data)
        self.assertEqual(Click.query.filter_by(url_id=u.id).count(), 0)

    def test_expired_link_blocks_redirect(self):
        past = utcnow_naive() - timedelta(hours=2)
        u = url_service.create_short_url(
            "https://example.com/expired",
            custom_code="exp1",
            expires_at=past,
        )
        resp = self.client.get("/exp1")
        self.assertEqual(resp.status_code, 410)
        self.assertIn(b"expired", resp.data)
        self.assertEqual(Click.query.filter_by(url_id=u.id).count(), 0)

    def test_delete_cascades_clicks(self):
        u = url_service.create_short_url("https://example.com/del", custom_code="del1")
        self.client.get("/del1")
        self.assertEqual(Click.query.filter_by(url_id=u.id).count(), 1)

        resp = self.client.post(f"/links/{u.id}/delete", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(URL.query.filter_by(short_code="del1").first())
        self.assertEqual(Click.query.count(), 0)

    def test_qr_code_generation(self):
        u = url_service.create_short_url("https://example.com/qr", custom_code="qr1")
        resp = self.client.get(f"/links/{u.id}/qr")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "image/png")
        self.assertTrue(resp.data.startswith(b"\x89PNG"))

        dl = self.client.get(f"/links/{u.id}/qr?download=1")
        self.assertEqual(dl.status_code, 200)
        self.assertIn("attachment", dl.headers.get("Content-Disposition", ""))

    def test_search_filter_sort_links(self):
        url_service.create_short_url("https://python.org", title="Python Official", custom_code="py1")
        u2 = url_service.create_short_url("https://flask.palletsprojects.com", title="Flask Docs", custom_code="flk1")
        self.client.get("/flk1")

        resp = self.client.get("/links?q=Python")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Python Official", resp.data)
        self.assertNotIn(b"Flask Docs", resp.data)

        resp_sort = self.client.get("/links?sort=clicks_desc")
        self.assertEqual(resp_sort.status_code, 200)
        self.assertLess(resp_sort.data.find(b"Flask Docs"), resp_sort.data.find(b"Python Official"))

        self.client.post(f"/links/{u2.id}/toggle")
        resp_active = self.client.get("/links?status=active")
        self.assertIn(b"Python Official", resp_active.data)
        self.assertNotIn(b"Flask Docs", resp_active.data)

    def test_csrf_protection_enforced(self):
        csrf_app = create_app()
        csrf_app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            WTF_CSRF_ENABLED=True,
        )
        with csrf_app.app_context():
            db.create_all()
            client = csrf_app.test_client()
            resp = client.post("/links/new", data={"original_url": "https://example.com"})
            self.assertEqual(resp.status_code, 400)


if __name__ == "__main__":
    unittest.main()
