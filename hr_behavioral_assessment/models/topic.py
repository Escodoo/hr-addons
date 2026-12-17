# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


class Topic(models.Model):
    _name = "hr_behavioral_assessment.topic"
    _description = "Assessment Topic"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    weight = fields.Float(
        string="Weight (%)",
        digits=(5, 2),
        default=0.0,
        help="Share of the questionary's overall score. Topics of the same "
        "questionary should add up to 100%.",
    )
    questionary_id = fields.Many2one(
        "hr_behavioral_assessment.questionary",
        string="Questionary",
        required=True,
        ondelete="cascade",
    )
    question_ids = fields.One2many(
        "hr_behavioral_assessment.question", "topic_id", string="Questions"
    )

    @api.constrains("weight", "questionary_id")
    def _check_weight(self):
        for topic in self:
            if topic.weight < 0:
                raise ValidationError(_("Topic weight cannot be negative."))
        for questionary in self.questionary_id:
            total = sum(questionary.topic_ids.mapped("weight"))
            if float_compare(total, 100.0, precision_digits=2) > 0:
                raise ValidationError(
                    _(
                        "The topic weights of a questionary cannot add up to "
                        "more than 100%."
                    )
                )
