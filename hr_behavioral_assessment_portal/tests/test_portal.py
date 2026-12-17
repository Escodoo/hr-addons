# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import re
from unittest.mock import patch

from odoo.tests.common import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestAssessmentPortal(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.password = "consent-portal-test-pw"
        portal_user = cls.env["res.users"].create(
            {
                "name": "Consent Tester",
                "login": "consent_portal_tester",
                "password": cls.password,
                "lang": "en_US",
                "groups_id": [(6, 0, [cls.env.ref("base.group_portal").id])],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {"name": "Portal Employee", "user_id": portal_user.id}
        )
        cls.consent = cls.env["hr_behavioral_assessment.consent"].create(
            {
                "name": "Termo bloqueante",
                "content": "<p>Eu concordo com o uso das respostas.</p>",
                "blocking": True,
            }
        )
        cls.questionary = cls.env["hr_behavioral_assessment.questionary"].create(
            {"name": "Portal questionary", "consent_id": cls.consent.id}
        )
        topic = cls.env["hr_behavioral_assessment.topic"].create(
            {"name": "Topic", "questionary_id": cls.questionary.id, "weight": 100}
        )
        cls.question = cls.env["hr_behavioral_assessment.question"].create(
            {"text": "Question", "topic_id": topic.id}
        )
        cls.assessment = cls.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": cls.questionary.id,
                "employee_id": cls.employee.id,
                "respondent_id": cls.employee.id,
                "evaluation_type": "self",
                "state": "sent",
            }
        )

    def setUp(self):
        super().setUp()
        self.authenticate("consent_portal_tester", self.password)
        self.form_url = f"/my/assessments/{self.assessment.id}"

    def _csrf(self, url):
        page = self.url_open(url).text
        return re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)

    def _answers(self, token):
        return {
            "csrf_token": token,
            f"answer_{self.question.id}": "3",
        }

    def test_blocking_consent_shows_popup_and_blocks_form(self):
        page = self.url_open(self.form_url).text
        self.assertIn("consentModal", page)
        self.assertIn("Eu concordo com o uso das respostas.", page)
        self.assertIn("alert-warning", page)
        self.assertIn("disabled", page.split('id="assessmentSubmit"')[1][:200])

    def test_declined_consent_keeps_form_blocked(self):
        token = self._csrf(self.form_url)
        response = self.url_open(
            f"{self.form_url}/submit", data=self._answers(token)
        ).text
        self.assertIn("alert-warning", response)
        self.assertFalse(self.assessment.sudo().consent_date)
        self.assertFalse(self.assessment.sudo().answer_ids)

    def test_accepting_consent_then_answering(self):
        token = self._csrf(self.form_url)
        self.url_open(
            f"{self.form_url}/consent", data={"accept": "1", "csrf_token": token}
        )
        self.assessment.sudo().invalidate_recordset()
        self.assertTrue(self.assessment.sudo().consent_date)
        page = self.url_open(self.form_url).text
        self.assertNotIn("consentModal", page)
        token = self._csrf(self.form_url)
        self.url_open(f"{self.form_url}/submit", data=self._answers(token))
        self.assessment.sudo().invalidate_recordset()
        self.assertEqual(self.assessment.sudo().state, "done")

    def test_results_page_shows_scores_only_after_release(self):
        self.env["hr_behavioral_assessment.answer"].create(
            {
                "assessment_id": self.assessment.id,
                "question_id": self.question.id,
                "value": 3,
            }
        )
        self.assessment.action_compute_profile()
        self.assessment.sudo().results_released = False
        page = self.url_open("/my/assessments/results").text
        self.assertNotIn("3.00", page)
        self.assessment.sudo().results_released = True
        page = self.url_open("/my/assessments/results").text
        self.assertIn("3.00", page)

    def test_results_page_without_cycle(self):
        self.env["hr_behavioral_assessment.answer"].create(
            {
                "assessment_id": self.assessment.id,
                "question_id": self.question.id,
                "value": 4,
            }
        )
        pending = self.url_open("/my/assessments").text
        self.assertIn(f"/my/assessments/{self.assessment.id}", pending)
        self.assessment.action_compute_profile()
        page = self.url_open("/my/assessments/results").text
        self.assertIn("4.00", page)
        pending = self.url_open("/my/assessments").text
        self.assertNotIn(f"/my/assessments/{self.assessment.id}", pending)

    def test_closed_assessment_is_not_listed_nor_opened(self):
        with patch.object(type(self.assessment), "_is_open", return_value=False):
            pending = self.url_open("/my/assessments").text
            self.assertNotIn(f"/my/assessments/{self.assessment.id}", pending)
            response = self.url_open(self.form_url)
            self.assertTrue(response.url.endswith("/my/assessments"))

    def _done_assessment(self, employee, respondent, evaluation_type, value):
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": employee.id,
                "respondent_id": respondent.id,
                "evaluation_type": evaluation_type,
                "state": "sent",
            }
        )
        self.env["hr_behavioral_assessment.answer"].create(
            {
                "assessment_id": assessment.id,
                "question_id": self.question.id,
                "value": value,
            }
        )
        assessment.action_compute_profile()
        return assessment

    def _create_team_member(self, name):
        # With hr_holidays installed, the manager's user becomes the time off
        # approver, an internal group a portal user cannot have.
        fields = self.env["hr.employee"]._fields
        no_approver = {f: False for f in ("leave_manager_id",) if f in fields}
        return self.env["hr.employee"].create(
            {"name": name, "parent_id": self.employee.id, **no_approver}
        )

    def test_peer_average_needs_enough_responses_and_no_names(self):
        for index in range(2):
            peer = self.env["hr.employee"].create({"name": f"Par Oculto {index}"})
            self._done_assessment(self.employee, peer, "peers", 2)
        page = self.url_open("/my/assessments/results").text
        self.assertNotIn("2.00", page)
        self.assertNotIn("Par Oculto", page)

        for index in range(3):
            peer = self.env["hr.employee"].create({"name": f"Colega {index}"})
            self._done_assessment(self.employee, peer, "peers", 2)
        page = self.url_open("/my/assessments/results").text
        self.assertIn("2.00", page)
        self.assertNotIn("Colega 0", page)

    def test_leader_sees_team_average(self):
        for index in range(3):
            member = self._create_team_member(f"Liderado {index}")
            self._done_assessment(self.employee, member, "upward", 3)
        page = self.url_open("/my/assessments/results").text
        self.assertIn("3.00", page)
        self.assertNotIn("Liderado 0", page)

    def test_non_leader_has_no_team_section(self):
        page = self.url_open("/my/assessments/results").text
        self.assertNotIn("Liderado", page)

    def test_team_average_uses_company_minimum(self):
        self.env.company.minimum_group_responses = 1
        member = self._create_team_member("Liderado Único")
        self._done_assessment(self.employee, member, "upward", 4)
        page = self.url_open("/my/assessments/results").text
        self.assertIn("4.00", page)

    def test_resubmit_updates_the_answer(self):
        token = self._csrf(self.form_url)
        self.url_open(
            f"{self.form_url}/consent", data={"accept": "1", "csrf_token": token}
        )
        token = self._csrf(self.form_url)
        self.url_open(f"{self.form_url}/submit", data=self._answers(token))
        token = self._csrf(self.form_url)
        self.url_open(
            f"{self.form_url}/submit",
            data={"csrf_token": token, f"answer_{self.question.id}": "2"},
        )
        self.assessment.sudo().invalidate_recordset()
        answers = self.assessment.sudo().answer_ids
        self.assertEqual(len(answers), 1)
        self.assertEqual(answers.value, 2)

    def test_submit_for_someone_elses_assessment_redirects(self):
        other = self.env["hr.employee"].create({"name": "Other Person"})
        foreign = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": other.id,
                "respondent_id": other.id,
                "evaluation_type": "self",
                "state": "sent",
            }
        )
        token = self._csrf(self.form_url)
        response = self.url_open(
            f"/my/assessments/{foreign.id}/submit", data=self._answers(token)
        )
        self.assertNotIn("/submit", response.url)
        self.assertFalse(foreign.sudo().answer_ids)

    def test_submit_with_missing_answers_shows_the_form_again(self):
        token = self._csrf(self.form_url)
        self.url_open(
            f"{self.form_url}/consent", data={"accept": "1", "csrf_token": token}
        )
        token = self._csrf(self.form_url)
        response = self.url_open(
            f"{self.form_url}/submit", data={"csrf_token": token}
        ).text
        self.assertIn("is-invalid", response)
        self.assertFalse(self.assessment.sudo().answer_ids)

    def test_consent_post_without_accept_keeps_it_pending(self):
        token = self._csrf(self.form_url)
        self.url_open(f"{self.form_url}/consent", data={"csrf_token": token})
        self.assessment.sudo().invalidate_recordset()
        self.assertFalse(self.assessment.sudo().consent_date)

    def test_consent_for_someone_elses_assessment_is_ignored(self):
        other = self.env["hr.employee"].create({"name": "Consent Other"})
        foreign = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": other.id,
                "respondent_id": other.id,
                "evaluation_type": "self",
                "state": "sent",
            }
        )
        token = self._csrf(self.form_url)
        self.url_open(
            f"/my/assessments/{foreign.id}/consent",
            data={"accept": "1", "csrf_token": token},
        )
        foreign.sudo().invalidate_recordset()
        self.assertFalse(foreign.sudo().consent_date)

    def test_results_page_without_employee_shows_no_access(self):
        self.env["res.users"].create(
            {
                "name": "No Employee Portal",
                "login": "no_employee_portal",
                "password": self.password,
                "lang": "en_US",
                "groups_id": [(6, 0, [self.env.ref("base.group_portal").id])],
            }
        )
        self.authenticate("no_employee_portal", self.password)
        response = self.url_open("/my/assessments/results")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("My results", response.text)
        response = self.url_open("/my/assessments")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("My results", response.text)

    def test_form_of_someone_elses_assessment_redirects(self):
        other = self.env["hr.employee"].create({"name": "Form Other"})
        foreign = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": other.id,
                "respondent_id": other.id,
                "evaluation_type": "self",
                "state": "sent",
            }
        )
        response = self.url_open(f"/my/assessments/{foreign.id}")
        self.assertTrue(response.url.endswith("/my/assessments"))

    def test_form_shows_live_average_hooks(self):
        page = self.url_open(self.form_url).text
        self.assertIn('id="liveScoreRows"', page)
        self.assertIn('id="liveScoreOverall"', page)
        self.assertIn("data-scale-min=", page)
        self.assertIn("data-scale-max=", page)

    def test_free_text_answer_on_a_questionary_without_scale(self):
        questionary = self.env["hr_behavioral_assessment.questionary"].create(
            {"name": "Free text questionary"}
        )
        topic = self.env["hr_behavioral_assessment.topic"].create(
            {"name": "Free", "questionary_id": questionary.id, "weight": 100}
        )
        question = self.env["hr_behavioral_assessment.question"].create(
            {"text": "Tell us more", "type": "free_text", "topic_id": topic.id}
        )
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": questionary.id,
                "employee_id": self.employee.id,
                "respondent_id": self.employee.id,
                "evaluation_type": "self",
                "state": "sent",
            }
        )
        url = f"/my/assessments/{assessment.id}"
        self.assertIn("Tell us more", self.url_open(url).text)
        token = self._csrf(url)
        page = self.url_open(f"{url}/submit", data={"csrf_token": token}).text
        self.assertIn("is-invalid", page)
        self.url_open(
            f"{url}/submit",
            data={"csrf_token": token, f"answer_{question.id}": "More detail"},
        )
        self.assertEqual(assessment.sudo().answer_ids.value_text, "More detail")

    def test_answer_outside_the_scale_shows_the_form_again(self):
        self.questionary.scale_id = self.env["hr_behavioral_assessment.scale"].create(
            {"name": "1 to 4", "min_value": 1, "max_value": 4}
        )
        token = self._csrf(self.form_url)
        self.url_open(
            f"{self.form_url}/consent", data={"accept": "1", "csrf_token": token}
        )
        token = self._csrf(self.form_url)
        response = self.url_open(
            f"{self.form_url}/submit",
            data={"csrf_token": token, f"answer_{self.question.id}": "99"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("is-invalid", response.text)
        self.assertFalse(self.assessment.sudo().answer_ids)
