"""The hidden tests. Run with the engine under test on PYTHONPATH."""

from __future__ import annotations

import cases
import random_cases
import work_cases
from harness import run_all


def test_01_values_facets() -> None:
    run_all(cases.test_01())


def test_02_tree_facets() -> None:
    run_all(cases.test_02())


def test_03_range_facets() -> None:
    run_all(cases.test_03())


def test_04_distinct() -> None:
    run_all(cases.test_04())


def test_05_selections() -> None:
    run_all(cases.test_05())


def test_06_facets_and_the_index() -> None:
    run_all(cases.test_06())


def test_07_clauses() -> None:
    run_all(cases.test_07())


def test_08_marks() -> None:
    run_all(cases.test_08())


def test_09_choice_of_cores() -> None:
    run_all(cases.test_09())


def test_10_fragments_and_render() -> None:
    run_all(cases.test_10())


def test_11_errors_and_old_interface() -> None:
    run_all(cases.test_11())


def test_12_work_of_facets() -> None:
    run_all(work_cases.test_12())


def test_13_work_of_marks() -> None:
    run_all(work_cases.test_13())


def test_14_work_of_cores() -> None:
    run_all(work_cases.test_14())


def test_15_random_programs() -> None:
    run_all(random_cases.test_15())
