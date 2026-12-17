# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from odoo.addons.hr_behavioral_assessment_cycle.hooks import uninstall_hook


class TestAssessmentCycle(TransactionCase):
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

    def _make_user(self, group_xmlid, login):
        group = self.env.ref(group_xmlid)
        return self.env["res.users"].create(
            {
                "name": login,
                "login": login,
                "groups_id": [(6, 0, [group.id, self.env.ref("base.group_user").id])],
            }
        )

    def _cycle_assessment(self, evaluation_type, respondent, score):
        cycle = self.env["hr_behavioral_assessment.cycle"].search(
            [("name", "=", "Lifecycle cycle")], limit=1
        ) or self.env["hr_behavioral_assessment.cycle"].create(
            {
                "name": "Lifecycle cycle",
                "questionary_ids": [(6, 0, [self.questionary.id])],
            }
        )
        assessment = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "cycle_id": cycle.id,
                "employee_id": self.employee.id,
                "respondent_id": respondent.id,
                "evaluation_type": evaluation_type,
                "state": "sent",
            }
        )
        return cycle, assessment

    def _new_assessment(self, employee, **vals):
        values = {
            "questionary_id": self.questionary.id,
            "employee_id": employee.id,
            "respondent_id": employee.id,
            "evaluation_type": "self",
        }
        values.update(vals)
        return self.env["hr_behavioral_assessment.assessment"].create(values)

    def test_adherence_value_per_state(self):
        Assessment = self.env["hr_behavioral_assessment.assessment"]
        base = {
            "questionary_id": self.questionary.id,
            "employee_id": self.employee.id,
            "respondent_id": self.employee.id,
        }
        done = Assessment.create(dict(base, state="done"))
        sent = Assessment.create(dict(base, state="sent"))
        draft = Assessment.create(dict(base, state="draft"))
        self.assertEqual(done.adherence, 100.0)
        self.assertEqual(sent.adherence, 0.0)
        self.assertFalse(draft.adherence)

    def test_released_cycle_cannot_change(self):
        respondent = self.env["hr.employee"].create({"name": "Cycle Respondent"})
        cycle, assessment = self._cycle_assessment("peers", respondent, 3)
        self.env["hr_behavioral_assessment.answer"].create(
            {"assessment_id": assessment.id, "question_id": self.q1.id, "value": 3}
        )
        cycle.action_close()
        self.assertEqual(cycle.state, "closed")
        with self.assertRaises(UserError):
            self.env["hr_behavioral_assessment.answer"].create(
                {"assessment_id": assessment.id, "question_id": self.q2.id, "value": 2}
            )
        cycle.action_release()
        self.assertEqual(cycle.state, "released")
        self.assertTrue(cycle.release_date)
        with self.assertRaises(UserError):
            assessment.write({"state": "cancelled"})
        with self.assertRaises(UserError):
            assessment.action_compute_profile()

    def test_results_visible_to_evaluator_only_after_release(self):
        leader_user = self._make_user(
            "hr_behavioral_assessment.group_hr_behavioral_assessment_user",
            "bha_cycle_leader",
        )
        leader = self.env["hr.employee"].create(
            {"name": "Cycle Leader", "user_id": leader_user.id}
        )
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {"name": "Visibility cycle"}
        )
        own = self.env["hr_behavioral_assessment.assessment"].create(
            {
                "questionary_id": self.questionary.id,
                "cycle_id": cycle.id,
                "employee_id": leader.id,
                "respondent_id": leader.id,
                "evaluation_type": "self",
                "state": "sent",
            }
        )
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            own.with_user(leader_user).read(["respondent_id"])
        cycle.write({"state": "closed"})
        cycle.action_release()
        self.assertEqual(own.with_user(leader_user).respondent_id, leader)

    def test_results_table_after_release(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {"name": "Table cycle", "questionary_ids": [(6, 0, [self.questionary.id])]}
        )
        Assessment = self.env["hr_behavioral_assessment.assessment"]
        Profile = self.env["hr_behavioral_assessment.profile"]

        def make(person, evaluation_type, respondent, score):
            assessment = Assessment.create(
                {
                    "questionary_id": self.questionary.id,
                    "cycle_id": cycle.id,
                    "employee_id": person.id,
                    "respondent_id": respondent.id,
                    "evaluation_type": evaluation_type,
                    "state": "done",
                }
            )
            assessment.profile_id = Profile.create(
                {"assessment_id": assessment.id, "overall_score": score}
            )

        few = self.env["hr.employee"].create({"name": "Few Team"})
        full = self.env["hr.employee"].create({"name": "Full Team"})
        make(few, "self", few, 4)
        make(few, "upward", self.env["hr.employee"].create({"name": "Few A"}), 2)
        make(few, "upward", self.env["hr.employee"].create({"name": "Few B"}), 4)
        make(full, "self", full, 4)
        for name, score in [("Full A", 2), ("Full B", 4), ("Full C", 3)]:
            make(full, "upward", self.env["hr.employee"].create({"name": name}), score)
        cycle.action_close()
        cycle.action_release()

        few.invalidate_recordset()
        row = few.behavioral_result_ids
        self.assertEqual(len(row), 1)
        self.assertAlmostEqual(row.self_score, 4.0, places=2)
        self.assertEqual(row.team_count, 2)
        self.assertFalse(row.team_score)

        full.invalidate_recordset()
        row = full.behavioral_result_ids
        self.assertEqual(row.team_count, 3)
        self.assertAlmostEqual(row.team_score, 3.0, places=2)

    def test_cycle_adherence_per_questionary(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {
                "name": "Adherence cycle",
                "questionary_ids": [(6, 0, [self.questionary.id])],
            }
        )
        Assessment = self.env["hr_behavioral_assessment.assessment"]
        for index, state in enumerate(["done", "sent"]):
            member = self.env["hr.employee"].create({"name": f"Adh {index}"})
            Assessment.create(
                {
                    "questionary_id": self.questionary.id,
                    "employee_id": member.id,
                    "respondent_id": member.id,
                    "evaluation_type": "self",
                    "cycle_id": cycle.id,
                    "state": state,
                }
            )
        cycle.invalidate_recordset()
        self.assertIn("50.0", cycle.adherence_html)
        self.assertEqual(cycle.adherence_rate, 50.0)
        self.assertIn(self.questionary.name, cycle.adherence_html)

    def test_closed_cycle_blocks_answers(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {"name": "Closed later", "questionary_ids": [(6, 0, [self.questionary.id])]}
        )
        person = self.env["hr.employee"].create({"name": "Closed Person"})
        assessment = self._new_assessment(person, cycle_id=cycle.id, state="sent")
        answer = self.env["hr_behavioral_assessment.answer"].create(
            {"assessment_id": assessment.id, "question_id": self.q1.id, "value": 1}
        )
        cycle.sudo().write({"state": "closed"})
        with self.assertRaises(UserError):
            answer.write({"value": 2})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.env["hr_behavioral_assessment.answer"].create(
                {"assessment_id": assessment.id, "question_id": self.q3.id, "value": 1}
            )

    def test_cycle_actions_and_state_checks(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {"name": "Actions", "questionary_ids": [(6, 0, [self.questionary.id])]}
        )
        result = cycle.action_view_adherence()
        self.assertEqual(result["res_model"], "hr_behavioral_assessment.assessment")
        self.assertEqual(result["domain"][0], ("cycle_id", "=", cycle.id))
        person = self.env["hr.employee"].create({"name": "No Mail"})
        self._new_assessment(person, cycle_id=cycle.id, state="draft")
        notice = cycle.action_send_drafts()
        self.assertIn("params", notice)
        cycle.sudo().write({"state": "closed"})
        with self.assertRaises(UserError):
            cycle.action_generate_assessments()
        with self.assertRaises(UserError):
            cycle.action_send_drafts()

    def test_pairs_for_each_evaluation_type(self):
        self.questionary.write(
            {
                "evaluate_self": True,
                "evaluate_manager": True,
                "evaluate_upward": True,
                "evaluate_peers": True,
            }
        )
        Employee = self.env["hr.employee"]
        manager = Employee.create({"name": "Pair Manager"})
        member = Employee.create({"name": "Pair Member", "parent_id": manager.id})
        peer = Employee.create({"name": "Pair Peer", "parent_id": manager.id})
        pairs = self.questionary._evaluation_pairs()
        self.assertIn((member, member, "self"), pairs)
        self.assertIn((member, manager, "manager"), pairs)
        self.assertIn((manager, member, "upward"), pairs)
        self.assertIn((member, peer, "peers"), pairs)

    def test_cycle_adherence_column_and_html(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {
                "name": "Adherence column",
                "questionary_ids": [(6, 0, [self.questionary.id])],
            }
        )
        person = self.env["hr.employee"].create({"name": "Column Person"})
        self._new_assessment(person, cycle_id=cycle.id, state="done")
        cycle.invalidate_recordset()
        self.assertEqual(cycle.adherence_rate, 100.0)
        self.assertIn("100.0", cycle.adherence_html)

    def test_send_drafts_mails_sendable_drafts(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {"name": "Send drafts", "questionary_ids": [(6, 0, [self.questionary.id])]}
        )
        respondent = self.env["hr.employee"].create(
            {"name": "Draft Respondent", "work_email": "draft@example.com"}
        )
        draft = self._new_assessment(
            respondent, cycle_id=cycle.id, respondent_id=respondent.id, state="draft"
        )
        result = cycle.action_send_drafts()
        self.assertIn("params", result)
        self.assertEqual(draft.state, "sent")

    def test_cycle_without_questionary_and_assessment_count(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {"name": "Empty cycle"}
        )
        self.assertIn("<p>", cycle.adherence_html)
        person = self.env["hr.employee"].create({"name": "Counted Person"})
        self._new_assessment(person, cycle_id=cycle.id, state="sent")
        cycle.invalidate_recordset()
        self.assertEqual(cycle.assessment_count, 1)

    def test_pairs_skip_employee_without_manager(self):
        self.questionary.write({"evaluate_manager": True, "evaluate_peers": True})
        loner = self.env["hr.employee"].create({"name": "No Manager At All"})
        pairs = self.questionary._evaluation_pairs()
        self.assertFalse([pair for pair in pairs if pair[0] == loner])

    def test_pairs_respect_each_flag(self):
        self.questionary.write(
            {
                "evaluate_self": True,
                "evaluate_manager": False,
                "evaluate_upward": False,
                "evaluate_peers": False,
            }
        )
        Employee = self.env["hr.employee"]
        manager = Employee.create({"name": "Flag Manager"})
        member = Employee.create({"name": "Flag Member", "parent_id": manager.id})
        pairs = self.questionary._evaluation_pairs()
        self.assertIn((member, member, "self"), pairs)
        self.assertFalse([pair for pair in pairs if pair[2] != "self"])

    def test_generate_assessments_by_type(self):
        analyst = self.env["hr.job"].create({"name": "Analyst Gen"})
        manager_job = self.env["hr.job"].create({"name": "Manager Gen"})
        boss = self.env["hr.employee"].create(
            {"name": "Boss Gen", "job_id": manager_job.id}
        )
        ana1 = self.env["hr.employee"].create(
            {"name": "Ana One", "job_id": analyst.id, "parent_id": boss.id}
        )
        ana2 = self.env["hr.employee"].create(
            {"name": "Ana Two", "job_id": analyst.id, "parent_id": boss.id}
        )
        questionary = self.env["hr_behavioral_assessment.questionary"].create(
            {
                "name": "Analysts",
                "scale_id": self.scale.id,
                "job_ids": [(6, 0, [analyst.id])],
                "evaluate_self": True,
                "evaluate_manager": True,
                "evaluate_upward": True,
                "evaluate_peers": True,
            }
        )
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {"name": "Test cycle", "questionary_ids": [(6, 0, [questionary.id])]}
        )
        cycle.action_generate_assessments()
        Assessment = self.env["hr_behavioral_assessment.assessment"]
        ours = (boss | ana1 | ana2).ids
        created = Assessment.search(
            [("questionary_id", "=", questionary.id), ("employee_id", "in", ours)]
        )
        got = {
            (a.employee_id.id, a.respondent_id.id, a.evaluation_type) for a in created
        }
        # Boss cannot answer (job not allowed), so manager/self-for-boss are skipped.
        expected = {
            (ana1.id, ana1.id, "self"),
            (ana2.id, ana2.id, "self"),
            (ana1.id, boss.id, "manager"),
            (ana2.id, boss.id, "manager"),
            (boss.id, ana1.id, "upward"),
            (boss.id, ana2.id, "upward"),
            (ana1.id, ana2.id, "peers"),
            (ana2.id, ana1.id, "peers"),
        }
        expected -= {
            (ana1.id, boss.id, "manager"),
            (ana2.id, boss.id, "manager"),
        }
        self.assertEqual(got, expected)
        total = Assessment.search_count([("questionary_id", "=", questionary.id)])
        cycle.action_generate_assessments()
        self.assertEqual(
            Assessment.search_count([("questionary_id", "=", questionary.id)]), total
        )

    def test_results_table_uses_company_minimum(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create(
            {
                "name": "Minimum cycle",
                "questionary_ids": [(6, 0, [self.questionary.id])],
            }
        )
        person = self.env["hr.employee"].create({"name": "Minimum Person"})
        for index in range(4):
            member = self.env["hr.employee"].create({"name": f"Min Member {index}"})
            assessment = self._new_assessment(
                person,
                cycle_id=cycle.id,
                respondent_id=member.id,
                evaluation_type="upward",
                state="done",
            )
            assessment.profile_id = self.env["hr_behavioral_assessment.profile"].create(
                {"assessment_id": assessment.id, "overall_score": 3}
            )
        cycle.action_close()
        cycle.action_release()
        Result = self.env["hr_behavioral_assessment.result"]
        self.env.company.minimum_group_responses = 5
        row = Result.search([("employee_id", "=", person.id)])
        self.assertEqual(row.team_count, 4)
        self.assertFalse(row.team_score)
        self.env.company.minimum_group_responses = 4
        Result.invalidate_model()
        row = Result.search([("employee_id", "=", person.id)])
        self.assertAlmostEqual(row.team_score, 3.0, places=2)

    def test_results_released_follows_cycle(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create({"name": "Release"})
        person = self.env["hr.employee"].create({"name": "Release Person"})
        without_cycle = self._new_assessment(person, state="sent")
        in_cycle = self._new_assessment(person, cycle_id=cycle.id, state="sent")
        self.assertTrue(without_cycle.results_released)
        self.assertEqual(without_cycle._result_period(), (0, ""))
        self.assertFalse(in_cycle.results_released)
        self.assertTrue(in_cycle._is_open())
        self.assertEqual(in_cycle._result_period(), (cycle.id, "Release"))
        cycle.action_close()
        self.assertFalse(in_cycle._is_open())
        self.assertFalse(in_cycle.results_released)
        cycle.action_release()
        self.assertTrue(in_cycle.results_released)
        self.assertTrue(without_cycle.results_released)

    def test_uninstall_releases_what_the_cycle_held_back(self):
        cycle = self.env["hr_behavioral_assessment.cycle"].create({"name": "Held"})
        person = self.env["hr.employee"].create({"name": "Held Person"})
        held = self._new_assessment(person, cycle_id=cycle.id, state="sent")
        self.assertFalse(held.results_released)
        uninstall_hook(self.env)
        held.invalidate_recordset()
        self.assertTrue(held.results_released)

    def test_generated_assessment_keeps_its_identity_fields_readonly(self):
        arch = self.env["hr_behavioral_assessment.assessment"].get_view(
            view_type="form"
        )["arch"]
        self.assertIn("state != 'draft' or cycle_id", arch)
