"""Exploration of configurations: design of experiments × categorical choices (INC2-008, REQ-MDO-007).

Each combination of the categorical choices is an outer-loop iteration; its design of
experiments on the continuous variables is a GEMSEO ``DOEScenario`` (INC4-003): Latin
hypercube (SciPy, same points as ``scipy.stats.qmc.LatinHypercube`` with the seed) or full
factorial (pyDOE, the first variable varying fastest). A failed point has NaN outputs and
``feasible = 0``; a combination that cannot be built gives its points with the error.
"""

from __future__ import annotations

import itertools
import time
from dataclasses import asdict
from typing import TYPE_CHECKING
from typing import Any

import numpy as np
from gemseo import compute_doe
from gemseo import create_scenario

from predim_vtol.mdo.discipline import OUTPUTS
from predim_vtol.mdo.discipline import PresizingDiscipline
from predim_vtol.mdo.parameters import build_design_space
from predim_vtol.mdo.parameters import expand_overrides
from predim_vtol.mdo.studies import Study
from predim_vtol.mdo.studies import StudyDefinition
from predim_vtol.mdo.studies import reproducibility_metadata

if TYPE_CHECKING:
    from collections.abc import Callable

    from predim_vtol.aero.base import AeroBackend
    from predim_vtol.aircraft import Project
    from predim_vtol.mdo.parameters import Parameter


DOE_ALGORITHMS = {"lhs": "LHS", "full_factorial": "PYDOE_FULLFACT"}
"""GEMSEO DOE algorithm of each design of experiments of the GUI."""


def doe_settings(
    variables: list[Parameter], method: str, n: int, seed: int = 0
) -> tuple[str, dict[str, Any]]:
    """The GEMSEO DOE algorithm and its settings for a design of experiments.

    Args:
        variables: The continuous variables.
        method: ``lhs`` (Latin hypercube of ``n`` points, SciPy, ``seed``) or
            ``full_factorial`` (``max(2, round(n ** (1 / d)))`` levels per variable).
        n: The number of points asked.
        seed: The seed of the Latin hypercube.

    Raises:
        ValueError: When the method is unknown.
    """
    if method == "lhs":
        return DOE_ALGORITHMS[method], {"n_samples": n, "seed": seed}
    if method == "full_factorial":
        levels = max(2, round(n ** (1.0 / max(len(variables), 1))))
        return DOE_ALGORITHMS[method], {"levels": [levels] * len(variables)}
    msg = f"Unknown design of experiments '{method}' (lhs or full_factorial)."
    raise ValueError(msg)


def design_size(variables: list[Parameter], method: str, n: int) -> int:
    """The number of points of a design of experiments (1 without variable)."""
    if not variables:
        return 1
    settings = doe_settings(variables, method, n)[1]
    if "levels" in settings:
        return int(np.prod(settings["levels"]))
    return settings["n_samples"]


def _point(variables: list[Parameter], x: np.ndarray, outputs: dict) -> dict[str, Any]:
    values = {v.name: float(xi) for v, xi in zip(variables, x, strict=True)}
    return {
        **values,
        **{k: float(np.ravel(v)[0]) for k, v in outputs.items() if k not in values},
        "error": "",
    }


def _run_doe(
    disc: PresizingDiscipline,
    variables: list[Parameter],
    algo: str,
    settings: dict[str, Any],
    on_point: Callable[[], None],
    done: list[dict[str, Any]],
) -> None:
    """Evaluate the design with a GEMSEO ``DOEScenario``; the points go to ``done`` in the
    order of evaluation (also when the scenario stops on an error)."""
    if not variables:
        on_point()
        done.append(_point([], np.zeros(0), disc.execute()))
        return
    objective, *observables = OUTPUTS
    scenario = create_scenario(
        [disc],
        objective,  # any output: a DOE does not optimise
        build_design_space(variables),
        scenario_type="DOE",
        formulation_name="DisciplinaryOpt",
    )
    for name in observables:
        scenario.add_observable(name)
    database = scenario.formulation.optimization_problem.database
    database.add_new_iter_listener(lambda _x: on_point())
    try:
        scenario.execute(algo_name=algo, **settings)
    finally:
        for key in database.keys():  # noqa: SIM118 - insertion order of a Database
            x = key.unwrap()
            outputs = {k: database.get_function_value(k, x) for k in OUTPUTS}
            if all(v is not None for v in outputs.values()):
                done.append(_point(variables, x, outputs))


def pareto_mask(
    points: list[dict[str, Any]], objectives: list[tuple[str, bool]]
) -> np.ndarray:
    """Non-dominated feasible points for objectives given as (output, maximised)."""
    values = np.array(
        [
            [
                (p.get(k) if p.get(k) is not None else np.nan) * (1 if maximise else -1)
                for k, maximise in objectives
            ]
            for p in points
        ],
        dtype=float,
    )
    ok = np.array([bool(p.get("feasible")) for p in points]) & np.all(
        np.isfinite(values), axis=1
    )
    mask = np.zeros(len(points), dtype=bool)
    for i in np.flatnonzero(ok):
        others = values[ok]
        dominated = np.any(
            np.all(others >= values[i], axis=1) & np.any(others > values[i], axis=1)
        )
        mask[i] = not dominated
    return mask


def explore(
    project: Project,
    variables: list[Parameter],
    choices: dict[str, list] | None = None,
    method: str = "lhs",
    n_samples: int = 20,
    seed: int = 0,
    backend: AeroBackend | None = None,
    name: str = "exploration",
    progress: Callable[[int, int], None] | None = None,
) -> Study:
    """Evaluate every design point for every combination of the categorical choices.

    Returns:
        The study (not saved): one point per evaluation with the choice, the variables, the
        discipline outputs and the error message of a failed point.
    """
    choices = choices or {}
    combos = list(itertools.product(*choices.values())) or [()]
    algo, settings = doe_settings(variables, method, n_samples, seed)
    n_points = design_size(variables, method, n_samples)
    total, counter = len(combos) * n_points, [0]

    def on_point() -> None:
        if progress is not None:
            progress(min(counter[0], total - 1), total)
        counter[0] += 1

    points = []
    start = time.perf_counter()
    for i, combo in enumerate(combos):
        choice = dict(zip(choices, combo, strict=False))
        done: list[dict[str, Any]] = []
        disc = None
        try:
            disc = PresizingDiscipline(
                project.with_overrides(expand_overrides(choice)),
                variables,
                backend=backend,
            )
            _run_doe(disc, variables, algo, settings, on_point, done)
        except Exception as error:  # ruff: ignore[blind-except]  (an invalid combination must not stop the study)
            design = (
                compute_doe(build_design_space(variables), algo_name=algo, **settings)
                if variables
                else np.zeros((1, 0))
            )
            done.extend(
                {
                    **{v.name: float(xi) for v, xi in zip(variables, x, strict=True)},
                    "feasible": 0.0,
                    "error": str(error),
                }
                for x in design[len(done) :]
            )
            counter[0] = (i + 1) * n_points
        finally:
            if disc is not None:
                disc.close()
        points += [{**choice, **p} for p in done]
    definition = StudyDefinition(
        "exploration",
        name,
        "two_phase",
        [asdict(v) | {"mapping": None} for v in variables],
        choices,
        doe=method,
        n_samples=n_samples,
        seed=seed,
    )
    feasible = sum(bool(p.get("feasible")) for p in points)
    seconds = time.perf_counter() - start
    return Study(
        definition,
        project.to_dict(),
        points,
        {"points": len(points), "feasible": feasible},
        reproducibility_metadata(project, seconds),
    )


def study_from_optimisation(
    summary: Any,
    project: Project,
    variables: list[Parameter],
    choices: dict[str, list],
    constraints: list[str],
    algorithm: str,
    max_iter: int,
    name: str = "optimisation",
    max_sd_rel: float | None = None,
) -> Study:
    """Turn an ``OptimisationSummary`` into a study: one point per discrete choice (its optimum)."""
    points = [
        {
            **r.choice,
            **r.x,
            **r.outputs,
            "feasible": float(r.feasible),
            "evaluations": len(r.history),
            "history": r.history,
            "constraints_applied": r.constraints,
            "error": r.error,
        }
        for r in summary.runs
    ]
    best = summary.best
    definition = StudyDefinition(
        "optimisation",
        name,
        "two_phase",
        [asdict(v) | {"mapping": None} for v in variables],
        choices,
        summary.objective,
        list(constraints),
        algorithm,
        max_iter,
        max_sd_rel=max_sd_rel,
    )
    return Study(
        definition,
        project.to_dict(),
        points,
        {
            "objective": summary.objective,
            "maximize": summary.maximize,
            "best_choice": best.choice if best else None,
            "best_x": best.x if best else None,
            "best_overrides": summary.best_overrides(variables) if best else None,
        },
        reproducibility_metadata(project, summary.seconds),
    )
