# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class ResGroups(models.Model):
    _inherit = "res.groups"

    def _register_hook(self):
        super()._register_hook()
        self._apply_evaluator_implication()

    @api.model
    def _apply_evaluator_implication(self):
        # Every internal user can answer assessments: Evaluator is implied by
        # Internal User. This is set here rather than in XML because the base
        # group record is noupdate, so an XML line would be skipped on upgrade.
        internal = self.env.ref("base.group_user", raise_if_not_found=False)
        evaluator = self.env.ref(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            raise_if_not_found=False,
        )
        if internal and evaluator and evaluator not in internal.implied_ids:
            internal.write({"implied_ids": [(4, evaluator.id)]})
