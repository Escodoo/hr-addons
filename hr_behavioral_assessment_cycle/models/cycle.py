# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class Cycle(models.Model):
    _name = "hr_behavioral_assessment.cycle"
    _description = "Behavioral Assessment Cycle"
    _order = "date_start desc, id desc"

    name = fields.Char(required=True)
    date_start = fields.Date(string="Start", default=fields.Date.context_today)
    deadline = fields.Date()
    state = fields.Selection(
        [
            ("open", "Open"),
            ("closed", "Closed"),
            ("released", "Released"),
        ],
        default="open",
        required=True,
        readonly=True,
        copy=False,
        help="Open: people answer. Closed: no more answers, profiles computed. "
        "Released: results are visible and nothing can change any more.",
    )
    release_date = fields.Date(readonly=True, copy=False)
    questionary_ids = fields.Many2many(
        "hr_behavioral_assessment.questionary",
        relation="hr_behavioral_assessment_cycle_questionary_rel",
        column1="cycle_id",
        column2="questionary_id",
        string="Questionaries",
    )
    assessment_ids = fields.One2many(
        "hr_behavioral_assessment.assessment", "cycle_id", string="Assessments"
    )
    assessment_count = fields.Integer(compute="_compute_assessment_count")
    adherence_rate = fields.Float(
        compute="_compute_adherence_rate",
        digits=(5, 1),
        string="Adherence (%)",
        help="Concluded assessments over those sent, for the whole cycle.",
    )
    adherence_html = fields.Html(
        compute="_compute_adherence_html",
        string="Adherence",
        sanitize=False,
        help="Concluded assessments over those sent, per questionary of this cycle.",
    )

    @api.depends("assessment_ids.state")
    def _compute_adherence_rate(self):
        for cycle in self:
            sent_states = cycle.assessment_ids.filtered(
                lambda a: a.state not in ("draft", "cancelled")
            )
            done = len(sent_states.filtered(lambda a: a.state == "done"))
            sent = len(sent_states)
            cycle.adherence_rate = done * 100.0 / sent if sent else 0.0

    @api.depends("questionary_ids", "assessment_ids.state")
    def _compute_adherence_html(self):
        Assessment = self.env["hr_behavioral_assessment.assessment"].sudo()
        for cycle in self:
            if not cycle.questionary_ids:
                cycle.adherence_html = Markup("<p>%s</p>") % _(
                    "No questionary in this cycle."
                )
                continue
            rows = []
            total_sent = total_done = 0
            for questionary in cycle.questionary_ids:
                assessments = Assessment.search(
                    [
                        ("cycle_id", "=", cycle.id),
                        ("questionary_id", "=", questionary.id),
                        ("state", "not in", ["draft", "cancelled"]),
                    ]
                )
                sent = len(assessments)
                done = len(assessments.filtered(lambda a: a.state == "done"))
                total_sent += sent
                total_done += done
                rows.append(
                    Markup(
                        "<tr><td>%s</td><td class='text-end'>%s</td>"
                        "<td class='text-end'>%s</td><td class='text-end'>%s</td></tr>"
                    )
                    % (
                        escape(questionary.name),
                        sent,
                        done,
                        "%.1f" % (done * 100.0 / sent) if sent else "—",
                    )
                )
            total_rate = (
                "%.1f" % (total_done * 100.0 / total_sent) if total_sent else "—"
            )
            cycle.adherence_html = Markup(
                "<table class='table table-sm'><thead><tr>"
                "<th>%(questionary)s</th><th class='text-end'>%(sent)s</th>"
                "<th class='text-end'>%(done)s</th><th class='text-end'>%(rate)s</th>"
                "</tr></thead><tbody>%(rows)s</tbody><tfoot><tr><th>%(total)s</th>"
                "<th class='text-end'>%(total_sent)s</th>"
                "<th class='text-end'>%(total_done)s</th>"
                "<th class='text-end'>%(total_rate)s</th></tr></tfoot></table>"
            ) % {
                "questionary": _("Questionary"),
                "sent": _("Sent"),
                "done": _("Done"),
                "rate": _("Adherence (%)"),
                "rows": Markup("").join(rows),
                "total": _("Total"),
                "total_sent": total_sent,
                "total_done": total_done,
                "total_rate": total_rate,
            }

    @api.depends("assessment_ids")
    def _compute_assessment_count(self):
        for cycle in self:
            cycle.assessment_count = len(cycle.assessment_ids)

    def _check_state(self, state, message):
        self.ensure_one()
        if self.state != state:
            raise UserError(message)

    def action_view_adherence(self):
        """Adherence of this cycle only: concluded assessments over those sent."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Adherence: %s", self.name),
            "res_model": "hr_behavioral_assessment.assessment",
            "view_mode": "pivot,list",
            "domain": [
                ("cycle_id", "=", self.id),
                ("state", "not in", ["draft", "cancelled"]),
            ],
            "context": {
                "pivot_measures": ["adherence", "__count"],
                "search_default_group_instrument": 1,
            },
        }

    def action_generate_assessments(self):
        """Create draft assessments for the questionaries of this cycle."""
        self._check_state("open", _("Only open cycles can generate assessments."))
        created = skipped = 0
        for questionary in self.questionary_ids:
            new, missed = questionary._generate_assessments(self)
            created += new
            skipped += missed
        return self._notify(
            _(
                "%(created)s assessment(s) created, %(skipped)s skipped.",
                created=created,
                skipped=skipped,
            )
        )

    def action_send_drafts(self):
        """Send the draft assessments of this cycle (e-mail to respondents)."""
        self._check_state("open", _("Only open cycles can send assessments."))
        drafts = self.assessment_ids.filtered(lambda a: a.state == "draft")
        sendable = drafts.filtered(lambda a: a._can_be_sent())
        for assessment in sendable:
            assessment.action_send()
        return self._notify(
            _(
                "%(sent)s assessment(s) sent, %(missing)s without e-mail.",
                sent=len(sendable),
                missing=len(drafts) - len(sendable),
            )
        )

    def action_close(self):
        """Close the cycle: no more answers, and the profiles are computed."""
        self._check_state("open", _("Only open cycles can be closed."))
        for assessment in self.assessment_ids.filtered(
            lambda a: a.answer_ids and a.state != "cancelled"
        ):
            assessment.action_compute_profile()
        self.state = "closed"

    def action_release(self):
        """Release the results: from now on nothing in this cycle can change."""
        self._check_state("closed", _("Only closed cycles can be released."))
        self.write(
            {"state": "released", "release_date": fields.Date.context_today(self)}
        )

    def _notify(self, message):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": _("Behavioral Assessment"), "message": message},
        }
