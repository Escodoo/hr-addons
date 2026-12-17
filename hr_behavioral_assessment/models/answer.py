# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _ensure_open(assessments):
    for assessment in assessments:
        if not assessment._is_open():
            raise UserError(
                assessments.env._(
                    "Answers can no longer be changed for this assessment."
                )
            )


class Answer(models.Model):
    _name = "hr_behavioral_assessment.answer"
    _description = "Assessment Answer"
    _order = "id"

    assessment_id = fields.Many2one(
        "hr_behavioral_assessment.assessment",
        required=True,
        ondelete="cascade",
    )
    question_id = fields.Many2one(
        "hr_behavioral_assessment.question",
        required=True,
        ondelete="cascade",
    )
    value = fields.Integer()
    value_text = fields.Text(string="Text Answer")

    _sql_constraints = [
        (
            "assessment_question_unique",
            "unique(assessment_id, question_id)",
            "A question can be answered only once in each assessment.",
        ),
    ]

    @api.constrains("value", "question_id")
    def _check_value_in_scale(self):
        for answer in self:
            scale = answer.assessment_id.questionary_id.scale_id
            if answer.question_id.type != "objective" or not scale:
                continue
            if not scale.min_value <= answer.value <= scale.max_value:
                raise ValidationError(
                    _(
                        "The answer must be between %(min)s and %(max)s.",
                        min=scale.min_value,
                        max=scale.max_value,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        _ensure_open(
            self.env["hr_behavioral_assessment.assessment"].browse(
                [
                    vals["assessment_id"]
                    for vals in vals_list
                    if vals.get("assessment_id")
                ]
            )
        )
        return super().create(vals_list)

    def write(self, vals):
        _ensure_open(self.assessment_id)
        return super().write(vals)
