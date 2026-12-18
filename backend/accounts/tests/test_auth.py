from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

User = get_user_model()


class AuthenticationApiTests(APITestCase):
    def setUp(self):
        self.password = "correct-horse-battery"
        self.user = User.objects.create_user(
            username="alex",
            email="alex@example.com",
            password=self.password,
        )

    def test_csrf_sets_cookie(self):
        response = self.client.get("/api/auth/csrf/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("csrftoken", response.cookies)

    def test_login_and_me(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], "alex")
        self.assertNotIn("password", response.data)
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["username"], "alex")

    def test_login_with_email(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "alex@example.com", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

    def test_invalid_login(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": "nope"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_logout_requires_auth_and_clears_session(self):
        denied = self.client.post("/api/auth/logout/")
        self.assertEqual(denied.status_code, 401)
        self.client.force_login(self.user)
        response = self.client.post("/api/auth/logout/")
        self.assertEqual(response.status_code, 204)
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 401)

    def test_login_and_logout_require_csrf_when_checks_are_enforced(self):
        client = APIClient(enforce_csrf_checks=True)
        rejected = client.post(
            "/api/auth/login/",
            {"username": "alex", "password": self.password},
            format="json",
        )
        self.assertEqual(rejected.status_code, 403)

        client.get("/api/auth/csrf/")
        token = client.cookies["csrftoken"].value
        accepted = client.post(
            "/api/auth/login/",
            {"username": "alex", "password": self.password},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(accepted.status_code, 200)

        denied_logout = client.post("/api/auth/logout/")
        self.assertEqual(denied_logout.status_code, 403)
        client.get("/api/auth/csrf/")
        token = client.cookies["csrftoken"].value
        logged_out = client.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(logged_out.status_code, 204)

    def test_preferences_are_user_scoped(self):
        other = User.objects.create_user(username="jordan", password=self.password)
        self.client.force_login(self.user)
        response = self.client.patch(
            "/api/auth/preferences/",
            {"display_name": "Alex Morgan", "currency": "CAD"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["display_name"], "Alex Morgan")
        self.client.force_login(other)
        other_prefs = self.client.get("/api/auth/preferences/")
        self.assertNotEqual(other_prefs.data["display_name"], "Alex Morgan")

    def test_read_only_endpoints_do_not_create_preferences(self):
        from accounts.models import UserPreference

        self.client.force_login(self.user)
        for path in ("/api/auth/me/", "/api/auth/preferences/", "/api/dashboard/"):
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertFalse(UserPreference.objects.filter(user=self.user).exists())
