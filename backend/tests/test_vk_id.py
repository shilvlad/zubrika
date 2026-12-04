import os
import unittest
from unittest.mock import patch
from app.modules.identity.vk import client_id, pkce, exchange, ProviderError

class VKTests(unittest.TestCase):
    def test_pkce(self):
        self.assertEqual(pkce("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"), "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")
    @patch.dict(os.environ, {"APP_ENV":"prod","VK_CLIENT_ID":"123","AUTH_PROD_ORIGIN":"https://example.com"})
    @patch("app.modules.identity.vk.provider_post")
    def test_exchange(self, post):
        post.side_effect=[{"state":"abc","access_token":"token","user_id":42},{"user":{"user_id":"42","email":"a@example.com"}}]
        self.assertEqual(exchange("code","device","abc","verifier"), ("42","a@example.com"))
        self.assertEqual(post.call_args_list[0].args[1]["device_id"], "device")
        self.assertEqual(post.call_args_list[0].args[1]["code_verifier"], "verifier")
        post.side_effect=[{"state":"wrong","access_token":"token"}]
        with self.assertRaises(ProviderError):
            exchange("code","device","abc","verifier")
    @patch.dict(os.environ, {"APP_ENV":"dev","VK_CLIENT_ID":"123"})
    def test_disabled_on_dev(self):
        self.assertEqual(client_id(),"")
