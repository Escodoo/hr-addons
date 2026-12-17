# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import http
from odoo.http import request

from odoo.addons.hr_behavioral_assessment.models.hr_employee import (
    min_group_responses,
)


class AssessmentPortal(http.Controller):
    def _get_employee(self):
        return (
            request.env["hr.employee"]
            .sudo()
            .search([("user_id", "=", request.env.user.id)], limit=1)
        )

    def _get_assessment(self, assessment_id, employee):
        assessment = (
            request.env["hr_behavioral_assessment.assessment"]
            .sudo()
            .browse(assessment_id)
        )
        if not assessment.exists() or assessment.respondent_id.id != employee.id:
            return None
        return assessment

    @staticmethod
    def _is_closed(assessment):
        return not assessment._is_open()

    @staticmethod
    def _is_filled(question, raw):
        raw = (raw or "").strip()
        if question.type == "objective":
            scale = question.topic_id.questionary_id.scale_id
            in_scale = not scale or scale.min_value <= int(raw) <= scale.max_value
            return raw.isdigit() and in_scale
        return bool(raw)

    def _question_sections(self, assessment, post=None):
        """Group the questions by topic. With ``post``, show the submitted values."""
        answers = {answer.question_id.id: answer for answer in assessment.answer_ids}
        scale = assessment.questionary_id.scale_id
        sections = []
        for topic in assessment.questionary_id.topic_ids:
            rows = []
            for question in topic.question_ids:
                answer = answers.get(question.id)
                row = {
                    "question": question,
                    "selected": answer.value if answer else None,
                    "text": answer.value_text if answer else "",
                    "missing": False,
                }
                if post is not None:
                    raw = post.get(f"answer_{question.id}") or ""
                    row["missing"] = not self._is_filled(question, raw)
                    row["selected"] = int(raw) if raw.strip().isdigit() else None
                    row["text"] = raw
                if question.type == "objective":
                    minimum = scale.min_value if scale else 1
                    maximum = scale.max_value if scale else 4
                    row["values"] = list(range(minimum, maximum + 1))
                rows.append(row)
            sections.append({"topic": topic, "rows": rows})
        return sections

    def _form_values(self, assessment, post=None, error=False, consent_missing=False):
        questionary = assessment.questionary_id
        return {
            "assessment": assessment,
            "sections": self._question_sections(assessment, post),
            "error": error,
            "consent_missing": consent_missing,
            "csrf_token": request.csrf_token(),
            "consent_pending": assessment._consent_pending(),
            "consent_term": questionary.consent_id.content,
            "consent_blocking": questionary.consent_id.blocking,
            "scale_min": questionary.scale_id.min_value if questionary.scale_id else "",
            "scale_max": questionary.scale_id.max_value if questionary.scale_id else "",
            "page_name": "assessment_form",
        }

    @http.route(
        ["/my/assessments", "/my/assessments/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
    )
    def assessments(self, page=1, **kw):
        employee = self._get_employee()
        if not employee:
            return request.render(
                "hr_behavioral_assessment_portal.portal_no_access", {}
            )
        assessments = (
            request.env["hr_behavioral_assessment.assessment"]
            .sudo()
            .search(
                [
                    ("respondent_id", "=", employee.id),
                    ("state", "in", ["sent", "in_progress"]),
                ]
            )
            .filtered(lambda a: a._is_open())
        )
        self_assessments = assessments.filtered(lambda a: a.employee_id == employee)
        manager_assessments = assessments.filtered(
            lambda a: a.employee_id == employee.parent_id
        )
        peer_assessments = assessments - self_assessments - manager_assessments
        values = {
            "assessments": assessments,
            "self_assessments": self_assessments,
            "manager_assessments": manager_assessments,
            "peer_assessments": peer_assessments,
            "employee": employee,
            "page_name": "my_assessments",
        }
        return request.render(
            "hr_behavioral_assessment_portal.portal_my_assessments", values
        )

    @staticmethod
    def _summary_sections(minimum, assessments):
        """Average topic scores of the answers, one section per questionary and period.

        Respondents are never named. A section shows its scores only with at
        least the company minimum of answers, to keep everybody anonymous.
        """
        groups = {}
        for assessment in assessments.filtered(lambda a: a.profile_id):
            groups.setdefault(
                (assessment.questionary_id.id, assessment._result_period()[0]), []
            ).append(assessment)
        sections = []
        for group in groups.values():
            first = group[0]
            enough = len(group) >= minimum
            topics = {}
            for assessment in group:
                for line in assessment.profile_id.profile_topic_ids:
                    entry = topics.setdefault(
                        line.topic_id.id,
                        {
                            "name": line.topic_id.name,
                            "sequence": line.topic_id.sequence,
                            "scores": [],
                        },
                    )
                    entry["scores"].append(line.score)
            rows = []
            if enough:
                for entry in sorted(topics.values(), key=lambda e: e["sequence"]):
                    rows.append(
                        {
                            "name": entry["name"],
                            "score": sum(entry["scores"]) / len(entry["scores"]),
                        }
                    )
            sections.append(
                {
                    "questionary": first.questionary_id.name,
                    "period": first._result_period()[1],
                    "count": len(group),
                    "enough": enough,
                    "rows": rows,
                }
            )
        return sections

    @http.route(
        ["/my/assessments/results"],
        type="http",
        auth="user",
        website=True,
    )
    def assessment_results(self, **kw):
        employee = self._get_employee()
        if not employee:
            return request.render(
                "hr_behavioral_assessment_portal.portal_no_access", {}
            )
        Assessment = request.env["hr_behavioral_assessment.assessment"].sudo()
        # Only finished assessments whose results are released.
        released = [("results_released", "=", True)]
        # The own self-assessment and the manager's evaluation, by name.
        assessments = Assessment.search(
            [
                ("employee_id", "=", employee.id),
                ("evaluation_type", "in", ["self", "manager"]),
                ("state", "=", "done"),
                *released,
            ]
        )
        # Peers and subordinates: averages only, never the names.
        minimum = min_group_responses(request.env, employee.company_id)
        peer_sections = self._summary_sections(
            minimum,
            Assessment.search(
                [
                    ("employee_id", "=", employee.id),
                    ("evaluation_type", "=", "peers"),
                    ("state", "=", "done"),
                    *released,
                ]
            ),
        )
        team_sections = []
        if employee.child_ids:
            team_sections = self._summary_sections(
                minimum,
                Assessment.search(
                    [
                        ("employee_id", "=", employee.id),
                        ("evaluation_type", "=", "upward"),
                        ("state", "=", "done"),
                        *released,
                    ]
                ),
            )
        values = {
            "assessments": assessments,
            "period_names": {a.id: a._result_period()[1] for a in assessments},
            "peer_sections": peer_sections,
            "team_sections": team_sections,
            "is_leader": bool(employee.child_ids),
            "min_responses": minimum,
            "employee": employee,
            "page_name": "my_assessment_results",
        }
        return request.render(
            "hr_behavioral_assessment_portal.portal_my_results", values
        )

    @http.route(
        ["/my/assessments/<int:assessment_id>"],
        type="http",
        auth="user",
        website=True,
    )
    def assessment_form(self, assessment_id, **kw):
        employee = self._get_employee()
        assessment = self._get_assessment(assessment_id, employee)
        if not assessment or self._is_closed(assessment):
            return request.redirect("/my/assessments")
        return request.render(
            "hr_behavioral_assessment_portal.portal_assessment_form",
            self._form_values(assessment),
        )

    @http.route(
        ["/my/assessments/<int:assessment_id>/consent"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def assessment_consent(self, assessment_id, **post):
        employee = self._get_employee()
        assessment = self._get_assessment(assessment_id, employee)
        if not assessment or self._is_closed(assessment):
            return request.redirect("/my/assessments")
        if post.get("accept"):
            assessment._accept_consent()
        return request.redirect(f"/my/assessments/{assessment.id}")

    @http.route(
        ["/my/assessments/<int:assessment_id>/submit"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def assessment_submit(self, assessment_id, **post):
        employee = self._get_employee()
        assessment = self._get_assessment(assessment_id, employee)
        if not assessment or self._is_closed(assessment):
            return request.redirect("/my/assessments")
        # A blocking consent must be accepted before any answer is stored.
        if (
            assessment._consent_pending()
            and assessment.questionary_id.consent_id.blocking
        ):
            return request.render(
                "hr_behavioral_assessment_portal.portal_assessment_form",
                self._form_values(assessment, post=post, consent_missing=True),
            )
        questions = assessment.questionary_id.topic_ids.mapped("question_ids")
        if not all(
            self._is_filled(question, post.get(f"answer_{question.id}"))
            for question in questions
        ):
            # Every question is required: show the form again with what was typed.
            return request.render(
                "hr_behavioral_assessment_portal.portal_assessment_form",
                self._form_values(assessment, post=post, error=True),
            )
        Answer = request.env["hr_behavioral_assessment.answer"].sudo()
        for question in questions:
            raw = (post.get(f"answer_{question.id}") or "").strip()
            vals = (
                {"value": int(raw)}
                if question.type == "objective"
                else {"value_text": raw}
            )
            existing = Answer.search(
                [
                    ("assessment_id", "=", assessment.id),
                    ("question_id", "=", question.id),
                ],
                limit=1,
            )
            if existing:
                existing.write(vals)
            else:
                Answer.create(
                    {
                        "assessment_id": assessment.id,
                        "question_id": question.id,
                        **vals,
                    }
                )
        assessment.action_compute_profile()
        return request.redirect("/my/assessments")
