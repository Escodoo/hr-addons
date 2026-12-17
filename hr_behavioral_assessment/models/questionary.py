# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class Questionary(models.Model):
    _name = "hr_behavioral_assessment.questionary"
    _description = "Behavioral Assessment Questionary"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    code = fields.Char()
    type = fields.Selection(
        [("generic", "Generic")],
        default="generic",
        required=True,
    )
    description = fields.Html(translate=True)
    active = fields.Boolean(default=True)
    scale_id = fields.Many2one("hr_behavioral_assessment.scale", string="Scale")
    topic_ids = fields.One2many(
        "hr_behavioral_assessment.topic", "questionary_id", string="Topics"
    )
    job_ids = fields.Many2many(
        "hr.job",
        string="Respondent Jobs",
        help="Only employees holding one of these jobs can answer this "
        "questionary. Leave empty to allow any job.",
    )

    def _is_allowed_respondent(self, employee):
        self.ensure_one()
        return not self.job_ids or employee.job_id in self.job_ids
