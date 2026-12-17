# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def uninstall_hook(env):
    # Without cycles nothing holds results back any more: release what the
    # cycles were still keeping hidden, or nobody could ever see it.
    env["hr_behavioral_assessment.assessment"].sudo().search(
        [("results_released", "=", False)]
    ).write({"results_released": True})
