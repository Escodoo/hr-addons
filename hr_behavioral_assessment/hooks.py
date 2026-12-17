# Copyright 2026 Escodoo
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    # A fresh install loads the registry before this module's groups exist, so
    # the implied Evaluator group is applied again once the install is done.
    env["res.groups"]._apply_evaluator_implication()
