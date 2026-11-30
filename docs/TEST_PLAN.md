# Test plan and evidence

## Discovery evidence

In a temporary Chromium session, the U.S. demo accepted its visible Administrator login without a password. Contacts linked to `#Contact` and Create Contact to `#Contact/create`. The name inputs expose `data-name="firstName"` and `data-name="lastName"`. Scope the email input to the `emailAddress` field. The Save button exposes `data-action="save"`. Prefer role-based link and button locators where they resolve uniquely and use the observed attributes for scoped fields.

An empty submission stayed on the create route and marked Name invalid. A single fictional last-name-only submission with blank email reached `#Contact/view/<id>`, displayed the expected name, and showed Edit. The record was not reopened in that probe. The demo's reset cadence, invalid-email and duplicate behaviors, session expiry, and host-region reachability remain unverified. The login describes a shared demo. [EspoCRM U.S. demo](https://demo.us.espocrm.com/)

## Acceptance matrix

The discovery probes above are separate from the project test suite. Project acceptance checks are pending.

| Case | Level | Pass condition |
| --- | --- | --- |
| Happy path | Browser integration and manual voice | Confirmed fictional contact is saved once, reopened by ID, and displayed with expected fields. |
| Correction | Browser integration and manual voice | Smith changes to Miller before approval and only Miller is committed. |
| Speech interruption | Manual voice | Playback stops on barge-in and the new turn is processed. |
| Contextual question | Text integration and manual voice | Agent answers using form evidence and retains the draft. |
| Out-of-order details | Text integration | Details map to the right fields without requiring a fixed order. |
| Missing information | Unit and text integration | Missing last name prompts clarification and blocks Save. |
| Invalid information | Unit and browser integration | Invalid email or a browser validation error prompts correction. |
| Cancel before Save | Unit and manual voice | Confirmation is invalidated and the application dispatches no Save. |
| Stale actions | Unit and integration | Queued old actions are dropped, an in-flight fill is reconciled, and Save cannot use old values. |
| Browser failure | Browser integration | Unavailable element or inconsistent page yields an actionable error and bounded recovery. |
| Save failure | Browser integration | A failed submission produces no success claim. |
| Uncertain Save | Unit and browser integration | Reconcile using UI evidence and prevent an automatic retry after dispatch. |
| Unsupported request | Text integration | Agent explains the supported workflow without unrelated mutations. |
| Session isolation | Hosted integration | Two sessions see only their own browser frames, actions, and transcript. |
