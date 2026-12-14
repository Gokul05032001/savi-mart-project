from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role

User = get_user_model()


class DemoAuthTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="bdmanager",
            email="bdmanager@savomart.demo",
            password="demo1234",
            role=Role.BD_MANAGER,
            is_demo=True,
            display_name="Priya",
        )

    def test_demo_users_public(self):
        resp = self.client.get("/api/users/demo-users/")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any(u["email"] == self.user.email for u in resp.json()))

    def test_demo_login(self):
        resp = self.client.post(
            "/api/users/demo-login/", {"email": "bdmanager@savomart.demo"}, format="json"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["role"], Role.BD_MANAGER)

    def test_header_auth(self):
        self.client.credentials(HTTP_X_DEMO_USER_ID=str(self.user.pk))
        resp = self.client.get("/api/users/me/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["email"], self.user.email)
