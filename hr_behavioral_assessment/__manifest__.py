# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "HR Behavioral Assessment",
    "summary": "Generic engine to build and apply behavioral assessments for employees",
    "version": "18.0.1.0.0",
    "category": "Human Resources",
    "author": "Escodoo, Dener William",
    "maintainers": ["DenerWilliam"],
    "website": "https://www.escodoo.com.br",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["hr", "mail"],
    "data": [
        "security/hr_behavioral_assessment_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence.xml",
        "views/scale_views.xml",
        "views/questionary_views.xml",
        "views/question_views.xml",
        "views/assessment_views.xml",
        "views/profile_views.xml",
        "views/res_config_settings_views.xml",
        "views/employee_views.xml",
        "views/menus.xml",
    ],
    "demo": [
        "demo/hr_behavioral_assessment_demo.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
}
