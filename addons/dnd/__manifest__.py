# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Dungeons & Dragons',
    'version': '1.0',
    'category': 'Productivity/Dungeons & Dragons',
    'sequence': 300,
    'summary': 'Manage your D&D party from your phone',
    'description': """
A mobile companion app for Dungeons & Dragons, available at /dnd.

* Players follow their inventory, coins and hit points.
* The game master creates players and hands out (or takes away) items.
""",
    'depends': ['web', 'web_tour'],
    'data': [
        'security/dnd_security.xml',
        'security/ir.access.csv',
        'views/dnd_player_views.xml',
        'views/dnd_item_views.xml',
        'views/dnd_templates.xml',
        'views/dnd_menus.xml',
    ],
    'demo': [
        'data/dnd_demo.xml',
    ],
    'assets': {
        'dnd.assets_app': [
            ('include', 'web._assets_helpers'),
            ('include', 'web._assets_backend_helpers'),
            'web/static/src/scss/pre_variables.scss',
            'web/static/lib/bootstrap/scss/_variables.scss',
            'web/static/lib/bootstrap/scss/_maps.scss',
            ('include', 'web._assets_bootstrap_backend'),
            ('include', 'web.icons_fonts'),
            ('include', 'web._assets_core'),
            ('remove', 'web/static/src/core/debug/**/*'),
            'dnd/static/src/app/**/*',
        ],
        # Tour engine, only loaded on /dnd when running tours.
        'dnd.assets_tests': [
            ('include', 'web_tour.assets'),
        ],
        'web.assets_tests': [
            'dnd/static/tests/tours/**/*',
        ],
    },
    'application': True,
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
