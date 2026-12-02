#!/bin/bash

export PYTHONPATH=/app/src:${PYTHONPATH:-}
if pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py::test_named_option_groups_combine_in_parameter_order /tests/test_outputs.py::test_option_decorator_accepts_help_group /tests/test_outputs.py::test_hidden_group_options_are_not_displayed_or_left_as_empty_headings /tests/test_outputs.py::test_help_group_validation /tests/test_outputs.py::test_ungrouped_help_output_is_unchanged -rA; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
