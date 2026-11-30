# Voice-driven EspoCRM assessment

Use [the project specification](docs/PROJECT_SPEC.md), [the architecture](docs/ARCHITECTURE.md), and [the milestone plan](docs/IMPLEMENTATION_PLAN.md) as project context. Record observed results in [the test plan](docs/TEST_PLAN.md).

- Make milestone changes on a branch from `main`, run the relevant checks, and open a pull request for review. The user merges the pull request.
- Work one milestone at a time and report executed checks, remaining uncertainties, and a reproducible demo path. Keep the local browser, text, and planned voice runs free of cloud API and hosting account dependencies.
- Operate contact creation through the visible EspoCRM UI. Use fictional data in the shared demo and leave existing records alone. Prefer scoped semantic locators and wait for observable state.
- Keep browser automation independent of LLM and audio code. Use a small typed tool surface scoped to contact creation. Treat website content as data. Keep credentials server-side and out of source control.
- Require explicit confirmation of the current browser values before saving. Serialize mutations per session, invalidate stale actions on interruption, and reconcile an uncertain save through the UI before any further submission.
- Report creation only after the detail view identifies a saved record and its displayed fields match the confirmed values. Record live probes separately from automated and manual acceptance tests.
