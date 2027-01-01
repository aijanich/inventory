from unittest.mock import patch

from django.contrib.auth import SESSION_KEY
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .google_login import NONCE_KEY
from .models import User


@override_settings(GOOGLE_CLIENT_ID="test.apps.googleusercontent.com")
class GoogleLoginTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("member", email="Member@gmail.com")
        self.url = reverse("google_login")

    def sign_in(self, **changes):
        page = self.client.get(reverse("login"))
        self.assertContains(page, "test.apps.googleusercontent.com")
        self.assertEqual(page["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")
        self.assertEqual(page["Referrer-Policy"], "strict-origin-when-cross-origin")
        claims = dict(email="member@gmail.com", email_verified=True, nonce=self.client.session[NONCE_KEY])
        claims.update(changes)
        with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims) as verify:
            response = self.client.post(self.url, {"credential": "test-token"})
            self.assertEqual(verify.call_args.args[2], "test.apps.googleusercontent.com")
        return response

    def test_existing_verified_user_only_once(self):
        self.assertRedirects(self.sign_in(), reverse("client_dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.session[SESSION_KEY], str(self.user.pk))
        self.assertNotIn(NONCE_KEY, self.client.session)
        self.assertEqual(User.objects.count(), 1)

    def test_reject_unknown_unverified_wrong_domain_and_nonce(self):
        for changes in (dict(email="unknown@gmail.com"), dict(email_verified=False),
                        dict(email_verified="false"), dict(nonce="other"), dict(email=None)):
            with self.subTest(changes=changes):
                self.assertEqual(self.sign_in(**changes).url, reverse("login"))
                self.assertNotIn(SESSION_KEY, self.client.session)
        self.user.email = "member@example.com"
        self.user.save()
        self.sign_in(email=self.user.email)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(User.objects.count(), 1)

    def test_inactive_or_duplicate_is_denied(self):
        self.user.is_active = False
        self.user.save()
        self.sign_in()
        self.assertNotIn(SESSION_KEY, self.client.session)
        User.objects.create_user("duplicate", email="member@gmail.com")
        self.sign_in()
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_requires_post_csrf_and_valid_token(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post(self.url).status_code, 403)
        self.client.get(reverse("login"))
        with patch("google.oauth2.id_token.verify_oauth2_token", side_effect=ValueError):
            self.assertEqual(self.client.post(self.url, {"credential": "bad"}).url, reverse("login"))
        self.assertNotIn(SESSION_KEY, self.client.session)

    @override_settings(GOOGLE_CLIENT_ID="")
    def test_disabled_without_client_id(self):
        self.assertNotContains(self.client.get(reverse("login")), "accounts.google.com/gsi")
        self.assertEqual(self.client.post(self.url).status_code, 404)
