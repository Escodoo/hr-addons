# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class Question(models.Model):
    _name = "hr_behavioral_assessment.question"
    _description = "Assessment Question"
    _rec_name = "text"
    _order = "sequence, id"

    text = fields.Text(required=True, translate=True)
    type = fields.Selection(
        [("objective", "Objective"), ("free_text", "Free Text")],
        default="objective",
        required=True,
    )
    sequence = fields.Integer(default=10)
    inverted = fields.Boolean()
    topic_id = fields.Many2one(
        "hr_behavioral_assessment.topic",
        required=True,
        ondelete="cascade",
    )
    # Stored so the questions can be grouped and compared by questionary and topic.
    questionary_id = fields.Many2one(
        related="topic_id.questionary_id", store=True, readonly=True
    )
    topic_weight = fields.Float(
        related="topic_id.weight", store=True, readonly=True, string="Topic Weight (%)"
    )
