"""Verify New York regular and officially shortened cash equity sessions."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    'market_close_build', Path(__file__).resolve().parents[1] / 'scripts/v2/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class USMarketCloseTests(unittest.TestCase):
    def test_thanksgiving_early_close_quote_survives_weekend_publication(self):
        q = dict(status='previous_close', market_timezone='America/New_York',
                 quoted_at='2026-11-27T18:00:01+00:00')
        build.validate_us_previous_close(q, '2026-11-29T11:39:32+00:00')

    def test_quote_before_verified_close_is_rejected(self):
        for quoted_at in ('2026-11-27T17:59:59+00:00', '2026-11-30T20:59:59+00:00'):
            with self.subTest(quoted_at=quoted_at):
                q = dict(status='previous_close', market_timezone='America/New_York',
                         quoted_at=quoted_at)
                with self.assertRaisesRegex(ValueError, 'Ongoing US session'):
                    build.validate_us_previous_close(q, '2026-12-01T11:39:32+00:00')

    def test_date_only_close_uses_same_day_publication_time(self):
        for day, before, close in (
            ('2026-11-27', '17:59:59', '18:00:00'),
            ('2026-11-30', '20:59:59', '21:00:00'),
        ):
            with self.subTest(day=day):
                q = dict(status='previous_close', market_timezone='America/New_York',
                         quoted_at=day)
                with self.assertRaisesRegex(ValueError, 'Ongoing US session'):
                    build.validate_us_previous_close(q, f'{day}T{before}+00:00')
                build.validate_us_previous_close(q, f'{day}T{close}+00:00')
