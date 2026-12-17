# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger

from ..models.hr_employee import min_group_responses, released_domain


class TestAssessmentCore(TransactionCase):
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
        cls.q2 = cls.env["hr_behavioral_assessment.question"].create(
            {
                "text": "I avoid conflicts",
                "topic_id": cls.topic.id,
                "inverted": True,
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

    def _new_assessment(self, employee, **vals):
        values = {
            "questionary_id": self.questionary.id,
            "employee_id": employee.id,
            "respondent_id": employee.id,
            "evaluation_type": "self",
        }
        values.update(vals)
        return self.env["hr_behavioral_assessment.assessment"].create(values)

    def test_topic_score_is_average_of_answers(self):
        self._answer(self.q1, 4)
        self._answer(self.q2, 1)  # inverted on a 1-4 scale -> 4
        self.assessment.action_compute_profile()
        profile = self.assessment.profile_id
        line = profile.profile_topic_ids.filtered(
            lambda line: line.topic_id == self.topic
        )
        self.assertEqual(len(line), 1)
        # (4 + 4) / 2 = 4.0
        self.assertAlmostEqual(line.score, 4.0, places=2)

    def test_overall_score_weights_topics(self):
        self._answer(self.q1, 4)
        self._answer(self.q2, 1)  # -> 4
        self._answer(self.q3, 2)  # other topic -> 2
        self.assessment.action_compute_profile()
        # Communication (60%) = 4.0, Other (40%) = 2.0 -> 3.2
        self.assertAlmostEqual(self.assessment.profile_id.overall_score, 3.2, places=2)

    def test_recompute_does_not_duplicate_topic_lines(self):
        self._answer(self.q1, 3)
        self.assessment.action_compute_profile()
        self.assessment.action_compute_profile()
        self.assertEqual(len(self.assessment.profile_id.profile_topic_ids), 1)

    def test_respondent_must_hold_an_allowed_job(self):
        analyst = self.env["hr.job"].create({"name": "Analyst"})
        manager = self.env["hr.job"].create({"name": "Manager"})
        self.questionary.job_ids = [(6, 0, [analyst.id])]
        analyst_employee = self.env["hr.employee"].create(
            {"name": "Jane Roe", "job_id": analyst.id}
        )
        manager_employee = self.env["hr.employee"].create(
            {"name": "Max Boss", "job_id": manager.id}
        )
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": self.employee.id,
                "respondent_id": analyst_employee.id,
            }
        )
        self.assertTrue(assessment)
        with self.assertRaises(ValidationError):
            assessment.respondent_id = manager_employee

    def test_evaluator_cannot_create_assessment(self):
        evaluator = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            "bha_evaluator",
        )
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.env["hr_behavioral_assessment.assessment"].with_user(evaluator).create(
                {
                    "questionary_id": self.questionary.id,
                    "employee_id": self.employee.id,
                }
            )

    def test_evaluator_does_not_see_the_app_menu(self):
        evaluator = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            "bha_menu_evaluator",
        )
        root = self.env.ref(
            "hr_behavioral_assessment.menu_hr_behavioral_assessment_root"
        )
        visible = self.env["ir.ui.menu"].with_user(evaluator)._visible_menu_ids()
        self.assertNotIn(root.id, visible)
        manager = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_manager",
            "bha_menu_manager",
        )
        visible = self.env["ir.ui.menu"].with_user(manager)._visible_menu_ids()
        self.assertIn(root.id, visible)

    def test_profile_cannot_be_edited_by_manager(self):
        self._answer(self.q1, 3)
        self.assessment.action_compute_profile()
        profile = self.assessment.profile_id
        manager = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_manager",
            "bha_manager_profile",
        )
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            profile.with_user(manager).write({"overall_score": 5})

    def test_leader_cannot_read_who_evaluated_him(self):
        leader_user = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            "bha_leader_rule",
        )
        leader = self.env["hr.employee"].create(
            {"name": "Rule Leader", "user_id": leader_user.id}
        )
        member = self.env["hr.employee"].create(
            {"name": "Rule Member", "parent_id": leader.id}
        )
        Assessment = self.env["hr_behavioral_assessment.assessment"]
        upward = Assessment.create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": leader.id,
                "respondent_id": member.id,
                "evaluation_type": "upward",
                "state": "done",
            }
        )
        own = Assessment.create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": leader.id,
                "respondent_id": leader.id,
                "evaluation_type": "self",
                "state": "sent",
            }
        )
        self.assertEqual(own.with_user(leader_user).respondent_id, leader)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            upward.with_user(leader_user).read(["respondent_id"])

    def test_every_internal_user_is_an_evaluator(self):
        user = self.env["res.users"].create(
            {
                "name": "Plain Internal",
                "login": "bha_plain_internal",
                "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        self.assertTrue(
            user.has_group(
                "hr_behavioral_assessment.group_hr_behavioral_assessment_user"
            )
        )
        self.assertFalse(
            user.has_group(
                "hr_behavioral_assessment.group_hr_behavioral_assessment_manager"
            )
        )

    def test_peer_assessments_not_listed_by_name(self):
        target = self.env["hr.employee"].create({"name": "Listed Person"})
        peer = self._peer_assessment(target, 3)
        self.assertNotIn(peer, target.behavioral_direct_assessment_ids)

    def test_manager_can_create_assessment(self):
        manager = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_manager",
            "bha_manager",
        )
        assessment = (
            self.env["hr_behavioral_assessment.assessment"]
            .with_user(manager)
            .create(
                {
                    "questionary_id": self.questionary.id,
                    "employee_id": self.employee.id,
                }
            )
        )
        self.assertTrue(assessment)

    def test_questions_grouped_by_questionary_and_topic(self):
        Question = self.env["hr_behavioral_assessment.question"]
        found = Question.search([("questionary_id", "=", self.questionary.id)])
        self.assertIn(self.q1, found)
        self.assertIn(self.q3, found)
        self.assertEqual(self.q1.topic_weight, self.topic.weight)

    def test_done_and_cancel_actions(self):
        person = self.env["hr.employee"].create({"name": "Done Cancel"})
        assessment = self._new_assessment(person, state="sent")
        assessment.action_done()
        self.assertEqual(assessment.state, "done")
        assessment.action_cancel()
        self.assertEqual(assessment.state, "cancelled")

    def test_older_assessment_is_not_the_last_one(self):
        person = self.env["hr.employee"].create({"name": "Older One"})
        older = self._new_assessment(
            person, state="done", date_done="2026-01-10 10:00:00"
        )
        newer = self._new_assessment(
            person, state="done", date_done="2026-06-10 10:00:00"
        )
        not_last = self.env["hr_behavioral_assessment.assessment"].search(
            [("is_last", "=", False), ("employee_id", "=", person.id)]
        )
        self.assertEqual(not_last, older)
        self.assertTrue(newer.is_last)

    def test_last_assessment_per_employee_and_type(self):
        employee = self.env["hr.employee"].create({"name": "Last Person"})
        Assessment = self.env["hr_behavioral_assessment.assessment"]
        older = Assessment.create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": employee.id,
                "respondent_id": employee.id,
                "evaluation_type": "self",
                "state": "done",
                "date_done": "2026-01-10 10:00:00",
            }
        )
        newer = Assessment.create(
            {
                "questionary_id": self.questionary.id,
                "employee_id": employee.id,
                "respondent_id": employee.id,
                "evaluation_type": "self",
                "state": "done",
                "date_done": "2026-06-10 10:00:00",
            }
        )
        self.assertFalse(older.is_last)
        self.assertTrue(newer.is_last)
        last = Assessment.search(
            [("is_last", "=", True), ("employee_id", "=", employee.id)]
        )
        self.assertEqual(last, newer)

    def test_scale_and_topic_constraints(self):
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["hr_behavioral_assessment.scale"].create(
                {"name": "Bad", "min_value": 4, "max_value": 4}
            )
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["hr_behavioral_assessment.topic"].create(
                {
                    "name": "Negative",
                    "questionary_id": self.questionary.id,
                    "weight": -5,
                }
            )

    def test_profile_without_weights_and_without_answers(self):
        questionary = self.env["hr_behavioral_assessment.questionary"].create(
            {"name": "Zero weight", "scale_id": self.scale.id}
        )
        topic = self.env["hr_behavioral_assessment.topic"].create(
            {"name": "Zero", "questionary_id": questionary.id, "weight": 0}
        )
        question = self.env["hr_behavioral_assessment.question"].create(
            {"text": "Zero question", "topic_id": topic.id}
        )
        person = self.env["hr.employee"].create({"name": "Zero Weight Person"})
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {"questionary_id": questionary.id, "employee_id": person.id}
        )
        self.env["hr_behavioral_assessment.answer"].create(
            {"assessment_id": assessment.id, "question_id": question.id, "value": 4}
        )
        assessment.action_compute_profile()
        self.assertEqual(assessment.profile_id.overall_score, 4.0)
        empty_person = self.env["hr.employee"].create({"name": "Nothing Answered"})
        empty = self.env["hr_behavioral_assessment.assessment"].create(
            {"questionary_id": self.questionary.id, "employee_id": empty_person.id}
        )
        empty.action_compute_profile()
        self.assertEqual(empty.profile_id.overall_score, 0.0)

    @mute_logger("odoo.sql_db")
    def test_question_must_belong_to_topic(self):
        # topic_id is required, so the database rejects a question without one.
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.env["hr_behavioral_assessment.question"].create({"text": "No topic"})

    def test_topic_weights_cannot_exceed_100(self):
        with self.assertRaises(ValidationError):
            self.env["hr_behavioral_assessment.topic"].create(
                {
                    "name": "Too much",
                    "questionary_id": self.questionary.id,
                    "weight": 10,
                }
            )

    def test_explicit_name_is_kept(self):
        person = self.env["hr.employee"].create({"name": "Named Person"})
        assessment = self._new_assessment(person, name="ASSESS/CUSTOM")
        self.assertEqual(assessment.name, "ASSESS/CUSTOM")

    def test_released_domain_for_managers_is_open(self):
        self.assertEqual(released_domain(True), [])
        self.assertEqual(released_domain(False), [("results_released", "=", True)])

    def test_answer_outside_scale_is_rejected(self):
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self._answer(self.q1, 9)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self._answer(self.q1, 0)
        self.assertTrue(self._answer(self.q1, 4))

    @mute_logger("odoo.sql_db")
    def test_one_answer_per_question(self):
        self._answer(self.q1, 3)
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self._answer(self.q1, 2)

    def test_results_released_and_open_by_default(self):
        self.assertTrue(self.assessment.results_released)
        self.assertTrue(self.assessment._is_open())
        self.assertTrue(self.assessment._can_be_sent())
        self.assertEqual(self.assessment._result_period(), (0, ""))

    def test_send_marks_the_assessment_as_sent(self):
        self.assessment.respondent_id = self.employee
        self.assessment.action_send()
        self.assertEqual(self.assessment.state, "sent")
        self.assertTrue(self.assessment.date_sent)

    def test_closed_assessment_refuses_answers(self):
        with patch.object(type(self.assessment), "_is_open", return_value=False):
            with self.assertRaises(UserError), self.env.cr.savepoint():
                self._answer(self.q1, 3)

    def test_closed_assessment_refuses_answer_changes(self):
        answer = self._answer(self.q1, 3)
        answer.write({"value": 4})
        self.assertEqual(answer.value, 4)
        with patch.object(type(self.assessment), "_is_open", return_value=False):
            with self.assertRaises(UserError), self.env.cr.savepoint():
                answer.write({"value": 2})

    def test_allowed_respondent_follows_questionary_jobs(self):
        job = self.env["hr.job"].create({"name": "Allowed Job"})
        holder = self.env["hr.employee"].create({"name": "Holder", "job_id": job.id})
        self.assertTrue(self.questionary._is_allowed_respondent(self.employee))
        self.questionary.job_ids = job
        self.assertTrue(self.questionary._is_allowed_respondent(holder))
        self.assertFalse(self.questionary._is_allowed_respondent(self.employee))

    def test_minimum_group_responses_is_at_least_one(self):
        self.env.company.minimum_group_responses = 0
        self.assertEqual(min_group_responses(self.env), 1)
        self.env.company.minimum_group_responses = 5
        self.assertEqual(min_group_responses(self.env), 5)

    def test_employee_record_lists_only_own_direct_assessments(self):
        user = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            "bha_direct_owner",
        )
        owner = self.env["hr.employee"].create({"name": "Owner", "user_id": user.id})
        mine = self._new_assessment(owner, state="done")
        theirs = self._new_assessment(self.employee, state="done")
        owner.invalidate_recordset()
        self.assertEqual(owner.with_user(user).behavioral_direct_assessment_ids, mine)
        self.employee.invalidate_recordset()
        self.assertFalse(
            self.employee.with_user(user).behavioral_direct_assessment_ids & theirs
        )
        self.assertEqual(
            self.employee.action_view_assessments()["domain"],
            [("employee_id", "=", self.employee.id)],
        )
