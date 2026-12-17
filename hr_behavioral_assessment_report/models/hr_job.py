# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, fields, models

from odoo.addons.hr_behavioral_assessment.models.hr_employee import (
    min_group_responses,
    released_domain,
    sees_all_results,
)


class HrJob(models.Model):
    _inherit = "hr.job"

    behavioral_count = fields.Integer(
        compute="_compute_behavioral_stats",
        string="Assessments",
        help="Concluded assessments of the employees holding this job.",
    )
    behavioral_enough = fields.Boolean(compute="_compute_behavioral_stats")
    behavioral_average = fields.Float(
        compute="_compute_behavioral_stats",
        digits=(16, 2),
        string="Average Score",
        help="Average overall score of the concluded assessments of this job. "
        "Hidden below the minimum number of assessments.",
    )

    def action_view_employees(self):
        """Drill down: the employees holding this job, with their scores."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Employees: %(name)s", name=self.name),
            "res_model": "hr.employee",
            "view_mode": "list",
            "views": [
                (
                    self.env.ref(
                        "hr_behavioral_assessment_report.hr_employee_view_list_behavioral_score"
                    ).id,
                    "list",
                )
            ],
            "domain": [("job_id", "=", self.id)],
        }

    def _compute_behavioral_stats(self):
        sees_all = sees_all_results(self.env)
        assessments = (
            self.env["hr_behavioral_assessment.assessment"]
            .sudo()
            .search(
                [
                    ("employee_id.job_id", "in", self.ids),
                    ("state", "=", "done"),
                    ("profile_id", "!=", False),
                ]
                + released_domain(sees_all)
            )
        )
        by_job = {}
        for assessment in assessments:
            by_job.setdefault(assessment.employee_id.job_id.id, []).append(
                assessment.overall_score
            )
        for job in self:
            scores = by_job.get(job.id, [])
            job.behavioral_count = len(scores)
            job.behavioral_enough = len(scores) >= min_group_responses(
                self.env, job.company_id
            )
            job.behavioral_average = (
                sum(scores) / len(scores) if job.behavioral_enough else 0.0
            )
