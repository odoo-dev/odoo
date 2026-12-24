{
    "name": "POS Toledo do Brasil Scales",
    "category": "Sales/Point of Sale",
    "summary": "Connect Toledo do Brasil scales to the Point of Sale via Web Serial",
    "description": """
This module adds support for the Toledo do Brasil 8217 checkout scale and the
Prix 3 Fit counter scale connected directly to the browser via Web Serial.

These scales do not use the Mettler-Toledo 8217 protocol. They must be configured
to use the P05A protocol (8217) or the Prt3 protocol (Prix 3 Fit), at 9600 baud,
8 data bits, no parity and 1 stop bit.
""",
    "depends": ["point_of_sale"],
    "author": "Odoo S.A.",
    "license": "LGPL-3",
    "assets": {
        "web.assets_backend": [
            "pos_toledo_brasil/static/src/**/*",
        ],
        "point_of_sale._assets_pos": [
            "pos_toledo_brasil/static/src/**/*",
        ],
        "web.assets_unit_tests": [
            "pos_toledo_brasil/static/tests/**/*",
        ],
    },
}
