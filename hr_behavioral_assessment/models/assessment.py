# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class Assessment(models.Model):
    _name = "hr_behavioral_assessment.assessment"
    _description = "Behavioral Assessment"
    _order = "id desc"

    name = fields.Char(
        string="Reference",
        default="New",
        required=True,
        copy=False,
        readonly=True,
    )
    questionary_id = fields.Many2one(
        "hr_behavioral_assessment.questionary",
        string="Questionary",
        required=True,
        ondelete="restrict",
    )
    employee_id = fields.Many2one("hr.employee", string="Employee", required=True)
    respondent_id = fields.Many2one(
        "hr.employee",
        string="Respondent",
        help="Who answers the questionnaire. Set the employee for a "
        "self-assessment, or a different person for two-way feedback.",
    )
    responsible_id = fields.Many2one(
        "res.users",
        string="Responsible",
        default=lambda self: self.env.user,
        required=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("sent", "Sent"),
            ("in_progress", "In Progress"),
            ("answered", "Answered"),
            ("done", "Done"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
    )
    date_sent = fields.Datetime(string="Sent On", readonly=True)
    date_done = fields.Datetime(
        string="Concluded On",
        readonly=True,
        copy=False,
        help="When the answers were submitted and the profile computed.",
    )
    job_id = fields.Many2one(
        related="employee_id.job_id", store=True, string="Job", readonly=True
    )
    leader_id = fields.Many2one(
        related="employee_id.parent_id", store=True, string="Leader", readonly=True
    )
    is_last = fields.Boolean(
        compute="_compute_is_last",
        search="_search_is_last",
        string="Last Assessment",
        help="The most recent concluded assessment of the employee for each "
        "evaluation type.",
    )
    deadline = fields.Date()
    answer_ids = fields.One2many(
        "hr_behavioral_assessment.answer", "assessment_id", string="Answers"
    )
    profile_id = fields.Many2one(
        "hr_behavioral_assessment.profile", string="Profile", readonly=True
    )
    overall_score = fields.Float(
        related="profile_id.overall_score",
        store=True,
        aggregator="avg",
        digits=(16, 2),
    )
    evaluation_type = fields.Selection(
        [
            ("self", "Self-assessment"),
            ("manager", "Manager evaluates employee"),
            ("upward", "Employee evaluates manager"),
            ("peers", "Peer evaluation"),
        ],
    )
    results_released = fields.Boolean(
        compute="_compute_results_released",
        store=True,
        help="Whether the results of this assessment can be seen by the people "
        "involved. Other modules, such as evaluation cycles, can hold them back "
        "until a release.",
    )

    @api.depends("state")
    def _compute_results_released(self):
        for assessment in self:
            assessment.results_released = True

    def _is_open(self):
        """Whether the answers of this assessment can still be changed."""
        self.ensure_one()
        return True

    def _can_be_sent(self):
        """Whether the respondent can be invited now."""
        self.ensure_one()
        return True

    def _result_period(self):
        """(id, name) of the period the results belong to, for grouping them."""
        self.ensure_one()
        return (0, "")

    @api.constrains("respondent_id", "questionary_id")
    def _check_respondent_job(self):
        for assessment in self:
            jobs = assessment.questionary_id.job_ids
            if not jobs or not assessment.respondent_id:
                continue
            if assessment.respondent_id.job_id not in jobs:
                raise ValidationError(
                    _(
                        "%(name)s cannot answer this questionary: their job is not "
                        "one of the respondent jobs of the questionary.",
                        name=assessment.respondent_id.name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code(
                        "hr_behavioral_assessment.assessment"
                    )
                    or "New"
                )
        return super().create(vals_list)

    def action_send(self):
        """Mark the assessment as sent to the respondent."""
        self.ensure_one()
        self.write({"state": "sent", "date_sent": fields.Datetime.now()})

    def action_done(self):
        self.ensure_one()
        self.write({"state": "done"})

    def action_cancel(self):
        self.ensure_one()
        self.write({"state": "cancelled"})

    def action_compute_profile(self):
        """Compute (or recompute) the profile from the answers."""
        self.ensure_one()
        # Profiles are system-computed: nobody edits them, so write as superuser.
        assessment = self.sudo()
        profile = assessment.profile_id
        if not profile:
            profile = (
                self.env["hr_behavioral_assessment.profile"]
                .sudo()
                .create({"assessment_id": assessment.id})
            )
        profile.compute_scores()
        assessment.write(
            {
                "state": "done",
                "profile_id": profile.id,
                "date_done": fields.Datetime.now(),
            }
        )

    def _latest_done_ids(self):
        """Ids of the most recent concluded assessment per employee and type."""
        latest = {}
        for assessment in self.sudo().search([("state", "=", "done")]):
            key = (assessment.employee_id.id, assessment.evaluation_type)
            current = latest.get(key)
            if current is None or (
                assessment.date_done or datetime.min,
                assessment.id,
            ) > (current.date_done or datetime.min, current.id):
                latest[key] = assessment
        return {assessment.id for assessment in latest.values()}

    def _compute_is_last(self):
        latest = self._latest_done_ids()
        for assessment in self:
            assessment.is_last = assessment.id in latest

    def _search_is_last(self, operator, value):
        latest = list(self._latest_done_ids())
        if (operator == "=") == bool(value):
            return [("id", "in", latest)]
        return [("id", "not in", latest)]
