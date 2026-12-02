# Part of Odoo. See LICENSE file for full copyright and licensing details.
import re
from collections import defaultdict

from odoo import api, fields, models
from odoo.tools import SQL, _
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    _name = 'res.partner'
    _inherit = ['res.partner', 'pos.load.mixin']

    pos_order_count = fields.Integer(
        compute='_compute_pos_order',
        help="The number of point of sales orders related to this customer",
        groups="point_of_sale.group_pos_user",
    )
    pos_order_ids = fields.One2many('pos.order', 'partner_id', readonly=True)
    invoice_emails = fields.Char(compute='_compute_invoice_emails', readonly=True)
    fiscal_position_id = fields.Many2one(
        'account.fiscal.position',
        string='Automatic Fiscal Position',
        compute='_compute_fiscal_position_id',
        help="Fiscal positions are used to adapt taxes and accounts for particular "
             "customers or sales orders/invoices. The default value comes from the customer.",
    )

    def _compute_application_statistics_hook(self):
        data_list = super()._compute_application_statistics_hook()
        if not self.env.user.has_group('point_of_sale.group_pos_user'):
            return data_list
        for partner in self.filtered('pos_order_count'):
            stat_info = {'icon': 'shopping_bag', 'value': partner.pos_order_count, 'label': _('Shopping cart')}
            data_list[partner.id].append(stat_info)
        return data_list

    @api.constrains('barcode')
    def _check_barcode_prefix(self):
        for partner in self:
            if partner.barcode and not partner.barcode.startswith("042"):
                self.env.user._bus_send("simple_notification", {
                    'message': _("Barcode must start with 042")
            })

    @api.model
    def _load_pos_data_domain(self, data):
        # Collect partner IDs from loaded orders
        loaded_order_partner_ids = set(data.get('pos.order', self.env['pos.order']).partner_id.ids)

        # Extract partner IDs from the tuples returned by get_limited_partners_loading
        limited_partner_ids = {partner[0] for partner in data['pos.config'].get_limited_partners_loading()}

        limited_partner_ids.add(self.env.user.partner_id.id)  # Ensure current user is included
        partner_ids = limited_partner_ids.union(loaded_order_partner_ids)
        return [('id', 'in', list(partner_ids))]

    @api.model
    def _load_pos_metadata(self, data, search_params={}):
        if search_params.get('offset') and not search_params.get('domain'):
            # Load the next partners of the ones loaded at startup (see `_load_pos_data_domain`)
            config = data['pos.config']['records']
            partner_ids = [partner[0] for partner in config.get_limited_partners_loading(search_params['offset'])]
            search_params = {'domain': [('id', 'in', partner_ids)]}
        return super()._load_pos_metadata(data, search_params)

    def _compute_fiscal_position_id(self):
        company = self.env.company
        FiscalPosition = self.env['account.fiscal.position'].with_company(company)
        fallback_fp = self._fields['property_account_position_id'].get_company_dependent_fallback(self)
        self.fiscal_position_id = fallback_fp or False

        auto_detect_ids = []
        if saved_ids := self.ids:
            self.flush_recordset(['property_account_position_id', 'country_id'])
            company_key = str(company.id)
            if fallback_fp:
                rows = self.env.execute_query(SQL(
                    """
                    SELECT id, (property_account_position_id ->> %s)::int, NULL::int
                      FROM res_partner
                     WHERE id = ANY(%s)
                       AND (property_account_position_id ->> %s) IS NOT NULL
                    """,
                    company_key, saved_ids, company_key,
                ))
            else:
                rows = self.env.execute_query(SQL(
                    """
                    SELECT id, (property_account_position_id ->> %s)::int, country_id
                      FROM res_partner
                     WHERE id = ANY(%s)
                       AND ((property_account_position_id ->> %s) IS NOT NULL OR country_id IS NOT NULL)
                    """,
                    company_key, saved_ids, company_key,
                ))
            fp_to_partner_ids = defaultdict(list)
            for partner_id, fp_id, country_id in rows:
                if fp_id:
                    fp_to_partner_ids[fp_id].append(partner_id)
                elif country_id:
                    auto_detect_ids.append(partner_id)
            if fp_to_partner_ids:
                existing_fps = {fp.id: fp for fp in FiscalPosition.browse(list(fp_to_partner_ids)).exists()}
                for fp_id, partner_ids in fp_to_partner_ids.items():
                    if fp := existing_fps.get(fp_id):
                        self.browse(partner_ids).fiscal_position_id = fp

        for partner in self.filtered(lambda p: not p.id):
            partner.fiscal_position_id = FiscalPosition._get_fiscal_position(partner)

        if not auto_detect_ids:
            return

        partners_to_auto_detect = self.browse(auto_detect_ids)
        if type(FiscalPosition)._get_fiscal_position.__module__ == 'odoo.addons.account.models.partner':
            all_auto_apply_fpos = FiscalPosition.search(
                FiscalPosition._check_company_domain(company) + [('auto_apply', '=', True)]
            )
            if not all_auto_apply_fpos:
                partners_to_auto_detect.fiscal_position_id = False
                return
            sorted_fpos = all_auto_apply_fpos.sorted(
                key=lambda f: (-len(f.company_id.sudo().parent_ids), f.sequence)
            )
            partners_to_auto_detect.fetch(['vat', 'zip', 'state_id', 'country_id'])
            for partner in partners_to_auto_detect:
                fp = False
                validation_fns = sorted_fpos._get_fpos_validation_functions(partner)
                for fpos in sorted_fpos:
                    if all(fn(fpos) for fn in validation_fns):
                        fp = fpos
                        break
                partner.fiscal_position_id = fp
        else:
            for partner in partners_to_auto_detect:
                partner.fiscal_position_id = FiscalPosition._get_fiscal_position(partner)

    @api.model
    def _load_pos_data_fields(self, config):
        return [
            'id', 'name', 'street', 'street2', 'city', 'state_id', 'country_id', 'vat', 'lang', 'phone', 'zip', 'email',
            'barcode', 'write_date', 'property_product_pricelist', 'parent_name', 'address',
            'invoice_emails', 'fiscal_position_id', 'is_company', 'property_account_receivable_id',
            'additional_identifiers',
        ]

    @api.model
    def _load_pos_data_read(self, records, config):
        if not config:
            raise ValueError("config must be provided to read PoS data.")
        if not records:
            return []

        fields = self._load_pos_data_fields(config)
        if fields and 'write_date' not in fields:
            fields.append('write_date')
        compute_address = 'address' in fields
        read_fields = [f for f in fields if f != 'address'] if compute_address else fields
        accessible_records = records._filtered_access("read")
        read_records = accessible_records.read(read_fields, load=False)
        if compute_address and read_records:
            addr_fields = [f for f in self._formatting_address_fields() if f in read_fields and self._fields[f].type in ('char', 'text')]
            cls = type(self)
            can_fast_address = (
                cls._display_address.__module__ == 'odoo.addons.base.models.res_partner'
                and cls._prepare_display_address.__module__ == 'odoo.addons.base.models.res_partner'
                and cls._get_address_format.__module__ == 'odoo.addons.base.models.res_partner'
                and getattr(cls.country_name, 'fget', None) is not None
                and cls.country_name.fget.__module__ == 'odoo.addons.base.models.res_partner'
                and 'country_id' in read_fields
                and 'state_id' in read_fields
            )
            if can_fast_address:
                default_format = self._get_default_address_format()
                country_ids = {r['country_id'] for r in read_records if r.get('country_id')}
                countries_by_id = {
                    c.id: (c.address_format or default_format, c.code or '', c.name or '')
                    for c in self.env['res.country'].browse(list(country_ids))
                } if country_ids else {}
                allowed_keys = {'state_code', 'state_name', 'country_code', 'country_name', 'parent_name', *addr_fields}
                used_keys = set(re.findall(r'%\((\w+)\)', default_format))
                for fmt, _, _ in countries_by_id.values():
                    used_keys.update(re.findall(r'%\((\w+)\)', fmt))
                if used_keys.issubset(allowed_keys):
                    state_ids = {r['state_id'] for r in read_records if r.get('state_id')}
                    states_by_id = {
                        st.id: (st.code or '', st.name or '')
                        for st in self.env['res.country.state'].browse(list(state_ids))
                    } if state_ids else {}
                    extra_spaces_re = re.compile(r' {2,}')
                    for vals in read_records:
                        cid = vals.get('country_id')
                        sid = vals.get('state_id')
                        if cid and cid in countries_by_id:
                            address_format, country_code, country_name = countries_by_id[cid]
                        else:
                            address_format, country_code, country_name = default_format, '', ''
                        state_code, state_name = states_by_id[sid] if sid and sid in states_by_id else ('', '')
                        args = defaultdict(str, {
                            'state_code': state_code,
                            'state_name': state_name,
                            'country_code': country_code,
                            'country_name': country_name,
                            'parent_name': '',
                        })
                        for field in addr_fields:
                            args[field] = vals.get(field) or ''
                        address = extra_spaces_re.sub(' ', address_format % args)
                        vals['address'] = '\n'.join(val for line in address.splitlines() if (val := line.strip()))
                else:
                    can_fast_address = False
            if not can_fast_address:
                for record, vals in zip(accessible_records, read_records):
                    vals['address'] = record._display_address(without_name=True)
        return read_records

    def _compute_pos_order(self):
        # retrieve all children partners and prefetch 'parent_id' on them
        all_partners = self.with_context(active_test=False).search_fetch(
            [('id', 'child_of', self.ids)],
            ['parent_id'],
        )
        pos_order_data = self.env['pos.order']._read_group(
            domain=[('partner_id', 'in', all_partners.ids)],
            groupby=['partner_id'], aggregates=['__count']
        )
        self_ids = set(self._ids)

        self.pos_order_count = 0
        for partner, count in pos_order_data:
            while partner:
                if partner.id in self_ids:
                    partner.pos_order_count += count
                partner = partner.parent_id

    @api.depends('email', 'child_ids.type', 'child_ids.email')
    def _compute_invoice_emails(self):
        invoice_emails_by_parent = defaultdict(list)
        if saved_ids := self.ids:
            invoice_children = self.env['res.partner'].search_fetch(
                [('parent_id', 'in', saved_ids), ('type', '=', 'invoice'), ('email', '!=', False)],
                ['parent_id', 'email'],
            )
            for child in invoice_children:
                invoice_emails_by_parent[child.parent_id.id].append(child.email)
        self.invoice_emails = ''
        self.fetch(['email'])
        for record in self:
            if not record.id:
                emails = [record.email] if record.email else []
                emails.extend(child.email for child in record.child_ids if child.type == "invoice" and child.email)
                if emails:
                    record.invoice_emails = ', '.join(emails)
                continue
            child_emails = invoice_emails_by_parent.get(record.id)
            email = record.email
            if child_emails:
                record.invoice_emails = ', '.join([email, *child_emails] if email else child_emails)
            elif email:
                record.invoice_emails = email

    def action_view_pos_order(self):
        '''
        This function returns an action that displays the pos orders from partner.
        '''
        action = self.env['ir.actions.act_window']._for_xml_id('point_of_sale.action_pos_pos_form')
        # If the partner has any children (including grandchildren)
        action['domain'] = [('partner_id', 'child_of', self.id)]
        return action

    def open_commercial_entity(self):
        return {
            **super().open_commercial_entity(),
            **({'target': 'new'} if self.env.context.get('target') == 'new' else {}),
        }

    @api.ondelete(at_uninstall=False)
    def _unlink_if_pos_no_orders(self):
        if self.sudo().pos_order_ids:
            raise ValidationError(_('You cannot delete a customer that has point of sales orders. You can archive it instead.'))

    def action_open_partner_view(self):
        return {
            'name': _('Edit Partner') if self else _('Create Partner'),
            'target': 'new',
            'view_mode': 'form',
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'views': [(self.env.ref('point_of_sale.view_partner_form_pos_ui').id, 'form')],
        }

    def _get_current_partner(self, *, pos_order=False, **kwargs):
        """Override `portal` to get current partner from pos_order if user is not signed up."""
        if pos_order:
            return (
                (not pos_order.partner_id.is_public and pos_order.partner_id)
                or self.env["res.partner"]  # Avoid returning public user's partner
            )
        return super()._get_current_partner(pos_order=pos_order, **kwargs)
