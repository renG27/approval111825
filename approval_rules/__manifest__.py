{
    'name': 'Purchase Approval Rules',
    'version': '16.0.2.0.0',
    'category': 'Purchases',
    'summary': 'Adds multi-level approval rules for Purchase Orders.',
    'author': 'DPS-2025',
    'website': '',
    'depends': ['purchase','account'],
    'data': [
        'security/approval_security.xml',
        'security/ir.model.access.csv',
        'views/approval_rule_views.xml',
        'views/purchase_order_views.xml',

        'views/bill_approval_rule_views.xml',
        'views/account_move_views.xml',
        'views/res_users_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}