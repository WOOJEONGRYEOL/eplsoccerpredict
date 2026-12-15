"""FPL API 캐시 폴백 단위 테스트 — 403/오류 시 파이프라인이 멈추지 않게 하는 장치.

    python3 -m unittest tests.test_fetch_cache -v

네트워크는 타지 않는다. `fetch.get` 을 가짜로 바꾸고, 캐시 경로만 임시 폴더로 돌린다.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from types import SimpleNamespace

from pipeline import fetch as F


class FplCacheTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self._orig_c = F.C
        F.C = SimpleNamespace(FPL_BOOT_CACHE=os.path.join(d, "fpl_bootstrap.json"),
                              FPL_FIX_CACHE=os.path.join(d, "fpl_fixtures.json"))
        self._orig_get = F.get
        self._orig_status = dict(F.FPL_STATUS)

    def tearDown(self):
        F.C = self._orig_c
        F.get = self._orig_get
        F.FPL_STATUS.clear()
        F.FPL_STATUS.update(self._orig_status)
        self.tmp.cleanup()

    def test_success_writes_cache_and_reports_live(self):
        F.get = lambda url, **kw: json.dumps({"teams": [{"id": 1, "name": "Arsenal"}]})
        boot = F.fpl_bootstrap()
        self.assertEqual(boot["teams"][0]["name"], "Arsenal")
        self.assertEqual(F.fpl_status()["source"], "live")
        self.assertTrue(os.path.exists(F.C.FPL_BOOT_CACHE))
        with open(F.C.FPL_BOOT_CACHE, encoding="utf-8") as f:
            cached = json.load(f)
        self.assertIn("fetched_at", cached)
        self.assertEqual(cached["data"], boot)

    def test_403_uses_last_cache(self):
        F.get = lambda url, **kw: json.dumps({"elements": [], "events": []})
        F.fpl_bootstrap()                       # 먼저 성공해 캐시를 남긴다

        def boom(url, **kw):
            raise F.SourceError("GET 실패 …: HTTP Error 403: Forbidden")

        F.get = boom
        boot = F.fpl_bootstrap()
        self.assertEqual(boot, {"elements": [], "events": []})
        self.assertEqual(F.fpl_status()["source"], "cache")
        self.assertIn("403", F.fpl_status()["error"])

    def test_no_cache_raises_source_error(self):
        def boom(url, **kw):
            raise F.SourceError("HTTP Error 403: Forbidden")

        F.get = boom
        with self.assertRaises(F.SourceError):
            F.fpl_fixtures()
        self.assertEqual(F.fpl_status()["source"], "fail")

    def test_broken_cache_file_is_ignored(self):
        os.makedirs(os.path.dirname(F.C.FPL_FIX_CACHE), exist_ok=True)
        with open(F.C.FPL_FIX_CACHE, "w", encoding="utf-8") as f:
            f.write("{not json")

        def boom(url, **kw):
            raise F.SourceError("timeout")

        F.get = boom
        with self.assertRaises(F.SourceError):
            F.fpl_fixtures()


class StoredFallbackTest(unittest.TestCase):
    """FPL 이 완전히 죽었을 때 latest.json 으로 일정·부상 보정을 복원하는 경로."""

    def test_stored_context_keeps_only_future_matches(self):
        from datetime import datetime, timezone

        from pipeline import run as R

        prev = {"gameweek": {"id": 16, "name": "Gameweek 16"},
                "matches": [{"id": 1, "gw": "16R", "kickoff_utc": "2026-12-19T12:30Z",
                             "home": "Brentford", "away": "Newcastle"},
                            {"id": 2, "gw": "16R", "kickoff_utc": "2026-12-01T12:30Z",
                             "home": "Arsenal", "away": "Chelsea"}],
                "teams": {"Brentford": {"name": "Brentford", "mult": 0.97,
                                        "badge": "https://resources.premierleague.com/premierleague/badges/70/t7.png",
                                        "inj": {"missing_share": 0.08, "absences": [], "n_out": 1, "n_doubt": 0}}}}
        now = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
        ctx = R._stored_context(prev, now)
        self.assertIsNotNone(ctx)
        self.assertEqual(len(ctx["rows"]), 1)                 # 이미 지난 경기는 제외
        self.assertEqual(ctx["rows"][0]["home"], "Brentford")
        self.assertEqual(ctx["gw_name"], "Gameweek 16")

        adj = R._stored_adj(prev)
        self.assertAlmostEqual(adj["Brentford"]["mult"], 0.97)
        self.assertEqual(adj["Brentford"]["code"], "7")       # 배지 URL 에서 팀 코드 복원
        self.assertIsNone(adj["Brentford"]["lineup"])

    def test_no_future_match_returns_none(self):
        from datetime import datetime, timezone

        from pipeline import run as R

        prev = {"matches": [{"id": 2, "kickoff_utc": "2026-12-01T12:30Z",
                             "home": "Arsenal", "away": "Chelsea"}]}
        self.assertIsNone(R._stored_context(prev, datetime(2026, 12, 15, tzinfo=timezone.utc)))


if __name__ == "__main__":
    unittest.main()
