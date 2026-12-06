# Project instructions

Read [project context](project_context.md), [design](DESIGN.md), and the [execution plan](EXECUTION_PLAN.md) before implementing a phase.

## Strict TDD and small steps

For each new behavior or bug fix, complete one red → green → refactor cycle before starting the next behavior.

1. **Red.** Write one focused test before changing production behavior. Run it and verify it fails for the intended reason. If needed, add a minimal interface stub so the test reaches its assertion.
2. **Green.** Make the smallest production change that passes the test. Run the focused test, then the full suite for the affected code.
3. **Refactor.** Improve the code with the tests passing. Rerun the suite after refactoring and end the implementation session at a green checkpoint.

Test booking behavior through the service functions with a controllable clock and a temporary SQLite database. Advance the clock directly for opening and expiry tests.

## Test runners

- **Python and SQLite.** Use Python’s standard-library `unittest`. Run the suite from the repository root with `python3 -m unittest`.
- **JavaScript and TypeScript.** If the project introduces JavaScript or TypeScript behavior, use Vitest for its tests and apply the same test-first workflow. Run the full Vitest suite in one-shot mode with `vitest run` through the project’s package manager.
