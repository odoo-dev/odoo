from psycopg2 import IntegrityError

from odoo import fields
from odoo.tests import common
from odoo.tools import SQL, mute_logger, sql


class TestAnnex(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env['test_orm.annex']
        cls.partner = cls.env['res.partner'].create({'name': 'Annex Partner'})

    def annex_rows(self, annex, records, columns):
        self.env.flush_all()
        return dict(self.env.execute_query(SQL(
            'SELECT "id", (%s) FROM %s WHERE "id" IN %s',
            SQL(', ').join(SQL.identifier(column) for column in columns),
            SQL.identifier(self.Model._annex_table_name(annex)),
            tuple(records.ids),
        )))

    def test_create_read(self):
        record1, record2 = self.Model.create([
            {'name': 'one'},
            {'name': 'two', 'note': 'a note', 'amount': 3.0, 'partner_id': self.partner.id},
        ])
        # no annex row without a value; the default of 'priority' always creates one
        self.assertEqual(self.annex_rows('notes', record1 + record2, ['note']), {record2.id: 'a note'})
        self.assertEqual(
            self.annex_rows('extra', record1 + record2, ['amount']),
            {record1.id: None, record2.id: 3.0},
        )

        self.env.invalidate_all()
        self.assertRecordValues(record1 + record2, [
            {'name': 'one', 'note': False, 'amount': 0.0, 'priority': 5, 'total': 0.0, 'partner_id': False},
            {'name': 'two', 'note': 'a note', 'amount': 3.0, 'priority': 5, 'total': 6.0, 'partner_id': self.partner.id},
        ])

    def test_missing_row(self):
        record = self.Model.create({'name': 'one', 'amount': 3.0, 'flag': True, 'partner_id': self.partner.id})
        self.env.cr.execute(SQL('DELETE FROM test_orm_annex__extra WHERE "id" = %s', record.id))
        self.env.invalidate_all()
        self.assertRecordValues(record, [
            {'name': 'one', 'amount': 0.0, 'flag': False, 'priority': 0, 'partner_id': False},
        ])
        self.assertEqual(self.Model.search([('flag', '=', False), ('id', '=', record.id)]), record)
        self.assertFalse(self.Model.search([('flag', '=', True), ('id', '=', record.id)]))

    def test_fetch_queries(self):
        record = self.Model.create({'name': 'one', 'note': 'a note'})
        self.env.invalidate_all()
        # reading an annex field fetches its group, joined on the main table
        # that checks access; other annexes are not joined
        with self.assertQueries(['''
            SELECT "test_orm_annex"."id", "test_orm_annex__notes"."note",
                   "test_orm_annex__notes"."label"->>%s
            FROM "test_orm_annex"
            LEFT JOIN "test_orm_annex__notes" ON ("test_orm_annex"."id" = "test_orm_annex__notes"."id")
            WHERE "test_orm_annex"."id" IN %s
        ''']):
            self.assertEqual(record.note, 'a note')

        # reading main fields does not join any annex
        self.env.invalidate_all()
        with self.assertQueries(['''
            SELECT "test_orm_annex"."id", "test_orm_annex"."name", "test_orm_annex"."state", ...
            FROM "test_orm_annex"
            WHERE "test_orm_annex"."id" IN %s
        ''']):
            self.assertEqual(record.name, 'one')

        # write_date and write_uid are those of the latest of the main row
        # and the annex rows
        with self.assertQueries(['''
            SELECT "test_orm_annex"."id", (CASE GREATEST(
                "test_orm_annex"."write_date",
                "test_orm_annex__notes"."write_date",
                "test_orm_annex__extra"."write_date"
            )
                WHEN "test_orm_annex"."write_date" THEN "test_orm_annex"."write_uid"
                WHEN "test_orm_annex__notes"."write_date" THEN "test_orm_annex__notes"."write_uid"
                WHEN "test_orm_annex__extra"."write_date" THEN "test_orm_annex__extra"."write_uid"
            END), GREATEST(
                "test_orm_annex"."write_date",
                "test_orm_annex__notes"."write_date",
                "test_orm_annex__extra"."write_date"
            )
            FROM "test_orm_annex"
            LEFT JOIN "test_orm_annex__notes" ON ("test_orm_annex"."id" = "test_orm_annex__notes"."id")
            LEFT JOIN "test_orm_annex__extra" ON ("test_orm_annex"."id" = "test_orm_annex__extra"."id")
            WHERE "test_orm_annex"."id" IN %s
        ''']):
            self.assertTrue(record.write_date)

    def test_write(self):
        record = self.Model.create({'name': 'one'})
        self.assertNotIn(record.id, self.annex_rows('notes', record, ['note']))

        record.note = 'a note'
        self.assertEqual(self.annex_rows('notes', record, ['note']), {record.id: 'a note'})
        record.amount = 4.0
        self.env.invalidate_all()
        self.assertRecordValues(record, [{'note': 'a note', 'amount': 4.0, 'total': 8.0}])

        # writing NULL on a missing annex row creates it, to hold its write date
        record2 = self.Model.create({'name': 'two'})
        self.assertNotIn(record2.id, self.annex_rows('notes', record2, ['note']))
        record2.invalidate_recordset(['note'])
        record2.note = False
        self.assertEqual(self.annex_rows('notes', record2, ['note']), {record2.id: None})

    def test_write_date(self):
        """ Each table records the last change of its own fields, and the
        record's write_date and write_uid are those of the latest one. """
        tables = ('test_orm_annex', 'test_orm_annex__notes', 'test_orm_annex__extra')
        old = fields.Datetime.to_datetime('2000-01-01 00:00:00')
        now = self.env.cr.now()
        admin = self.env.user
        user = self.env['res.users'].create({'name': 'Annex User', 'login': 'annex_user'})
        record = self.Model.create({'name': 'one', 'note': 'a note', 'amount': 1.0})
        self.env.flush_all()

        def reset():
            for table in tables:
                self.env.cr.execute(SQL(
                    'UPDATE %s SET write_date = %s, write_uid = %s WHERE "id" = %s',
                    SQL.identifier(table), old, admin.id, record.id,
                ))
            self.env.invalidate_all()

        def table_updates():
            self.env.flush_all()
            return [
                row
                for table in tables
                for row in self.env.execute_query(SQL(
                    'SELECT write_date, write_uid FROM %s WHERE "id" = %s', SQL.identifier(table), record.id,
                ))
            ]

        def assert_last_update(write_date, write_uid):
            self.assertRecordValues(record, [{'write_date': write_date, 'write_uid': write_uid.id}])
            self.env.invalidate_all()
            self.assertRecordValues(record, [{'write_date': write_date, 'write_uid': write_uid.id}])
            domain = [('id', '=', record.id), ('write_date', '=', write_date)]
            self.assertEqual(self.Model.search(domain + [('write_uid', '=', write_uid.id)]), record)
            self.assertEqual(self.Model.search(domain + [('write_uid.name', '=', write_uid.name)]), record)

        reset()
        assert_last_update(old, admin)
        record.with_user(user).note = 'another note'
        self.assertEqual(table_updates(), [(old, admin.id), (now, user.id), (old, admin.id)])
        assert_last_update(now, user)

        reset()
        record.with_user(user).name = 'two'
        self.assertEqual(table_updates(), [(now, user.id), (old, admin.id), (old, admin.id)])
        assert_last_update(now, user)

        # the stored computed field 'total' is flushed in the same annex
        reset()
        record.with_user(user).amount = 2.0
        self.assertEqual(table_updates(), [(old, admin.id), (old, admin.id), (now, user.id)])
        assert_last_update(now, user)

        # a record without annex rows
        reset()
        for table in tables[1:]:
            self.env.cr.execute(SQL('DELETE FROM %s WHERE "id" = %s', SQL.identifier(table), record.id))
        assert_last_update(old, admin)

    def test_search_order_group(self):
        partner2 = self.env['res.partner'].create({'name': 'Other Partner'})
        records = self.Model.create([
            {'name': 'a', 'amount': 3.0, 'partner_id': self.partner.id},
            {'name': 'b', 'amount': 1.0, 'partner_id': partner2.id},
            {'name': 'c'},
        ])
        domain = [('id', 'in', records.ids)]
        self.assertEqual(self.Model.search(domain + [('amount', '>', 2)]), records[0])
        self.assertEqual(self.Model.search(domain + [('partner_id', '=', False)]), records[2])
        self.assertEqual(self.Model.search(domain + [('partner_id.name', '=', 'Other Partner')]), records[1])
        self.assertEqual(self.Model.search(domain + [('note', '=', False)]), records)
        self.assertEqual(self.Model.search(domain, order='amount, id').mapped('name'), ['b', 'a', 'c'])
        self.assertEqual(self.Model.search(domain, order='partner_id, id').mapped('name'), ['a', 'b', 'c'])
        self.assertEqual(
            self.Model._read_group(domain, ['partner_id'], ['amount:sum']),
            [(self.partner, 3.0), (partner2, 1.0), (self.env['res.partner'], 0.0)],
        )

    def test_unlink(self):
        record = self.Model.create({'name': 'one', 'note': 'a note', 'amount': 1.0})
        self.env.flush_all()
        record_id = record.id
        record.unlink()
        for table in ('test_orm_annex__notes', 'test_orm_annex__extra'):
            self.assertFalse(self.env.execute_query(SQL(
                'SELECT 1 FROM %s WHERE "id" = %s', SQL.identifier(table), record_id,
            )))

    def test_many2one_ondelete(self):
        partner = self.env['res.partner'].create({'name': 'Doomed'})
        record = self.Model.create({'name': 'one', 'partner_id': partner.id})
        partner.unlink()
        self.env.invalidate_all()
        self.assertTrue(record.exists())
        self.assertFalse(record.partner_id)

    def test_translate(self):
        self.env['res.lang']._activate_lang('fr_FR')
        record = self.Model.create({'name': 'one', 'label': 'Label'})
        record.with_context(lang='fr_FR').label = 'Étiquette'
        self.env.invalidate_all()
        self.assertEqual(record.label, 'Label')
        self.assertEqual(record.with_context(lang='fr_FR').label, 'Étiquette')
        self.assertEqual(self.Model.with_context(lang='fr_FR').search([('label', '=', 'Étiquette')]), record)

    def test_company_dependent(self):
        company1 = self.env.company
        company2 = self.env['res.company'].create({'name': 'Annex Company'})
        record = self.Model.create({'name': 'one'})
        record.with_company(company1).code = 'C1'
        record.with_company(company2).code = 'C2'
        self.env.invalidate_all()
        self.assertEqual(record.with_company(company1).code, 'C1')
        self.assertEqual(record.with_company(company2).code, 'C2')
        self.assertEqual(self.Model.with_company(company2).search([('code', '=', 'C2')]), record)

    def test_recursion(self):
        parent, child = self.Model.create([{'name': 'parent'}, {'name': 'child'}])
        child.parent_id = parent
        self.assertFalse(parent._has_cycle())
        parent.parent_id = child
        self.assertTrue(parent._has_cycle())

    def test_move_column(self):
        """ A field whose annex changes has its column and values moved. """
        cr = self.env.cr
        record1, record2 = self.Model.create([{'name': 'one', 'note': 'a note'}, {'name': 'two'}])
        self.env.flush_all()

        # simulate 'note' being stored in the main table before
        self.Model._move_column(self.Model._fields['note'], 'test_orm_annex__notes', 'test_orm_annex')
        self.assertIn('note', sql.table_columns(cr, 'test_orm_annex'))
        self.assertNotIn('note', sql.table_columns(cr, 'test_orm_annex__notes'))

        self.registry.init_models(cr, ['test_orm.annex'], {})
        self.assertIn('note', sql.table_columns(cr, 'test_orm_annex__notes'))
        self.assertNotIn('note', sql.table_columns(cr, 'test_orm_annex'))
        self.env.invalidate_all()
        self.assertEqual(record1.note, 'a note')
        self.assertFalse(record2.note)

    def test_table_objects(self):
        """ An SQL object is created on the table that stores its fields. """
        def table_of(name):
            [[table]] = self.env.execute_query(SQL(
                """ SELECT conrelid::regclass::text FROM pg_constraint WHERE conname = %(name)s
                    UNION ALL
                    SELECT indrelid::regclass::text FROM pg_index WHERE indexrelid = to_regclass(%(name)s) """,
                name=name,
            ))
            return table

        self.assertEqual(table_of('test_orm_annex_amount_positive'), 'test_orm_annex__extra')
        self.assertEqual(table_of('test_orm_annex_partner_amount_idx'), 'test_orm_annex__extra')
        self.assertEqual(table_of('test_orm_annex_name_idx'), 'test_orm_annex')
        for table_object in self.Model._table_objects.values():
            self.assertTrue(table_object.matches_database(self.Model), table_object)

        record = self.Model.create({'name': 'one'})
        with mute_logger('odoo.sql_db'), self.assertRaisesRegex(IntegrityError, 'test_orm_annex_amount_positive'):
            record.amount = -1.0
            self.env.flush_all()
