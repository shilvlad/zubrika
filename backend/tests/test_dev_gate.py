import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from starlette.requests import Request
from app.modules.identity.api import local_enabled


def request(headers, method="GET"):
    return Request({"type": "http", "method": method, "headers": [(k.encode(), v.encode()) for k, v in headers.items()]})


@patch.dict(os.environ, {"APP_ENV": "dev", "AUTH_DEV_TEST": "true", "AUTH_DEV_ORIGIN": "https://dev.example.com"})
class DevGateTests(unittest.TestCase):
    def test_requires_edge_marker(self):
        with self.assertRaises(HTTPException):
            local_enabled(request({"host": "dev.example.com", "x-forwarded-proto": "https"}))

    def test_requires_origin_for_mutation(self):
        with self.assertRaises(HTTPException):
            local_enabled(request({"host": "dev.example.com", "x-forwarded-proto": "https", "x-zubrika-dev-gate": "verified"}, "POST"))

    def test_valid_mutation(self):
        local_enabled(request({"host": "dev.example.com", "x-forwarded-proto": "https", "x-zubrika-dev-gate": "verified", "origin": "https://dev.example.com"}, "POST"))
