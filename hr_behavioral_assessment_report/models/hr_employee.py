# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models

from odoo.addons.hr_behavioral_assessment.models.hr_employee import (
    min_group_responses,
    released_domain,
    results_visible,
    sees_all_results,
)


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    behavioral_topic_score_ids = fields.Many2many(
        "hr_behavioral_assessment.profile.topic",
        compute="_compute_behavioral_stats",
        string="Scores by Topic",
        help="Topic scores of the self-assessment and the manager's evaluation, "
        "with the same visibility as the list above.",
    )
    behavioral_min_responses = fields.Integer(
        compute="_compute_behavioral_stats",
        help="Group averages are shown only with at least this many responses.",
    )
    behavioral_peer_count = fields.Integer(
        compute="_compute_behavioral_stats", string="Peer Responses"
    )
    behavioral_peer_enough = fields.Boolean(compute="_compute_behavioral_stats")
    behavioral_peer_average = fields.Float(
        compute="_compute_behavioral_stats", digits=(16, 2), string="Peer Average"
    )
    behavioral_upward_enough = fields.Boolean(compute="_compute_behavioral_stats")
    behavioral_upward_average = fields.Float(
        compute="_compute_behavioral_stats",
        digits=(16, 2),
        string="Subordinate Average",
    )

    behavioral_score_count = fields.Integer(
        compute="_compute_behavioral_score",
        string="Assessments",
        help="Concluded assessments about this employee, of any type.",
    )
    behavioral_score = fields.Float(
        compute="_compute_behavioral_score",
        digits=(16, 2),
        string="Score",
        help="Average overall score of the concluded assessments about this employee.",
    )

    behavioral_can_see_team = fields.Boolean(
        compute="_compute_behavioral_can_see_team",
        help="The Team tab is shown to the employee's own record and to the "
        "Behavioral Assessment managers.",
    )

    def _compute_behavioral_can_see_team(self):
        is_manager = self.env.user.has_group(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_manager"
        )
        for employee in self:
            employee.behavioral_can_see_team = is_manager or (
                employee.user_id == self.env.user
            )

    behavioral_team_count = fields.Integer(
        compute="_compute_behavioral_team",
        string="Scored Team Members",
        help="Direct reports with at least one concluded assessment.",
    )
    behavioral_team_enough = fields.Boolean(compute="_compute_behavioral_team")
    behavioral_team_score = fields.Float(
        compute="_compute_behavioral_team",
        digits=(16, 2),
        string="Team Score",
        help="Average score of the scored direct reports. Hidden below the "
        "minimum number of scored members.",
    )

    def action_view_team(self):
        """Drill down: the direct reports of this leader, with their scores."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Team of %(name)s", name=self.name),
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
            "domain": [("parent_id", "=", self.id)],
        }

    def _compute_behavioral_team(self):
        for leader in self:
            scored = leader.child_ids.filtered(lambda e: e.behavioral_score_count)
            count = len(scored)
            leader.behavioral_team_count = count
            leader.behavioral_team_enough = count >= min_group_responses(
                self.env, leader.company_id
            )
            leader.behavioral_team_score = (
                sum(scored.mapped("behavioral_score")) / count
                if leader.behavioral_team_enough
                else 0.0
            )

    def _compute_behavioral_score(self):
        sees_all = sees_all_results(self.env)
        assessments = (
            self.env["hr_behavioral_assessment.assessment"]
            .sudo()
            .search(
                [
                    ("employee_id", "in", self.ids),
                    ("state", "=", "done"),
                    ("profile_id", "!=", False),
                ]
                + released_domain(sees_all)
            )
        )
        by_employee = {}
        for assessment in assessments:
            by_employee.setdefault(assessment.employee_id.id, []).append(
                assessment.overall_score
            )
        for employee in self:
            scores = by_employee.get(employee.id, [])
            employee.behavioral_score_count = len(scores)
            employee.behavioral_score = sum(scores) / len(scores) if scores else 0.0

    behavioral_self_score = fields.Float(
        compute="_compute_behavioral_summary",
        digits=(16, 2),
        string="Self-assessment",
        help="Average of the concluded self-assessments of this employee.",
    )
    behavioral_manager_score = fields.Float(
        compute="_compute_behavioral_summary",
        digits=(16, 2),
        string="Manager evaluation",
        help="Average of the concluded evaluations made by the manager.",
    )

    def _compute_behavioral_summary(self):
        for employee in self:
            sudo_employee = employee.sudo()
            _count, employee.behavioral_self_score = sudo_employee._behavioral_group(
                "self"
            )
            _count, employee.behavioral_manager_score = sudo_employee._behavioral_group(
                "manager"
            )

    def _behavioral_group(self, evaluation_type):
        """Return (count, average) of the finished profiles of one evaluation type."""
        sees_all = sees_all_results(self.env)
        done = self.sudo().behavioral_assessment_ids.filtered(
            lambda a: a.evaluation_type == evaluation_type
            and a.state == "done"
            and a.profile_id
            and results_visible(a, sees_all)
        )
        average = sum(done.mapped("overall_score")) / len(done) if done else 0.0
        return len(done), average

    @api.depends("behavioral_assessment_ids")
    def _compute_behavioral_stats(self):
        for employee in self:
            minimum = min_group_responses(self.env, employee.company_id)
            employee.behavioral_min_responses = minimum
            employee.behavioral_topic_score_ids = (
                employee.behavioral_direct_assessment_ids.filtered(
                    lambda a: a.state == "done" and a.profile_id
                ).profile_id.profile_topic_ids
            )
            peer_count, peer_average = employee._behavioral_group("peers")
            employee.behavioral_peer_count = peer_count
            employee.behavioral_peer_enough = peer_count >= minimum
            employee.behavioral_peer_average = (
                peer_average if employee.behavioral_peer_enough else 0.0
            )
            up_count, up_average = employee._behavioral_group("upward")
            employee.behavioral_upward_enough = up_count >= minimum
            employee.behavioral_upward_average = (
                up_average if employee.behavioral_upward_enough else 0.0
            )
