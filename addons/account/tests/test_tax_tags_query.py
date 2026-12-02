from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import tagged
from odoo.tools import SQL


@tagged('post_install', '-at_install')
class TestTaxTagsQuery(AccountTestInvoicingCommon):

    def test_tax_tags_query(self):
        tags = self.env['account.account.tag'].create([
            {'name': name, 'applicability': 'taxes', 'active': False}
            for name in ('query_tag_a', 'query_tag_b')
        ])
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': self.company_data['default_journal_misc'].id,
            'date': '2020-01-01',
            'line_ids': [
                Command.create({
                    'account_id': self.company_data['default_account_revenue'].id,
                    'balance': balance,
                    'tax_tag_ids': [Command.set(line_tags.ids)],
                })
                for balance, line_tags in ((100, tags), (-40, tags[:1]), (-60, tags.browse()))
            ],
        })
        aml = self.env['account.move.line']
        query = aml._search([('move_id', '=', move.id)])
        self.assertEqual(self.env.execute_query(aml._get_tax_tags_query(query, tags)), [
            ('query_tag_a', 60, 2),
            ('query_tag_b', 100, 1),
        ])
        self.assertEqual(self.env.execute_query(aml._get_tax_tags_query(query, tags.browse())), [])
        query = aml._search([('move_id', '=', move.id), ('balance', '>', 0)])
        groupby_sql = aml._field_to_sql('account_move_line', 'account_id', query)
        self.assertEqual(self.env.execute_query(aml._get_tax_tags_query(
            query, tags, groupby_sql=groupby_sql,
            balance_select=SQL('account_move_line.balance * 2'),
            tail_query=SQL('LIMIT 1'),
        )), [('query_tag_a', 200, 1, self.company_data['default_account_revenue'].id)])
