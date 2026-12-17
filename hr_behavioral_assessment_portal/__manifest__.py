# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "HR Behavioral Assessment Portal",
    "summary": "Answer behavioral assessments on the portal, with consent terms",
    "version": "18.0.1.0.0",
    "category": "Human Resources",
    "author": "Escodoo, Dener William",
    "maintainers": ["DenerWilliam"],
    "website": "https://www.escodoo.com.br",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["hr_behavioral_assessment", "portal"],
    "data": [
        "security/ir.model.access.csv",
        "data/mail_template.xml",
        "views/consent_views.xml",
        "views/questionary_views.xml",
        "views/assessment_views.xml",
        "views/portal_templates.xml",
        "views/menus.xml",
    ],
    "installable": True,
}
