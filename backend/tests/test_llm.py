"""Юнит-тесты ретраев при лимите частоты (429). База и модели не нужны."""
import unittest
from unittest.mock import patch

import httpx2 as httpx  # openai SDK в этом окружении использует httpx2
from openai import RateLimitError

from sherpa import llm


def rate_limit_error() -> RateLimitError:
    request = httpx.Request("POST", "http://test.local/v1/chat/completions")
    return RateLimitError("Too Many Requests", response=httpx.Response(429, request=request), body=None)


class RateLimitRetryTests(unittest.TestCase):
    def test_succeeds_after_pauses(self):
        calls = []

        def fn():
            calls.append(1)
            if len(calls) < 3:
                raise rate_limit_error()
            return "ok"

        waits = []
        with patch("sherpa.llm.time.sleep") as sleep:
            result = llm.rate_limit_retry(fn, on_wait=waits.append)
        self.assertEqual(result, "ok")
        self.assertEqual(waits, list(llm.RATE_LIMIT_DELAYS))
        self.assertEqual(sleep.call_count, len(llm.RATE_LIMIT_DELAYS))

    def test_raises_when_delays_exhausted(self):
        def fn():
            raise rate_limit_error()

        with patch("sherpa.llm.time.sleep"):
            with self.assertRaises(RateLimitError):
                llm.rate_limit_retry(fn)

    def test_other_errors_not_retried(self):
        calls = []

        def fn():
            calls.append(1)
            raise ValueError("boom")

        with patch("sherpa.llm.time.sleep") as sleep:
            with self.assertRaises(ValueError):
                llm.rate_limit_retry(fn)
        self.assertEqual(len(calls), 1)
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
