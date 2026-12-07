from odoo import api
from odoo.modules.registry import Registry
from odoo.tests import standalone


@standalone('all_l10n')
def test_all_l10n(env):
    """ This test will install all the l10n_* modules.
    As the module install is not yet fully transactional, the modules will
    remain installed after the test.
    """
    # Install the requirements
    l10n_mods = env['ir.module.module'].search([
        '|',
        ('name', '=like', 'l10n_%'),
        ('name', '=like', 'test_l10n_%'),
        ('state', '=', 'uninstalled'),
    ])
    l10n_mods.button_immediate_install()
    # the l10n test builds restore this database, generate their assets once here
    with Registry(env.cr.dbname).cursor() as cr:
        api.Environment(cr, api.SUPERUSER_ID, {})['ir.qweb']._pregenerate_assets_bundles()
