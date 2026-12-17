# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    minimum_group_responses = fields.Integer(
        default=3,
        help="Team and peer averages are shown only with at least this many "
        "responses. Lower it to show averages with fewer people (less anonymity).",
    )
