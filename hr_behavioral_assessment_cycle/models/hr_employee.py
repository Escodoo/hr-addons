# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    behavioral_result_ids = fields.One2many(
        "hr_behavioral_assessment.result",
        "employee_id",
        string="Results",
        help="Averages by questionary and released cycle.",
    )
