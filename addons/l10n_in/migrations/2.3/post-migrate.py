from odoo.addons.l10n_in import _insert_missing_hsn_codes


def migrate(cr, version):
    _insert_missing_hsn_codes(cr)
