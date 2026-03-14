from pathlib import Path

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import ProfileForm
from .models import UserProfile


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class AccountRegressionTests(TestCase):
    def test_user_profile_is_only_created_once(self):
        user = User.objects.create_user(username="alice", password="password123")

        self.assertEqual(UserProfile.objects.filter(user=user).count(), 1)

        user.email = "alice@example.com"
        user.save()

        self.assertEqual(UserProfile.objects.filter(user=user).count(), 1)

    def test_login_flow_redirects_to_upload(self):
        User.objects.create_user(username="bob", password="password123")

        response = self.client.post(
            reverse("login"),
            {"username": "bob", "password": "password123"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("upload"))

    def test_profile_page_heading_is_readable(self):
        template = Path(__file__).resolve().parent / "templates" / "accounts" / "profile.html"

        self.assertIn("<h1>Your Profile</h1>", template.read_text())

    def test_profile_form_rejects_zero_dot_spacing(self):
        user = User.objects.create_user(username="dana", password="password123")
        form = ProfileForm(
            data={"dot_spacing": 0, "style": "classic", "max_uploads": 10},
            instance=user.profile,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("Ensure this value is greater than or equal to 1.", form.errors["dot_spacing"])
