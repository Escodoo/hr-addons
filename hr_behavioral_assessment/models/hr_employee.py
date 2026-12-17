# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models

# Group results are hidden below the company minimum (default 3), so that nobody
# can be identified from an average computed over one or two people.
GROUP_TYPES = ("peers", "upward")
MANAGER_GROUP = "hr_behavioral_assessment.group_hr_behavioral_assessment_manager"


def min_group_responses(env, company=None):
    """Minimum responses to show a group average, by the evaluated company."""
    company = company or env.company
    return max(company.minimum_group_responses or 1, 1)


def sees_all_results(env):
    """Managers (HR) see every result; everybody else only released ones."""
    return env.user.has_group(MANAGER_GROUP)


def results_visible(assessment, sees_all):
    return sees_all or assessment.results_released


def released_domain(sees_all):
    if sees_all:
        return []
    return [("results_released", "=", True)]


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    behavioral_assessment_ids = fields.One2many(
        "hr_behavioral_assessment.assessment",
        "employee_id",
        string="Behavioral Assessments",
        help="Assessments made about this employee.",
    )
    behavioral_direct_assessment_ids = fields.Many2many(
        "hr_behavioral_assessment.assessment",
        compute="_compute_behavioral_direct_assessments",
        string="Self and Manager Assessments",
        help="Assessments whose respondent is shown by name: self-assessment and "
        "the manager's evaluation.",
    )

    def action_view_assessments(self):
        """Drill down: the assessments about this employee."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Assessments of %(name)s", name=self.name),
            "res_model": "hr_behavioral_assessment.assessment",
            "view_mode": "list,form",
            "domain": [("employee_id", "=", self.id)],
            "context": {"default_employee_id": self.id},
        }

    @api.depends("behavioral_assessment_ids")
    def _compute_behavioral_direct_assessments(self):
        sees_all = sees_all_results(self.env)
        for employee in self:
            direct = employee.sudo().behavioral_assessment_ids.filtered(
                lambda a: a.evaluation_type not in GROUP_TYPES
                and results_visible(a, sees_all)
            )
            # Other people's own assessments are never listed on this record.
            if not sees_all and employee.user_id != self.env.user:
                direct = direct.browse()
            employee.behavioral_direct_assessment_ids = direct
