{
    'name': 'HR Training Request',
    'version': '18.0.1.0.0',
    'category': 'Human Resources/Employees',
    'summary': 'Request external training and route it through manager and HR approval',
    # Set explicitly: without it Odoo falls back to slurping README.md and
    # renders it as RST, which fills the log with parse errors.
    'description': 'Employees request external training. Each request is routed '
                   'through their manager and then through HR for final approval.',
    'author': 'Mohidul Islam',
    'license': 'LGPL-3',
    'depends': ['hr'],
    'data': [
        'security/training_security.xml',
        'security/ir.model.access.csv',
        'views/training_request_views.xml',
        'views/hr_employee_views.xml',
        'views/training_menus.xml',
    ],
    'demo': [
        'data/demo_data.xml',
    ],
    'application': True,
    'installable': True,
}
