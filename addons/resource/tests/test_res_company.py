from datetime import date, datetime

from odoo.tests import TransactionCase, freeze_time


class TestResCompanyTimezone(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': 'Company'})
        cls.env.user.tz = 'Asia/Tokyo'

    def _set_company_tz(self, country_code, tz):
        self.company.country_id = self.env.ref(f'base.{country_code}')
        self.company.tz = tz

    def test_company_tz(self):
        self._set_company_tz('cl', 'America/Punta_Arenas')
        self.assertEqual(self.company._get_company_tz(), 'America/Punta_Arenas')

    def test_company_tz_outside_single_zone_country(self):
        """ The only timezone of the country is no guess. """
        self._set_company_tz('sa', 'Europe/Paris')
        self.assertTrue(self.company.tz_outside_country)
        self.assertEqual(self.company._get_company_tz(), 'Asia/Riyadh')

    def test_company_tz_outside_multi_zone_country(self):
        self._set_company_tz('cl', 'Europe/Paris')
        self.assertEqual(self.company._get_company_tz(), 'Asia/Tokyo')

    @freeze_time('2026-01-14 23:00:00')
    def test_company_datetime(self):
        self._set_company_tz('sa', 'Asia/Riyadh')
        self.assertEqual(self.company._get_company_datetime().isoformat(), '2026-01-15T02:00:00+03:00')
        self.assertEqual(self.company._get_company_datetime(datetime(2026, 1, 14, 20, 30)).isoformat(), '2026-01-14T23:30:00+03:00')
        self.assertEqual(self.company._get_company_today(), date(2026, 1, 15))
