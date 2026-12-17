# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models, _
from odoo.addons.base.models.res_partner import _tz_get
from odoo.modules.db import country_timezones as _country_timezones


class ResCompany(models.Model):
    _inherit = 'res.company'

    resource_calendar_ids = fields.One2many(
        'resource.calendar', 'company_id', 'Working Hours')
    resource_calendar_id = fields.Many2one(
        'resource.calendar', 'Default Working Hours', ondelete='restrict')
    tz = fields.Selection(
        _tz_get, string='Timezone',
        compute='_compute_tz', store=True, readonly=False)
    tz_outside_country = fields.Boolean(compute='_compute_tz_outside_country')

    @api.depends('country_id')
    def _compute_tz(self):
        country_tz = _country_timezones()
        for company in self:
            company.tz = self.env.context.get('tz') or self.env.user.tz or 'UTC'
            if company.country_id:
                country_timezones = country_tz.get(company.country_id.code, [])
                if len(country_timezones) == 1:
                    company.tz = country_timezones[0]

    @api.depends('tz', 'country_id')
    def _compute_tz_outside_country(self):
        country_tz = _country_timezones()
        for company in self:
            country_timezones = country_tz.get(company.country_id.code, [])
            company.tz_outside_country = bool(company.tz and country_timezones) and company.tz not in country_timezones

    @api.model
    def _init_data_resource_calendar(self):
        self.search([('resource_calendar_id', '=', False)])._create_resource_calendar()

    def _create_resource_calendar(self):
        """ Create a default working schedule for each company of ``self`` and set it as
        their ``resource_calendar_id``. """
        vals_list = [
            company._prepare_resource_calendar_values()
            for company in self
        ]
        resource_calendars = self.env['resource.calendar'].create(vals_list)
        for company, calendar in zip(self, resource_calendars):
            company.resource_calendar_id = calendar

    def _prepare_resource_calendar_values(self):
        """ Hook returning the creation values of the company's default working schedule
        (40 hours/week by default). """
        self.ensure_one()
        return {
            'name': _('40 hours/week'),
            'company_id': self.id,
        }

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies_without_calendar = companies.filtered(lambda c: not c.resource_calendar_id)
        if companies_without_calendar:
            companies_without_calendar.sudo()._create_resource_calendar()
        # calendar created from form view: no company_id set because record was still not created
        for company in companies:
            if not company.resource_calendar_id.company_id:
                company.resource_calendar_id.company_id = company.id
        return companies

    def _get_company_tz(self):
        """ Timezone of the company when it is one of its country, else of the
        user, else the one of the company anyway, else UTC.
        """
        self.ensure_one()
        if self.tz and not self.tz_outside_country:
            return self.tz
        return self.env.user.tz or self.tz or 'UTC'

    def _get_company_date(self, timestamp):
        """ Date of the company (see :meth:`_get_company_tz`) at the given UTC
        ``timestamp``, now if empty. Without company, use the active one.
        """
        company = self or self.env.company
        return fields.Date.context_today(company.with_context(tz=company._get_company_tz()), timestamp)

    def _get_company_today(self):
        """ Date of the company today. """
        return self._get_company_date(None)

    def _get_company_day_since(self, hour):
        """ Last day on which it has been ``hour`` o'clock for the company: today,
        or yesterday before that hour. For the crons that should not handle a
        day earlier, see :meth:`_get_next_company_hour`.
        """
        self.ensure_one()
        now = datetime.now(ZoneInfo(self._get_company_tz()))
        return now.date() - timedelta(days=now.hour < hour)

    def _get_next_company_hour(self, hour):
        """ Next time, in UTC, at which it is ``hour`` o'clock for one of the
        companies. A cron that triggers itself at that time runs at ``hour`` for
        each of them, and follows the changes of companies, timezones and DST.
        """
        return min(
            datetime.combine(
                company._get_company_day_since(hour) + timedelta(days=1),
                time(hour),
                ZoneInfo(company._get_company_tz()),
            ).astimezone(UTC).replace(tzinfo=None)
            for company in self
        )
