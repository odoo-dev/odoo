# Part of Odoo. See LICENSE file for full copyright and licensing details.

from ast import literal_eval

from odoo.tests import Form, HttpCase, tagged


@tagged('-at_install', 'post_install')
class TestOnsite(HttpCase):
    def test_onsite_employee_registration(self):
        self.env['hr.employee'].create({
            'name': 'Test Employee',
        })
        # We create this event to check that only events with employees registered are proposed in the resume line form view
        self.env['event.event'].create({
            'name': 'Test Event',
        })
        self.start_tour("/odoo", 'hr_skills_event_onsite_tour', login='admin')

    def test_onsite_event_created_from_action(self):
        """ Ensure that an onsite event created from the Onsite action is visible in its views,
        whether or not employees are registered to it. """
        onsite_action = self.env.ref('hr_skills_event.event_training_onsite_action')
        EventEvent = self.env['event.event'].with_context(literal_eval(onsite_action.context))
        with Form(EventEvent) as event_form:
            event_form.name = 'Onsite Action Event'
        event = event_form.record
        self.assertTrue(event.is_multi_slots)
        self.assertFalse(event.registration_ids, "Creating an onsite event should not register anyone")
        self.assertIn(
            event, EventEvent.search(literal_eval(onsite_action.domain)),
            "The new event should appear in the onsite views",
        )

    def test_onsite_event_created_without_employee_in_context(self):
        """ Ensure that the employee of the current user is registered when the context has none. """
        employee = self.env.user.employee_id or self.env['hr.employee'].create({
            'name': 'Onsite Employee',
            'user_id': self.env.user.id,
        })
        event = self.env['event.event'].with_context(hr_skills_event_add_employee=True).create({
            'name': 'Onsite Event',
        })
        self.assertEqual(event.registration_ids.partner_id, employee.work_contact_id)
