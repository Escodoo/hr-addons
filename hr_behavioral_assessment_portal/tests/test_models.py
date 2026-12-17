# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestAssessmentPortalModels(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.scale = cls.env["hr_behavioral_assessment.scale"].create(
            {
                "name": "1 to 4",
                "min_value": 1,
                "max_value": 4,
            }
        )
        cls.questionary = cls.env["hr_behavioral_assessment.questionary"].create(
            {
                "name": "Test Questionary",
                "scale_id": cls.scale.id,
            }
        )
        cls.topic = cls.env["hr_behavioral_assessment.topic"].create(
            {
                "name": "Communication",
                "questionary_id": cls.questionary.id,
                "weight": 60,
            }
        )
        cls.employee = cls.env["hr.employee"].create({"name": "John Doe"})
        cls.assessment = cls.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": cls.questionary.id,
                "employee_id": cls.employee.id,
            }
        )

    def _new_assessment(self, employee, **vals):
        values = {
            "questionary_id": self.questionary.id,
            "employee_id": employee.id,
            "respondent_id": employee.id,
            "evaluation_type": "self",
        }
        values.update(vals)
        return self.env["hr_behavioral_assessment.assessment"].create(values)

    def _make_consent(self, content, blocking=True):
        return self.env["hr_behavioral_assessment.consent"].create(
            {"name": "Termo", "content": content, "blocking": blocking}
        )

    def test_send_emails_respondent(self):
        respondent = self.env["hr.employee"].create(
            {"name": "Mail Person", "work_email": "respondent@example.com"}
        )
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": self.employee.id,
                "respondent_id": respondent.id,
            }
        )
        assessment.action_send()
        self.assertEqual(assessment.state, "sent")
        mail = self.env["mail.mail"].search(
            [
                ("model", "=", "hr_behavioral_assessment.assessment"),
                ("res_id", "=", assessment.id),
            ]
        )
        self.assertEqual(mail.email_to, "respondent@example.com")
        self.assertIn(f"/my/assessments/{assessment.id}", mail.body_html)

    def test_resend_invitation_keeps_state(self):
        respondent = self.env["hr.employee"].create(
            {"name": "Resend Person", "work_email": "resend@example.com"}
        )
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": self.employee.id,
                "respondent_id": respondent.id,
            }
        )
        assessment.action_send()
        with patch.object(type(self.env["mail.mail"]), "send", autospec=True) as sent:
            assessment.action_resend_invitation()
        sent.assert_called_once()
        self.assertEqual(assessment.state, "sent")

    def test_self_assessment_uses_its_own_template(self):
        Assessment = self.env["hr_behavioral_assessment.assessment"]
        self_assessment = Assessment.create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": self.employee.id,
                "respondent_id": self.employee.id,
                "evaluation_type": "self",
            }
        )
        manager_assessment = Assessment.create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": self.employee.id,
                "respondent_id": self.employee.id,
                "evaluation_type": "manager",
            }
        )
        self.assertEqual(
            self_assessment._invitation_template(),
            self.env.ref(
                "hr_behavioral_assessment_portal.mail_template_assessment_self"
            ),
        )
        self.assertEqual(
            manager_assessment._invitation_template(),
            self.env.ref(
                "hr_behavioral_assessment_portal.mail_template_assessment_invitation"
            ),
        )

    def test_resend_requires_respondent_email(self):
        person = self.env["hr.employee"].create({"name": "No Mail Resend"})
        assessment = self._new_assessment(person, state="sent")
        with self.assertRaises(UserError):
            assessment.action_resend_invitation()

    def test_send_requires_respondent_email(self):
        respondent = self.env["hr.employee"].create({"name": "No Mail"})
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": self.employee.id,
                "respondent_id": respondent.id,
            }
        )
        with self.assertRaises(UserError):
            assessment.action_send()
        self.assertEqual(assessment.state, "draft")

    def test_consent_term_can_be_non_blocking(self):
        self.questionary.consent_id = self._make_consent("<p>Opcional</p>", False)
        self.assertFalse(self.questionary.consent_id.blocking)
        self.assertTrue(self.assessment._consent_pending())

    def test_consent_term_is_reused_by_questionaries(self):
        term = self._make_consent("<p>Compartilhado</p>")
        other = self.env["hr_behavioral_assessment.questionary"].create(
            {"name": "Outro questionário", "consent_id": term.id}
        )
        self.questionary.consent_id = term
        self.assertEqual(term.questionary_ids, self.questionary | other)

    def test_consent_pending_until_accepted(self):
        self.assertFalse(self.assessment._consent_pending())
        self.consent = self._make_consent("<p>Termo de teste</p>")
        self.questionary.consent_id = self.consent
        self.assertTrue(self.consent.blocking)
        self.assertTrue(self.assessment._consent_pending())
        self.assessment._accept_consent()
        self.assertFalse(self.assessment._consent_pending())
        self.assertTrue(self.assessment.consent_date)
        self.assertEqual(self.assessment.consent_term_snapshot, self.consent.content)

    def test_consent_asked_again_when_term_changes(self):
        self.consent = self._make_consent("<p>Versão 1</p>")
        self.questionary.consent_id = self.consent
        self.assessment._accept_consent()
        self.consent.content = "<p>Versão 2</p>"
        self.assertTrue(self.assessment._consent_pending())
        self.assessment._accept_consent()
        self.assertEqual(self.assessment.consent_term_snapshot, "<p>Versão 2</p>")
        self.assertFalse(self.assessment._consent_pending())

    def test_accept_keeps_first_acceptance_when_nothing_changed(self):
        self.consent = self._make_consent("<p>Termo fixo</p>")
        self.questionary.consent_id = self.consent
        self.assessment._accept_consent()
        first_date = self.assessment.consent_date
        self.assessment._accept_consent()
        self.assertEqual(self.assessment.consent_date, first_date)

    def test_no_term_means_no_consent_needed(self):
        self.assertFalse(self.questionary.consent_id)
        self.assertFalse(self.assessment._consent_pending())
