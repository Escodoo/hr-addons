# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class Scale(models.Model):
    _name = "hr_behavioral_assessment.scale"
    _description = "Answer Scale"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    min_value = fields.Integer(default=1, required=True)
    max_value = fields.Integer(default=4, required=True)
    min_label = fields.Char(translate=True)
    max_label = fields.Char(translate=True)

    @api.constrains("min_value", "max_value")
    def _check_min_max(self):
        for scale in self:
            if scale.max_value <= scale.min_value:
                raise ValidationError(
                    _("Maximum value must be greater than minimum value.")
                )
