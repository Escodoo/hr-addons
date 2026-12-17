# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class Consent(models.Model):
    _name = "hr_behavioral_assessment.consent"
    _description = "Consent Term"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    content = fields.Html(
        translate=True,
        help="Shown as a popup when the respondent opens a questionary that uses "
        "this term.",
    )
    blocking = fields.Boolean(
        default=True,
        help="Checked: the respondent cannot answer before accepting the term. "
        "Unchecked: the popup can be closed and the questionary can be answered.",
    )
    active = fields.Boolean(default=True)
    questionary_ids = fields.One2many(
        "hr_behavioral_assessment.questionary",
        "consent_id",
        string="Questionaries",
    )
