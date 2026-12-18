from odoo import models
from odoo.addons.base.models.ir_access import IN_SELECTION


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    def _get_access_groups(self, group_definitions, model_name):
        # The employees are read without access to their versions (hr.version, of _inherits): the groups reading them
        # are not only the ones reading the versions. Else the fields of the employee form restricted to the HR
        # officers stay in it for the other readers (e.g. settings administrators) and the form crashes for them.
        if model_name != 'hr.employee':
            return super()._get_access_groups(group_definitions, model_name)
        groups = self.env['res.groups'].sudo()
        for access in self.env['ir.access']._get_all_access().get(model_name, ()):
            if access.group_id and access.operation in IN_SELECTION['read']:
                groups |= groups.browse(access.group_id).all_implied_by_ids
        return group_definitions.from_ids(groups.ids)
