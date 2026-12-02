import time
import uuid

from odoo import fields, models
from odoo.exceptions import LockError
from odoo.http import request

# Time (in seconds) between reading and writing the stock.
# It gives you time to click on the button in a second browser tab.
BREW_DURATION = 5


class Potion(models.Model):
    _inherit = 'witcher.potion'

    stock = fields.Integer(default=0)
    brew_attempt_ids = fields.One2many('witcher.brew.attempt', 'potion_id', string='Brew attempts')

    def action_brew_optimistic(self):
        """Add 1 to the stock, without any lock.

        If another request changed the same row in the meantime, PostgreSQL
        raises a serialization error. Odoo then rolls back and calls this
        method again (see odoo/http/retrying.py).
        """
        self.ensure_one()
        self._brew('optimistic')

    def action_brew_lock(self):
        """Add 1 to the stock, after taking a lock on the row.

        If another request already holds the lock, we stop right away
        with an error message instead of waiting.
        """
        self.ensure_one()
        self._brew('lock')

    def action_reset_stock(self):
        """Set the stock back to 0 and clear the journal."""
        self.stock = 0
        self.brew_attempt_ids.unlink()

    def _brew(self, mode):
        """Read the stock, wait a bit, then write stock + 1.

        Each try is written in the journal (witcher.brew.attempt).
        """
        Attempt = self.env['witcher.brew.attempt']
        request_ref, try_number = self._get_request_try()

        if mode == 'lock':
            try:
                # SELECT ... FOR NO KEY UPDATE SKIP LOCKED
                # allow_referencing=True lets the journal rows point to this
                # potion while it is locked (else the journal insert waits).
                self.lock_for_update(allow_referencing=True)
            except LockError:
                Attempt._log({
                    'potion_id': self.id, 'request_ref': request_ref,
                    'try_number': try_number, 'mode': mode,
                    'state': 'lock_refused',
                })
                raise

        stock_read = self.stock  # the first SQL read fixes what we "see"
        attempt_id = Attempt._log({
            'potion_id': self.id, 'request_ref': request_ref,
            'try_number': try_number, 'mode': mode,
            'stock_read': stock_read, 'stock_written': stock_read + 1,
        })
        # Update the journal once we know how this transaction ends
        self.env.cr.postcommit.add(lambda: Attempt._set_state(attempt_id, 'committed'))
        self.env.cr.postrollback.add(lambda: Attempt._set_state(attempt_id, 'rolled_back'))

        time.sleep(BREW_DURATION)

        self.stock = stock_read + 1
        # Send the UPDATE now: this is where the serialization error happens
        self.env.flush_all()

    def _get_request_try(self):
        """Return a short id of the current HTTP request and the try number.

        The request object stays the same when Odoo retries, so we can count
        the tries on it.
        """
        if not request:
            return 'no-request', 1
        httprequest = request.httprequest
        if not hasattr(httprequest, '_witcher_ref'):
            httprequest._witcher_ref = uuid.uuid4().hex[:6].upper()
            httprequest._witcher_try = 0
        httprequest._witcher_try += 1
        return httprequest._witcher_ref, httprequest._witcher_try
