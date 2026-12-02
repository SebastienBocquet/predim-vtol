---
id: INC4-003
title: Exploration through a GEMSEO DOEScenario
status: Implemented
branch: refactor/doe-scenario
requirements: [REQ-MDO-007, REQ-MDO-009]
depends_on: [INC4-001]
owner: Sebastien Bocquet
---

# Exploration through a GEMSEO `DOEScenario`

## Requirements

- The design of experiments of an exploration (Latin hypercube or full factorial, number
  of points given, seed) runs through GEMSEO, now a main dependency, instead of samples
  drawn and evaluated by hand (review of 2026-11-18).
- Unchanged for the user: one row per point and per combination of the categorical
  choices, progress bar, a failed point flagged without stopping the study, an invalid
  combination reported with its error, stored studies (REQ-MDO-009).

## Entities

| Element | Role |
|---|---|
| `DOE_ALGORITHMS` | `lhs` → `LHS` (SciPy), `full_factorial` → `PYDOE_FULLFACT` |
| `doe_settings(variables, method, n, seed)` | algorithm and settings: `n_samples`, `seed` / `levels` = `max(2, round(n^(1/d)))` per variable |
| `design_size(variables, method, n)` | number of points, for the progress and the Exploration tab |
| `_run_doe(disc, …)` | `create_scenario([disc], …, scenario_type="DOE", formulation_name="DisciplinaryOpt")`, every other output as an observable, points read from the database |

Removed: `samples()` (the hand-made design).

## Approach

1. Outer loop over the combinations of the categorical choices, as before (GEMSEO DOEs
   work on the continuous design space); one `PresizingDiscipline` and one `DOEScenario`
   per combination.
2. The objective of the scenario is the first output: a DOE does not optimise; the other
   outputs are observables, so the database holds every output of every point.
3. Progress: a listener on the new iterations of the database.
4. Points read from the database in insertion order, also when the scenario stops on an
   error; the rest of the design (`compute_doe`) is then filled with the error.
5. No variable (categorical choices only): one direct evaluation per combination.

## Structure

`mdo/explore.py`; the Exploration tab uses `design_size` for its caption.

## Operations

`explore(project, variables, choices, method, n_samples, seed, backend, name, progress)`
keeps its signature and returns the same `Study`.

## Norms

1. The CHANGELOG notes the change and the removal of `samples`.

## Safeguards

1. `test_doe_settings`: the GEMSEO Latin hypercube equals `scipy.stats.qmc.LatinHypercube`
   with the same seed (points of the explorations of version 0.3); full factorial sizes.
2. `test_exploration_progress_invalid_combination_and_choices_only`: progress calls,
   points of an invalid motor with the error, choices without variables.
3. `test_exploration_saved_and_reloaded` unchanged (2 × 2 × 5 = 20 rows, Pareto front).

## Implementation notes (2026-12-01)

- A point whose outputs are NaN (failed two-phase evaluation) does not stop the GEMSEO DOE:
  it is stored with its NaN values (checked with GEMSEO 6.3.3).
- `PYDOE_FULLFACT` varies the first variable fastest; the former grid varied the last.
  Same points, other order.
- GEMSEO logs each scenario (design space, algorithm) at INFO level, as the optimisation
  already did.
