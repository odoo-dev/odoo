from odoo import api, fields, models


class BrewAttempt(models.Model):
    """Journal of every try made by a "Brew" button.

    The rows are written with their own cursor, so they are kept even when
    the main transaction of the request is rolled back by the ORM.
    """
    _name = 'witcher.brew.attempt'
    _description = 'Brew attempt (concurrency journal)'
    _order = 'id desc'

    potion_id = fields.Many2one('witcher.potion', required=True, ondelete='cascade')
    request_ref = fields.Char(string='Request', help="Same value = same HTTP request (retried).")
    try_number = fields.Integer(string='Try n°')
    mode = fields.Selection([
        ('optimistic', 'Optimistic (retry)'),
        ('lock', 'Pessimistic (lock)'),
    ])
    stock_read = fields.Integer(help="Stock value seen by this transaction.")
    stock_written = fields.Integer(help="Stock value this transaction tried to save.")
    state = fields.Selection([
        ('running', 'Running'),
        ('committed', 'Committed'),
        ('rolled_back', 'Rolled back (will retry)'),
        ('lock_refused', 'Lock refused'),
    ], default='running')

    @api.model
    def _log(self, vals):
        """Create a journal row in a separate transaction and return its id."""
        with self.env.registry.cursor() as cr:
            return self.env(cr=cr, su=True)[self._name].create(vals).id

    @api.model
    def _set_state(self, attempt_id, state):
        """Update the state of a journal row in a separate transaction."""
        with self.env.registry.cursor() as cr:
            self.env(cr=cr, su=True)[self._name].browse(attempt_id).state = state
