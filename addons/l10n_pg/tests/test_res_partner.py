# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import TransactionCase, tagged


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestResPartnerPG(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_pg = cls.env.ref('base.pg')

    def test_is_company_from_ipa(self):
        """ Test that in PG only a partner with its own IPA number is a company. """
        individual = self.env['res.partner'].create({'name': 'PG Individual', 'country_id': self.country_pg.id, 'vat': '500123456'})
        self.assertFalse(individual.is_company)

        company = self.env['res.partner'].create({
            'name': 'PG Company',
            'country_id': self.country_pg.id,
            'vat': '500123456',
            'additional_identifiers': {'PG_IPA': '1-123456'},
        })
        self.assertTrue(company.is_company)

        individual.additional_identifiers = {'PG_IPA': '1-654321'}
        self.assertTrue(individual.is_company)

        contact = self.env['res.partner'].create({'name': 'PG Contact', 'country_id': self.country_pg.id, 'parent_id': company.id})
        self.assertFalse(contact.is_company)
