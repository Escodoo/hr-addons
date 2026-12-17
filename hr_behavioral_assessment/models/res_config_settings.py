# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    minimum_group_responses = fields.Integer(
        related="company_id.minimum_group_responses",
        readonly=False,
    )
