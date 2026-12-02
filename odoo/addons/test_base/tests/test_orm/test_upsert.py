from datetime import date

from psycopg2.errors import UndefinedColumn, UniqueViolation

from odoo import SUPERUSER_ID, api, models, sql_db
from odoo.exceptions import AccessError, ConcurrencyError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import SQL


@tagged('at_install', '-post_install')
class TestUpsert(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Upsert = cls.env['test_orm.upsert']
        cls.other_company = cls.env['res.company'].create({'name': 'Other company'})

    def calls(self):
        return self.env.cr.cache.pop('test_orm_upsert_calls', [])

    def test_order_and_duplicates(self):
        existing = self.Upsert.create({'name': 'a', 'moment': '2026-01-01 10:00:00', 'value': 1})
        self.calls()

        records = self.Upsert._upsert([
            {'name': 'c', 'moment': '2026-01-01 10:00:00', 'value': 1},
            {'name': 'a', 'moment': '2026-01-01 11:00:00', 'value': 2},
            {'name': 'c', 'moment': '2026-01-01 12:00:00', 'value': 3},
            {'name': 'a', 'moment': '2026-01-01 13:00:00', 'value': 4},
            {'name': 'd', 'moment': '2026-01-01 10:00:00', 'value': 5},
        ])

        created_c, created_d = records[0], records[4]
        self.assertEqual(records.ids, [created_c.id, existing.id, created_c.id, existing.id, created_d.id])
        self.assertNotIn(existing, created_c + created_d)
        self.assertRecordValues(created_c + existing + created_d, [
            {'name': 'c', 'day': date(2026, 1, 1), 'value': 3},
            {'name': 'a', 'day': date(2026, 1, 1), 'value': 4},
            {'name': 'd', 'day': date(2026, 1, 1), 'value': 5},
        ])
        # existing records only go through write, new ones through create
        self.assertEqual(self.calls(), [('create', 2), ('write', 1), ('write', 1), ('write', 1)])

    def test_key_from_compute_and_default(self):
        existing = self.Upsert.create({'name': 'a', 'moment': '2026-01-01 08:00:00'})
        without_company = self.Upsert.create({'name': 'a', 'moment': '2026-01-01 08:00:00', 'company_id': False})

        # the day is computed from the moment, the company is the default one
        records = self.Upsert._upsert([{'name': 'a', 'moment': '2026-01-01 20:00:00', 'value': 3}])
        self.assertEqual(records, existing)
        self.assertRecordValues(existing + without_company, [
            {'value': 3, 'company_id': self.env.company.id},
            {'value': 0, 'company_id': False},
        ])

        # NULL is a value for COALESCE(company_id, 0)
        records = self.Upsert._upsert([{'name': 'a', 'moment': '2026-01-01 20:00:00', 'company_id': False, 'value': 4}])
        self.assertEqual(records, without_company)
        self.assertEqual(without_company.value, 4)

        # another day, another company: new records
        records = self.Upsert._upsert([
            {'name': 'a', 'moment': '2026-01-02 08:00:00'},
            {'name': 'a', 'moment': '2026-01-01 08:00:00', 'company_id': self.other_company.id},
        ])
        self.assertFalse(records & (existing + without_company))
        self.assertEqual(len(records), 2)

    def test_resolved_key_is_not_written(self):
        existing = self.Upsert.create({'name': 'a', 'company_id': False})
        # match on the name only: the default company serves the lookup only
        records = self.Upsert._upsert([{'name': 'a', 'value': 1}], key=['name'])
        self.assertEqual(records, existing)
        self.assertRecordValues(existing, [{'value': 1, 'company_id': False}])

    def test_null_key_never_conflicts(self):
        # without moment, the day is NULL: NULLs are distinct in the index
        records = self.Upsert._upsert([{'name': 'n'}, {'name': 'n'}])
        self.assertEqual(len(records), 2)
        self.assertEqual(len(records[0] | records[1]), 2)

    def test_update(self):
        draft = self.Upsert.create({'name': 'draft', 'moment': '2026-01-01 08:00:00'})
        done = self.Upsert.create({'name': 'done', 'moment': '2026-01-01 08:00:00', 'state': 'done'})
        vals_list = [
            {'name': 'draft', 'moment': '2026-01-01 09:00:00', 'value': 1},
            {'name': 'done', 'moment': '2026-01-01 09:00:00', 'value': 1},
        ]

        records = self.Upsert._upsert(vals_list, update=False)
        self.assertEqual(records, draft + done)
        self.assertEqual(records.mapped('value'), [0, 0])

        records = self.Upsert._upsert(vals_list, update=[('state', '=', 'draft')])
        self.assertEqual(records, draft + done)
        self.assertEqual(records.mapped('value'), [1, 0])

        # the domain applies to records created earlier in the same call too
        records = self.Upsert._upsert([
            {'name': 'new', 'moment': '2026-01-01 08:00:00', 'value': 1},
            {'name': 'new', 'moment': '2026-01-01 09:00:00', 'value': 2, 'state': 'done'},
            {'name': 'new', 'moment': '2026-01-01 10:00:00', 'value': 3},
        ], update=[('state', '=', 'draft')])
        self.assertEqual(len(records.ids), 3)
        self.assertEqual(len(set(records.ids)), 1)
        self.assertRecordValues(records[0], [{'value': 2, 'state': 'done'}])

    def test_archived_record_is_found(self):
        archived = self.Upsert.create({'name': 'a', 'moment': '2026-01-01 08:00:00', 'active': False})
        records = self.Upsert._upsert([{'name': 'a', 'moment': '2026-01-01 09:00:00', 'value': 1}])
        self.assertEqual(records, archived)
        self.assertRecordValues(archived, [{'value': 1, 'active': False}])

    def test_partial_index_and_access(self):
        Partial = self.env['test_orm.upsert.partial']
        existing = Partial.create({'code': 'x'})
        user = new_test_user(self.env, login='upsert_user', groups='base.group_user')
        Partial = Partial.with_user(user)

        # NULL codes are outside of the index
        records = Partial._upsert([{'value': 1}, {'value': 2}], key=Partial._code_unique)
        self.assertEqual(len(records | records[0]), 2)

        # new records are created with the access of the user...
        records = Partial._upsert([{'code': 'y'}], key=Partial._code_unique)
        self.assertEqual(records.code, 'y')
        # ... and existing ones written with it: the user cannot write
        with self.assertRaisesRegex(AccessError, "not allowed to modify"):
            Partial._upsert([{'code': 'x', 'value': 1}], key=Partial._code_unique)
        self.assertEqual(existing.value, 0)

    def test_return_created(self):
        existing = self.Upsert.create({'name': 'a', 'moment': '2026-01-01 08:00:00'})
        records, created = self.Upsert._upsert([
            {'name': 'b', 'moment': '2026-01-01 08:00:00'},
            {'name': 'a', 'moment': '2026-01-01 09:00:00'},
            {'name': 'b', 'moment': '2026-01-01 09:00:00'},
        ], return_created=True)
        self.assertEqual(records[1], existing)
        self.assertEqual(records[0], records[2])
        self.assertEqual(created, records[0])

        records, created = self.Upsert._upsert([], return_created=True)
        self.assertFalse(records)
        self.assertFalse(created)

    def test_constraint_key(self):
        Model = self.env['test_orm.upsert.constraint']
        existing = Model.create({'code': 'a'})
        records, created = Model._upsert(
            [{'code': 'a', 'value': 1}, {'code': 'b', 'value': 2}],
            key=Model._code_unique,
            return_created=True,
        )
        self.assertEqual(records[0], existing)
        self.assertEqual(created, records[1])
        self.assertEqual(records.mapped('value'), [1, 2])

        check = models.Constraint("CHECK(value > 0)")
        check.name = 'upsert_check'
        with self.assertRaisesRegex(ValueError, "Cannot determine the fields of unique key 'upsert_check'"):
            check.key  # noqa: B018

    def test_nulls_not_distinct(self):
        Model = self.env['test_orm.upsert.constraint']
        existing = Model.create({'code': 'a', 'value': 3})
        # NULL labels are equal in the index
        records = Model._upsert([{'code': 'b', 'value': 3}], key=Model._label_value_unique, update=False)
        self.assertEqual(records, existing)
        self.assertEqual(existing.code, 'a')

    def test_concurrent_creation_on_constraint(self):
        self.env.execute_query(SQL("SELECT 1"))  # the snapshot of this transaction exists by now
        with sql_db.db_connect(self.env.cr.dbname).cursor() as other:
            other.execute(SQL("INSERT INTO test_orm_upsert_constraint (code) VALUES ('race')"))
            other.commit()

        def delete_elsewhere():
            with sql_db.db_connect(self.env.cr.dbname).cursor() as other:
                other.execute(SQL("DELETE FROM test_orm_upsert_constraint WHERE code = 'race'"))
                other.commit()

        self.addCleanup(delete_elsewhere)
        Model = self.env['test_orm.upsert.constraint']
        with (
            self.assertNoLogs('odoo.sql_db', 'ERROR'),
            self.assertRaisesRegex(ConcurrencyError, "concurrent transaction created a test_orm.upsert.constraint record"),
            self.env.cr.savepoint(),
        ):
            Model._upsert([{'code': 'race'}], key=Model._code_unique)

    def test_concurrent_creation(self):
        self.env.execute_query(SQL("SELECT 1"))  # the snapshot of this transaction exists by now
        with sql_db.db_connect(self.env.cr.dbname).cursor() as other:
            api.Environment(other, SUPERUSER_ID, {}).execute_query(SQL(
                "INSERT INTO test_orm_upsert (name, day, company_id, state, active) VALUES ('race', '2026-01-01', %s, 'draft', TRUE)",
                self.env.company.id,
            ))
            other.commit()
        self.addCleanup(self.delete_elsewhere)

        with (
            self.assertNoLogs('odoo.sql_db', 'ERROR'),
            self.assertRaisesRegex(ConcurrencyError, "concurrent transaction created a test_orm.upsert record"),
            self.env.cr.savepoint(),
        ):
            self.Upsert._upsert([{'name': 'race', 'moment': '2026-01-01 08:00:00'}])

    def delete_elsewhere(self):
        with sql_db.db_connect(self.env.cr.dbname).cursor() as other:
            api.Environment(other, SUPERUSER_ID, {}).execute_query(SQL("DELETE FROM test_orm_upsert WHERE name = 'race'"))
            other.commit()

    def test_invalid_key(self):
        index = models.UniqueIndex("(lower(name))", merge=True)
        index.name = 'lower_name'
        with self.assertRaisesRegex(ValueError, "Cannot determine the fields of unique key 'lower_name'"):
            index.key

        partial = self.env['test_orm.upsert.partial']
        with self.assertRaisesRegex(ValueError, "has no unique index to merge on"):
            partial._upsert([{'code': 'x'}])
        with self.assertRaisesRegex(ValueError, "Unique key '.*' does not belong to model 'test_orm.upsert.partial'"):
            partial._upsert([{'code': 'x'}], key=self.Upsert._name_day_company_unique)

    def test_load(self):
        fields = ['name', 'moment', 'value']
        result = self.Upsert.load(fields, [['a', '2026-01-01 08:00:00', '1'], ['b', '2026-01-01 08:00:00', '1']])
        self.assertFalse(result['messages'])
        first_ids = result['ids']

        # loading again updates by key instead of failing on the index
        result = self.Upsert.load(fields, [['a', '2026-01-01 09:00:00', '2'], ['b', '2026-01-01 09:00:00', '3']])
        self.assertFalse(result['messages'])
        self.assertEqual(result['ids'], first_ids)
        self.assertEqual(self.Upsert.browse(first_ids).mapped('value'), [2, 3])

    def test_load_records_update_without_xmlid(self):
        existing = self.Upsert.create({'name': 'a', 'moment': '2026-01-01 08:00:00'})
        records = self.Upsert._load_records([{'values': {'name': 'a', 'moment': '2026-01-01 09:00:00', 'value': 1}}], update=True)
        self.assertEqual(records, existing)
        self.assertEqual(existing.value, 1)

        # without a merge index, the record cannot be identified
        with self.assertRaisesRegex(ValidationError, "Cannot update a record without specifying its id or xml_id"):
            self.env['test_orm.upsert.partial']._load_records([{'values': {'code': 'a'}}], update=True)


@tagged('at_install', '-post_install')
class TestExpectedUniqueViolation(TransactionCase):
    """ A unique violation expected by its caller is not logged by ``odoo.sql_db``. """

    def setUp(self):
        super().setUp()
        self.Partial = self.env['test_orm.upsert.partial']
        self.index_name = self.Partial._code_unique.full_name(self.Partial)
        self.Partial.create({'code': 'taken'})

    def test_expected_violation_is_not_logged(self):
        for names in [(), (self.index_name,)]:
            with (
                self.subTest(names=names),
                self.assertNoLogs('odoo.sql_db', 'ERROR'),
                self.assertRaisesRegex(UniqueViolation, 'test_orm_upsert_partial_code_unique'),
                self.env.cr.savepoint(),
                sql_db.expected_unique_violation(*names),
            ):
                self.Partial.create({'code': 'taken'})

    def test_other_violation_is_logged(self):
        with sql_db.expected_unique_violation(self.index_name):
            pass
        with (
            self.assertLogs('odoo.sql_db', 'ERROR'),
            self.assertRaisesRegex(UniqueViolation, 'test_orm_upsert_partial_code_unique'),
            self.env.cr.savepoint(),
        ):
            self.Partial.create({'code': 'taken'})

        with (
            self.assertLogs('odoo.sql_db', 'ERROR'),
            self.assertRaisesRegex(UniqueViolation, 'test_orm_upsert_partial_code_unique'),
            self.env.cr.savepoint(),
            sql_db.expected_unique_violation('test_orm_upsert_other_index'),
        ):
            self.Partial.create({'code': 'taken'})

    def test_other_failed_query_is_logged(self):
        with (
            self.assertLogs('odoo.sql_db', 'ERROR'),
            self.assertRaisesRegex(UndefinedColumn, 'no_such_column'),
            self.env.cr.savepoint(),
            sql_db.expected_unique_violation(),
        ):
            self.env.execute_query(SQL("SELECT no_such_column FROM test_orm_upsert_partial"))
