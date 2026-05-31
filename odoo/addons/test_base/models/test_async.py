from odoo import api, fields, models
from odoo.fields import Domain

# events of the resources: (event, key)
RESOURCE_LOG = []


class Resource:
    def __init__(self, key):
        self.key = key

    def __enter__(self):
        RESOURCE_LOG.append(('enter', self.key))
        return self

    def __exit__(self, exc_type, exc, tb):
        RESOURCE_LOG.append(('exit', self.key, exc_type))


class TestOrmAsync(models.Model):
    _name = 'test_orm.async'
    _description = 'Test ORM Async Job'
    _order = 'sequence, id'

    name = fields.Char()
    sequence = fields.Integer()
    state = fields.Selection([
        ('todo', 'To Do'),
        ('done', 'Done'),
        ('failed', 'Failed'),
    ], default='todo', required=True)
    group = fields.Char(help="Key of the resource")
    fail = fields.Boolean(help="Raise when processed")
    keep = fields.Boolean(help="Stay queued after processing")
    on_error = fields.Selection([
        ('skip', 'Skip'),
        ('split', 'Retry split'),
        ('stop', 'Stop'),
        ('raise', 'Raise'),
        ('mark', 'Mark as failed'),
    ], default='skip', required=True)
    nested_id = fields.Many2one('test_orm.async', help="Process it while processing this record")
    process_count = fields.Integer()
    error_count = fields.Integer()
    batch_len = fields.Integer()
    last_uid = fields.Integer()
    last_context = fields.Char()

    _process_item_cron_id = 'test_base.ir_cron_test_orm_async'
    _process_item_batch_size = 2

    @api.model
    def _process_item_precondition(self):
        return Domain('state', '=', 'todo')

    def _process_item(self):
        api.process.check(self, '_process_item')
        for record in self:
            if api.process.resource(self, '_process_item', key=record.group) is None:
                api.process.resource(self, '_process_item', key=record.group, set_resource=Resource(record.group))
            record.process_count += 1
            record.batch_len = len(self)
            record.last_uid = self.env.uid
            record.last_context = ','.join(sorted(self.env.context))
            if record.nested_id:
                api.process.run_try_now(record.nested_id, '_process_item')
            if record.fail:
                raise ValueError(f"failing {record.name}")
            if not record.keep:
                record.state = 'done'

    def _process_item_error_handler(self, exception):
        for record in self:
            record.error_count += 1
        match self[0].on_error:
            case 'split':
                return api.process.RetrySplit
            case 'stop':
                return api.process.StopProcessing
            case 'raise':
                raise exception
            case 'mark':
                self.state = 'failed'
        return None

    @api.model
    def _cron_process_item(self, limit=0):
        api.process.run_cron(self, '_process_item', search_limit=limit)


class TestOrmAsyncPrecondition(models.Model):
    _inherit = 'test_orm.async'

    @api.model
    def _process_item_precondition(self):
        # override the precondition in a sub-module
        return super()._process_item_precondition() & Domain('name', '!=', 'skip')
