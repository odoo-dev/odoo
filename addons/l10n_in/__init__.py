# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tools import file_open

from . import models
from . import demo
from . import wizard

def init_settings(env):
    # Activate cash rounding by default for all companies as soon as the module is installed.
    group_user = env.ref('base.group_user').sudo()
    group_user._apply_group(env.ref('account.group_cash_rounding'))

HSN_CODE_CSV_PATH = 'l10n_in/data/l10n_in.hsn.code.csv'


def _load_hsn_codes(env):
    """Load the GST HSN/SAC master with COPY: creating the ~22k records through the ORM
    would take far longer. Each code gets a noupdate xmlid, so that module updates
    neither delete nor overwrite the codes.
    """
    with file_open(HSN_CODE_CSV_PATH, 'rb') as csv_file:
        env.cr.copy_expert(
            "COPY l10n_in_hsn_code (code, name, active) FROM STDIN WITH (FORMAT csv, HEADER true)",
            csv_file,
        )
    env.cr.execute("""
        INSERT INTO ir_model_data (name, res_id, module, model, noupdate)
             SELECT 'hsn_code_' || code, id, 'l10n_in', 'l10n_in.hsn.code', TRUE
               FROM l10n_in_hsn_code
    """)


def _insert_missing_hsn_codes(cr):
    """Insert the codes of the CSV that are missing from the master, with their xmlid.

    The CSV is only loaded on install: upgrades (e.g. after a refresh of the CSV) call
    this from a migration script. Existing codes are left untouched; deleted codes are
    inserted again.
    """
    cr.execute("""
        CREATE UNLOGGED TABLE _upgrade_l10n_in_hsn_code (
            code varchar,
            name varchar,
            active boolean
        )
    """)
    with file_open(HSN_CODE_CSV_PATH, 'rb') as csv_file:
        cr.copy_expert(
            "COPY _upgrade_l10n_in_hsn_code (code, name, active) FROM STDIN WITH (FORMAT csv, HEADER true)",
            csv_file,
        )
    cr.execute("""
        WITH inserted AS (
            INSERT INTO l10n_in_hsn_code (code, name, active)
                 SELECT code, name, active
                   FROM _upgrade_l10n_in_hsn_code upgrade_code
                  WHERE NOT EXISTS (
                            SELECT 1
                              FROM l10n_in_hsn_code hsn_code
                             WHERE hsn_code.code = upgrade_code.code
                        )
              RETURNING code, id
        )
        INSERT INTO ir_model_data (name, res_id, module, model, noupdate)
             SELECT 'hsn_code_' || code, id, 'l10n_in', 'l10n_in.hsn.code', TRUE
               FROM inserted
    """)
    cr.execute("DROP TABLE _upgrade_l10n_in_hsn_code")


def post_init(env):
    init_settings(env)
    _load_hsn_codes(env)


def uninstall_hook(env):
    env.cr.execute("DELETE FROM l10n_in_hsn_code")
    env.cr.execute("DELETE FROM ir_model_data WHERE model = 'l10n_in.hsn.code'")
