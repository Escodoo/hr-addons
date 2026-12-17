# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class Questionary(models.Model):
    _inherit = "hr_behavioral_assessment.questionary"

    consent_id = fields.Many2one(
        "hr_behavioral_assessment.consent",
        string="Consent Term",
        ondelete="restrict",
        help="Popup shown when the respondent opens this questionary. "
        "Leave empty when no consent is needed.",
    )
