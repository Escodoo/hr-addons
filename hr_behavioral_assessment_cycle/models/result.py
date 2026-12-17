# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models, tools


class Result(models.Model):
    """One row per employee, questionary and released cycle, with the averages.

    Read-only SQL view: it only includes concluded assessments of released
    cycles (or of assessments created before cycles existed). The team average
    is hidden below the minimum number of responses.
    """

    _name = "hr_behavioral_assessment.result"
    _description = "Behavioral Assessment Result"
    _auto = False
    _order = "release_date desc, id"

    employee_id = fields.Many2one("hr.employee", readonly=True)
    questionary_id = fields.Many2one(
        "hr_behavioral_assessment.questionary", string="Questionary", readonly=True
    )
    cycle_id = fields.Many2one(
        "hr_behavioral_assessment.cycle", string="Cycle", readonly=True
    )
    release_date = fields.Date(readonly=True)
    self_score = fields.Float(string="Self-assessment", digits=(16, 2), readonly=True)
    manager_score = fields.Float(string="Manager", digits=(16, 2), readonly=True)
    team_score = fields.Float(
        string="Team",
        digits=(16, 2),
        readonly=True,
        help="Hidden below the minimum number of responses set in the " "settings.",
    )
    team_count = fields.Integer(readonly=True)

    def _search(self, *args, **kwargs):
        # The view reads other tables: write their pending changes first.
        self.env.flush_all()
        return super()._search(*args, **kwargs)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    row_number() OVER () AS id,
                    g.employee_id,
                    g.questionary_id,
                    g.cycle_id,
                    g.release_date,
                    g.self_score,
                    g.manager_score,
                    CASE WHEN g.team_count >= g.minimum_responses
                         THEN g.team_score END AS team_score,
                    g.team_count
                FROM (
                    SELECT
                        a.employee_id,
                        a.questionary_id AS questionary_id,
                        a.cycle_id,
                        c.release_date,
                        GREATEST(
                            COALESCE(rc.minimum_group_responses, 1), 1
                        ) AS minimum_responses,
                        AVG(p.overall_score) FILTER (
                            WHERE a.evaluation_type = 'self') AS self_score,
                        AVG(p.overall_score) FILTER (
                            WHERE a.evaluation_type = 'manager') AS manager_score,
                        AVG(p.overall_score) FILTER (
                            WHERE a.evaluation_type = 'upward') AS team_score,
                        COUNT(p.id) FILTER (
                            WHERE a.evaluation_type = 'upward') AS team_count
                    FROM hr_behavioral_assessment_assessment a
                    JOIN hr_behavioral_assessment_profile p ON p.id = a.profile_id
                    LEFT JOIN hr_behavioral_assessment_cycle c ON c.id = a.cycle_id
                    JOIN hr_employee e ON e.id = a.employee_id
                    LEFT JOIN res_company rc ON rc.id = e.company_id
                    WHERE a.state = 'done'
                      AND (a.cycle_id IS NULL OR c.state = 'released')
                    GROUP BY a.employee_id, a.questionary_id, a.cycle_id,
                             c.release_date,
                             rc.minimum_group_responses
                ) g
            )
            """
        )
