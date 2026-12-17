# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class Assessment(models.Model):
    _inherit = "hr_behavioral_assessment.assessment"

    consent_date = fields.Datetime(string="Consent On", readonly=True, copy=False)
    consent_term_snapshot = fields.Html(
        string="Accepted Consent Term",
        readonly=True,
        copy=False,
        help="Copy of the consent term the respondent accepted, kept as proof.",
    )
    respondent_email = fields.Char(compute="_compute_respondent_email")
    portal_url = fields.Char(compute="_compute_portal_url")

    @api.depends("respondent_id.work_email", "respondent_id.user_id.email")
    def _compute_respondent_email(self):
        for assessment in self:
            respondent = assessment.respondent_id
            assessment.respondent_email = (
                respondent.work_email or respondent.user_id.email or False
            )

    def _compute_portal_url(self):
        base_url = self.env["ir.config_parameter"].sudo().get_param("web.base.url")
        for assessment in self:
            assessment.portal_url = (
                f"{base_url}/my/assessments/{assessment.id}" if assessment.id else False
            )

    def _can_be_sent(self):
        return bool(self.respondent_email)

    def _check_respondent_email(self):
        self.ensure_one()
        if not self._can_be_sent():
            raise UserError(
                _(
                    "The respondent %s has no e-mail. Set the work e-mail of the "
                    "employee or the e-mail of its user.",
                    self.respondent_id.name,
                )
            )

    def _invitation_template(self):
        """Self-assessments get their own e-mail; the others use the invitation."""
        self.ensure_one()
        xmlid = (
            "mail_template_assessment_self"
            if self.evaluation_type == "self"
            else "mail_template_assessment_invitation"
        )
        return self.env.ref(f"hr_behavioral_assessment_portal.{xmlid}")

    def action_send(self):
        """Mark the assessment as sent and e-mail the respondent the link."""
        self._check_respondent_email()
        result = super().action_send()
        self._invitation_template().send_mail(self.id)
        return result

    def action_resend_invitation(self):
        """E-mail the respondent the link again, without changing the state."""
        self._check_respondent_email()
        self._invitation_template().send_mail(self.id, force_send=True)

    def _consent_pending(self):
        """True when the questionary has a consent term not accepted yet.

        A changed term asks again: the respondent accepted the old text only.
        """
        self.ensure_one()
        term = self.questionary_id.consent_id.content
        return bool(term) and (
            not self.consent_date or self.consent_term_snapshot != term
        )

    def _accept_consent(self):
        """Record the acceptance together with the exact term that was read."""
        self.ensure_one()
        if not self._consent_pending():
            return
        self.write(
            {
                "consent_date": fields.Datetime.now(),
                "consent_term_snapshot": self.questionary_id.consent_id.content,
            }
        )
