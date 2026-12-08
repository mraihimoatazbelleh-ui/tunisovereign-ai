"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

from django.test import TestCase, override_settings


@override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:3000"])
class CorsTests(TestCase):
    PREFLIGHT = {"HTTP_ACCESS_CONTROL_REQUEST_METHOD": "POST"}

    def test_allowed_origin_gets_cors_header(self):
        response = self.client.options(
            "/api/auth/login/", HTTP_ORIGIN="http://localhost:3000", **self.PREFLIGHT)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://localhost:3000")

    def test_unknown_origin_gets_no_cors_header(self):
        response = self.client.options(
            "/api/auth/login/", HTTP_ORIGIN="http://evil.example.com", **self.PREFLIGHT)
        self.assertNotIn("access-control-allow-origin", response.headers)
