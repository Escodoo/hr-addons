# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "HR Behavioral Assessment Cycle",
    "summary": "Evaluation cycles for behavioral assessments",
    "version": "18.0.1.0.0",
    "category": "Human Resources",
    "author": "Escodoo, Dener William",
    "maintainers": ["DenerWilliam"],
    "website": "https://www.escodoo.com.br",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["hr_behavioral_assessment"],
    "data": [
        "security/ir.model.access.csv",
        "security/hr_behavioral_assessment_cycle_security.xml",
        "views/cycle_views.xml",
        "views/assessment_views.xml",
        "views/questionary_views.xml",
        "views/employee_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "hr_behavioral_assessment_cycle/static/src/scss/cycle_list.scss",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
}
