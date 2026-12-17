# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests.common import TransactionCase


class TestAssessmentReport(TransactionCase):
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
        cls.other_topic = cls.env["hr_behavioral_assessment.topic"].create(
            {
                "name": "Other",
                "questionary_id": cls.questionary.id,
                "weight": 40,
            }
        )
        cls.q1 = cls.env["hr_behavioral_assessment.question"].create(
            {
                "text": "I communicate clearly",
                "topic_id": cls.topic.id,
            }
        )
        cls.q3 = cls.env["hr_behavioral_assessment.question"].create(
            {
                "text": "I plan my work",
                "topic_id": cls.other_topic.id,
            }
        )
        cls.employee = cls.env["hr.employee"].create({"name": "John Doe"})
        cls.assessment = cls.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": cls.questionary.id,
                "employee_id": cls.employee.id,
            }
        )

    def _answer(self, question, value):
        return self.env["hr_behavioral_assessment.answer"].create(
            {
                "assessment_id": self.assessment.id,
                "question_id": question.id,
                "value": value,
            }
        )

    def _make_user(self, group_xmlid, login):
        group = self.env.ref(group_xmlid)
        return self.env["res.users"].create(
            {
                "name": login,
                "login": login,
                "groups_id": [(6, 0, [group.id, self.env.ref("base.group_user").id])],
            }
        )

    def _peer_assessment(self, target, score):
        respondent = self.env["hr.employee"].create({"name": f"Peer {score}"})
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": target.id,
                "respondent_id": respondent.id,
                "evaluation_type": "peers",
                "state": "done",
            }
        )
        profile = self.env["hr_behavioral_assessment.profile"].create(
            {"assessment_id": assessment.id, "overall_score": score}
        )
        assessment.profile_id = profile
        return assessment

    def test_topic_scores_on_employee_only_self_and_manager(self):
        self.assessment.evaluation_type = "self"
        self._answer(self.q1, 4)
        self.assessment.action_compute_profile()
        peer_respondent = self.env["hr.employee"].create({"name": "Colleague"})
        peer = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": self.employee.id,
                "respondent_id": peer_respondent.id,
                "evaluation_type": "peers",
            }
        )
        self.env["hr_behavioral_assessment.answer"].create(
            {"assessment_id": peer.id, "question_id": self.q3.id, "value": 1}
        )
        peer.action_compute_profile()
        manager = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_manager",
            "bha_topic_manager",
        )
        self.employee.invalidate_recordset()
        lines = self.employee.with_user(manager).behavioral_topic_score_ids
        self.assertIn(self.topic, lines.topic_id)
        self.assertEqual(set(lines.mapped("evaluation_type")), {"self"})

    def test_peer_average_hidden_below_minimum_responses(self):
        target = self.env["hr.employee"].create({"name": "Target Person"})
        self._peer_assessment(target, 2)
        self._peer_assessment(target, 4)
        self.assertFalse(target.behavioral_peer_enough)
        self.assertEqual(target.behavioral_peer_average, 0.0)
        self._peer_assessment(target, 3)
        self.assertTrue(target.behavioral_peer_enough)
        self.assertAlmostEqual(target.behavioral_peer_average, 3.0, places=2)

    def test_job_average_hidden_below_minimum(self):
        job = self.env["hr.job"].create({"name": "Job Average Test"})
        employees = self.env["hr.employee"].create(
            [{"name": f"Job Person {i}", "job_id": job.id} for i in range(3)]
        )
        self._peer_assessment(employees[0], 2)
        self._peer_assessment(employees[1], 4)
        job.invalidate_recordset()
        self.assertEqual(job.behavioral_count, 2)
        self.assertFalse(job.behavioral_enough)
        self.assertEqual(job.behavioral_average, 0.0)
        self._peer_assessment(employees[2], 3)
        job.invalidate_recordset()
        self.assertEqual(job.behavioral_count, 3)
        self.assertTrue(job.behavioral_enough)
        self.assertAlmostEqual(job.behavioral_average, 3.0, places=2)

    def test_employee_score_is_average_of_concluded_assessments(self):
        target = self.env["hr.employee"].create({"name": "Score Person"})
        self._peer_assessment(target, 2)
        self._peer_assessment(target, 4)
        target.invalidate_recordset()
        self.assertEqual(target.behavioral_score_count, 2)
        self.assertAlmostEqual(target.behavioral_score, 3.0, places=2)

    def test_team_tab_only_for_the_leader(self):
        leader_user = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            "bha_leader",
        )
        other_user = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            "bha_other",
        )
        leader = self.env["hr.employee"].create(
            {"name": "Leader Person", "user_id": leader_user.id}
        )
        self.assertTrue(leader.with_user(leader_user).behavioral_can_see_team)
        leader.invalidate_recordset()
        self.assertFalse(leader.with_user(other_user).behavioral_can_see_team)

    def test_leader_team_score_needs_minimum_members(self):
        leader = self.env["hr.employee"].create({"name": "Team Leader"})
        members = self.env["hr.employee"].create(
            [{"name": f"Member {i}", "parent_id": leader.id} for i in range(3)]
        )
        self._peer_assessment(members[0], 2)
        self._peer_assessment(members[1], 4)
        (leader | members).invalidate_recordset()
        self.assertEqual(leader.behavioral_team_count, 2)
        self.assertFalse(leader.behavioral_team_enough)
        self._peer_assessment(members[2], 3)
        (leader | members).invalidate_recordset()
        self.assertTrue(leader.behavioral_team_enough)
        self.assertAlmostEqual(leader.behavioral_team_score, 3.0, places=2)

    def test_drill_down_actions_filter_the_right_records(self):
        leader = self.env["hr.employee"].create({"name": "Drill Leader"})
        member = self.env["hr.employee"].create(
            {"name": "Drill Member", "parent_id": leader.id}
        )
        self.assertEqual(
            leader.action_view_team()["domain"], [("parent_id", "=", leader.id)]
        )
        self.assertEqual(
            member.action_view_assessments()["domain"],
            [("employee_id", "=", member.id)],
        )
        job = self.env["hr.job"].create({"name": "Drill Job"})
        self.assertEqual(
            job.action_view_employees()["domain"], [("job_id", "=", job.id)]
        )

    def test_summary_self_manager_and_team(self):
        person = self.env["hr.employee"].create({"name": "Summary Person"})
        manager = self.env["hr.employee"].create({"name": "Summary Manager"})
        Assessment = self.env["hr_behavioral_assessment.assessment"]

        def make(evaluation_type, respondent, score):
            assessment = Assessment.create(
                {
                    "questionary_id": self.questionary.id,
                    "employee_id": person.id,
                    "respondent_id": respondent.id,
                    "evaluation_type": evaluation_type,
                    "state": "done",
                }
            )
            assessment.profile_id = self.env["hr_behavioral_assessment.profile"].create(
                {"assessment_id": assessment.id, "overall_score": score}
            )

        make("self", person, 4)
        make("manager", manager, 2)
        for _ in range(3):
            make("upward", self.env["hr.employee"].create({"name": "Up"}), 3)
        person.invalidate_recordset()
        self.assertAlmostEqual(person.behavioral_self_score, 4.0, places=2)
        self.assertAlmostEqual(person.behavioral_manager_score, 2.0, places=2)
        self.assertTrue(person.behavioral_upward_enough)
        self.assertAlmostEqual(person.behavioral_upward_average, 3.0, places=2)

    def test_min_responses_follows_the_company_setting(self):
        self.env.company.minimum_group_responses = 5
        self.employee.invalidate_recordset()
        self.assertEqual(self.employee.behavioral_min_responses, 5)

    def test_unreleased_results_only_count_for_managers(self):
        user = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            "bha_unreleased_user",
        )
        manager = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_manager",
            "bha_unreleased_manager",
        )
        target = self.env["hr.employee"].create({"name": "Unreleased Target"})
        self._peer_assessment(target, 4).results_released = False
        target.invalidate_recordset()
        self.assertEqual(target.with_user(user).behavioral_score_count, 0)
        target.invalidate_recordset()
        self.assertEqual(target.with_user(manager).behavioral_score_count, 1)

    def test_minimum_follows_the_company_of_the_evaluated_employee(self):
        other_company = self.env["res.company"].create(
            {"name": "Strict Company", "minimum_group_responses": 5}
        )
        self.env.company.minimum_group_responses = 3
        target = self.env["hr.employee"].create(
            {"name": "Strict Target", "company_id": other_company.id}
        )
        for score in (2, 3, 4, 5):
            self._peer_assessment(target, score)
        target.invalidate_recordset()
        self.assertEqual(target.behavioral_min_responses, 5)
        self.assertEqual(target.behavioral_peer_count, 4)
        self.assertFalse(target.behavioral_peer_enough)
        self.assertEqual(target.behavioral_peer_average, 0.0)
