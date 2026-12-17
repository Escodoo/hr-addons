# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.tools import float_compare


class Profile(models.Model):
    _name = "hr_behavioral_assessment.profile"
    _description = "Assessment Profile"
    _order = "id desc"

    assessment_id = fields.Many2one(
        "hr_behavioral_assessment.assessment",
        required=True,
        ondelete="cascade",
    )
    profile_topic_ids = fields.One2many(
        "hr_behavioral_assessment.profile.topic",
        "profile_id",
        string="Topic Scores",
    )
    overall_score = fields.Float(digits=(16, 2), readonly=True)

    def compute_scores(self):
        """Compute each topic's score and the overall score from the answers.

        A topic's score is the average of its answers (inverted questions are
        flipped within the scale first). The overall score is the average of
        the topic scores weighted by each topic's weight (%). Topics without
        answers are left out of both averages.
        """
        self.ensure_one()
        assessment = self.assessment_id
        questionary = assessment.questionary_id
        scale = questionary.scale_id
        answers = {
            answer.question_id.id: answer.value for answer in assessment.answer_ids
        }
        lines = []
        scored = []  # (topic score, topic weight)
        for topic in questionary.topic_ids:
            values = []
            for question in topic.question_ids.filtered(
                lambda q: q.type == "objective"
            ):
                value = answers.get(question.id)
                if value is None or value is False:
                    continue
                if question.inverted and scale:
                    value = scale.min_value + scale.max_value - value
                values.append(value)
            if not values:
                continue
            score = sum(values) / len(values)
            lines.append(
                (
                    0,
                    0,
                    {
                        "topic_id": topic.id,
                        "score": score,
                    },
                )
            )
            scored.append((score, topic.weight))
        total_weight = sum(weight for _score, weight in scored)
        if float_compare(total_weight, 0.0, precision_digits=2) > 0:
            overall = sum(score * weight for score, weight in scored) / total_weight
        elif scored:
            overall = sum(score for score, _weight in scored) / len(scored)
        else:
            overall = 0.0
        # Clear the previous lines so recomputing does not duplicate them.
        self.write(
            {
                "profile_topic_ids": [(5, 0, 0)] + lines,
                "overall_score": overall,
            }
        )


class ProfileTopic(models.Model):
    _name = "hr_behavioral_assessment.profile.topic"
    _description = "Profile Topic Score"
    _rec_name = "topic_id"
    _order = "topic_id"

    profile_id = fields.Many2one(
        "hr_behavioral_assessment.profile",
        required=True,
        ondelete="cascade",
    )
    topic_id = fields.Many2one(
        "hr_behavioral_assessment.topic",
        required=True,
        ondelete="cascade",
    )
    score = fields.Float(digits=(16, 2))
    assessment_id = fields.Many2one(
        related="profile_id.assessment_id", string="Assessment"
    )
    evaluation_type = fields.Selection(
        related="profile_id.assessment_id.evaluation_type"
    )
