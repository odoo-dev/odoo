from odoo.addons.point_of_sale.tests.common import PosHttpCommon


class TestMollieCommon(PosHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        payment_provider = cls.env["payment.provider"].create({"name": "Mollie Test", "code": "mollie", "mollie_api_key": "mockApiKey"})
        cls.pos_config_usd.write({
            "payment_method_ids": [
                (0, 0, {
                    "name": "Mollie",
                    "type": "bank",
                    "payment_provider": "mollie",
                    "mollie_terminal_id": "MOLLIE123",
                    "mollie_payment_provider_id": payment_provider.id,
                    "payment_method_type": "terminal",
                    "journal_id": cls.bank_journal.id,
                }),
            ],
        })
        cls.mollie_payment_method = cls.pos_config_usd.payment_method_ids.filtered(lambda pm: pm.payment_provider == "mollie")

        cls.pos_config_usd.with_user(cls.pos_user).open_ui()
        cls.pos_session = cls.pos_config_usd.current_session_id
        cls.mollie_payment_method = cls.mollie_payment_method.with_user(cls.pos_user)

    def _mollie_payment(self, status="open", **metadata):
        return {
            "id": "tr_test",
            "status": status,
            "metadata": {
                "payment_uuid": "uuid",
                "payment_method_id": self.mollie_payment_method.id,
                "pos_session_id": self.pos_session.id,
                **metadata,
            },
        }
