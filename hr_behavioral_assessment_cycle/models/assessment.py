# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class Assessment(models.Model):
    _inherit = "hr_behavioral_assessment.assessment"

    cycle_id = fields.Many2one(
        "hr_behavioral_assessment.cycle",
        string="Cycle",
        ondelete="restrict",
        index=True,
    )
    cycle_release_date = fields.Date(
        related="cycle_id.release_date", store=True, string="Release Date"
    )
    adherence = fields.Float(
        compute="_compute_adherence",
        store=True,
        aggregator="avg",
        digits=(5, 1),
        string="Adherence (%)",
        help="100 when concluded, 0 when only sent. Drafts and cancelled "
        "assessments are left out. The average in a pivot is the adherence rate.",
    )

    @api.depends("state")
    def _compute_adherence(self):
        for assessment in self:
            if assessment.state in ("draft", "cancelled"):
                assessment.adherence = False
            else:
                assessment.adherence = 100.0 if assessment.state == "done" else 0.0

    @api.depends("cycle_id.state")
    def _compute_results_released(self):
        for assessment in self:
            assessment.results_released = (
                not assessment.cycle_id or assessment.cycle_id.state == "released"
            )

    def _is_open(self):
        self.ensure_one()
        return not self.cycle_id or self.cycle_id.state == "open"

    def _result_period(self):
        self.ensure_one()
        return (self.cycle_id.id, self.cycle_id.name or "")

    def _check_cycle_not_released(self):
        if any(assessment.cycle_id.state == "released" for assessment in self):
            raise UserError(
                _("The results of a released cycle can no longer be changed.")
            )

    def write(self, vals):
        self._check_cycle_not_released()
        return super().write(vals)

    def action_compute_profile(self):
        self._check_cycle_not_released()
        return super().action_compute_profile()
