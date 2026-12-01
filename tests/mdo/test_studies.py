"""Exploration, two-phase optimisation and stored studies (INC2-008)."""

from __future__ import annotations

import numpy as np
import pytest
from gemseo import compute_doe
from scipy.stats import qmc

from predim_vtol.aircraft import Project
from predim_vtol.api import evaluate_two_phase
from predim_vtol.mdo import Parameter
from predim_vtol.mdo import PresizingDiscipline
from predim_vtol.mdo.discipline import OUTPUTS_TWO_PHASE
from predim_vtol.mdo.explore import design_size
from predim_vtol.mdo.explore import doe_settings
from predim_vtol.mdo.explore import explore
from predim_vtol.mdo.explore import pareto_mask
from predim_vtol.mdo.explore import study_from_optimisation
from predim_vtol.mdo.optimise import optimise
from predim_vtol.mdo.parameters import build_design_space
from predim_vtol.mdo.parameters import expand_overrides
from predim_vtol.mdo.studies import StudyStore

BATTERY = Parameter("battery_mass_g", "battery.mass_g", "float", 400.0, 1200.0)


def test_two_phase_discipline_matches_api():
    base = Project.template("multicopter")
    disc = PresizingDiscipline(base, [BATTERY])
    assert set(disc.output_grammar.names) == set(OUTPUTS_TWO_PHASE)
    out = disc.execute({"battery_mass_g": np.array([900.0])})
    ref = evaluate_two_phase(base.with_overrides({"battery.mass_g": 900.0}))
    assert out["flight_time_v2"][0] == pytest.approx(ref.cruise[1].flight_time_s)
    assert out["hover_power"][0] == pytest.approx(ref.hover.battery_power_w)


def test_propeller_choice_sets_id_diameter_and_pitch():
    overrides = expand_overrides({
        "propulsion_units.lift.propeller": "tmotor-p12x4",
        "battery.mass_g": 700,
    })
    assert overrides == {
        "propulsion_units.lift.propeller_id": "tmotor-p12x4",
        "propulsion_units.lift.prop_diameter_in": 12.0,
        "propulsion_units.lift.prop_pitch_in": 4.0,
        "battery.mass_g": 700,
    }


def test_doe_settings():
    v = [
        BATTERY,
        Parameter("d", "propulsion_units.lift.prop_diameter_in", "float", 11.0, 13.0),
    ]
    algo, settings = doe_settings(v, "lhs", 10, seed=1)
    lhs = compute_doe(build_design_space(v), algo_name=algo, **settings)
    assert lhs.shape == (10, 2)
    assert np.all(lhs[:, 0] >= 400)
    assert np.all(lhs[:, 1] <= 13)
    assert np.array_equal(
        lhs, compute_doe(build_design_space(v), algo_name=algo, **settings)
    )
    # Same points as the exploration of version 0.3 (scipy.stats.qmc, seed 1).
    unit = qmc.LatinHypercube(d=2, seed=1).random(10)
    np.testing.assert_allclose(lhs, [400.0, 11.0] + unit * [800.0, 2.0])
    algo, settings = doe_settings(v, "full_factorial", 9)
    assert compute_doe(build_design_space(v), algo_name=algo, **settings).shape == (
        9,
        2,
    )
    assert doe_settings(v, "full_factorial", 20)[1] == {"levels": [4, 4]}
    assert design_size(v, "full_factorial", 20) == 16
    assert design_size(v, "lhs", 20) == 20
    assert design_size([], "lhs", 20) == 1
    with pytest.raises(ValueError, match="Unknown design"):
        doe_settings(v, "sobol", 10)


def test_exploration_progress_invalid_combination_and_choices_only():
    project = Project.template("multicopter")
    motor = project.propulsion_units["lift"].motor_id
    calls = []
    study = explore(
        project,
        [BATTERY],
        {"propulsion_units.lift.motor_id": [motor, "no-such-motor"]},
        method="full_factorial",
        n_samples=3,
        progress=lambda i, t: calls.append((i, t)),
    )
    assert [p["battery_mass_g"] for p in study.points] == [400.0, 800.0, 1200.0] * 2
    assert [i for i, _ in calls] == [0, 1, 2]
    assert {t for _, t in calls} == {6}
    good, bad = study.points[:3], study.points[3:]
    assert all(p["error"] == "" and "flight_time_v1" in p for p in good)
    assert all("no-such-motor" in p["error"] and p["feasible"] == 0.0 for p in bad)
    only = explore(project, [], {"battery.n_series": [4, 6]})
    assert [p["battery.n_series"] for p in only.points] == [4, 6]
    assert all(p["error"] == "" and p["flight_time_v1"] > 0 for p in only.points)


def test_exploration_saved_and_reloaded(tmp_path):
    study = explore(
        Project.template("multicopter"),
        [BATTERY],
        {
            "battery.n_series": [4, 6],
            "propulsion_units.lift.propeller": ["tmotor-p12x4", "tmotor-p13x4.4"],
        },
        n_samples=5,
        name="quad battery",
    )
    assert len(study.points) == 20
    assert all("flight_time_v2" in p for p in study.points)
    mask = pareto_mask(study.points, [("flight_time_v2", True), ("mass_total", False)])
    front = [p for p, m in zip(study.points, mask, strict=False) if m]
    for p in front:  # non-dominated
        assert not any(
            q["flight_time_v2"] >= p["flight_time_v2"]
            and q["mass_total"] <= p["mass_total"]
            and (
                q["flight_time_v2"] > p["flight_time_v2"]
                or q["mass_total"] < p["mass_total"]
            )
            for q in study.points
            if q.get("feasible")
        )
    store = StudyStore(tmp_path)
    store.save(study)
    store.save(study)  # same second: a unique second folder
    listing = store.list()
    assert len(listing) == 2
    assert len({s["id"] for s in listing}) == 2
    assert listing[0]["points"] == 20
    again = StudyStore(tmp_path).load(listing[0]["id"])
    assert [p["flight_time_v2"] for p in again.points] == pytest.approx(
        [p["flight_time_v2"] for p in study.points], nan_ok=True
    )
    assert again.points[0]["propulsion_units.lift.propeller"] in (
        "tmotor-p12x4",
        "tmotor-p13x4.4",
    )
    assert {"tool_version", "test_data_hash", "motor_database_hash", "date"} <= set(
        again.metadata
    )
    assert not StudyStore.data_changed(again)
    store.rename(listing[0]["id"], "renamed")
    assert store.load(listing[0]["id"]).name == "renamed"
    store.delete(listing[1]["id"])
    assert len(store.list()) == 1


def test_two_phase_optimisation_and_study(tmp_path):
    project = Project.template("multicopter")
    summary = optimise(
        project,
        [BATTERY],
        objective="flight_time_v2",
        algo="COBYQA",
        max_iter=8,
        max_sd_rel=0.05,
    )
    run = summary.runs[0]
    assert "margin_motor_power" in run.constraints
    assert "margin_sd" in run.constraints
    start = evaluate_two_phase(project).cruise[1].flight_time_s
    assert run.outputs["flight_time_v2"] >= start
    study = study_from_optimisation(
        summary, project, [BATTERY], {}, run.constraints, "COBYQA", 8
    )
    StudyStore(tmp_path).save(study)
    applied = project.with_overrides(expand_overrides(study.summary["best_overrides"]))
    assert evaluate_two_phase(applied).cruise[1].flight_time_s == pytest.approx(
        run.outputs["flight_time_v2"]
    )
