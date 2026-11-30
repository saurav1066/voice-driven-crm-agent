# Test plan and evidence

## Discovery evidence

In a temporary Chromium session, the U.S. demo accepted its visible Administrator login without a password. Contacts linked to `#Contact` and Create Contact to `#Contact/create`. The name inputs expose `data-name="firstName"` and `data-name="lastName"`. Scope the email input to the `emailAddress` field. The Save button exposes `data-action="save"`. Prefer role-based link and button locators where they resolve uniquely and use the observed attributes for scoped fields.

An empty submission stayed on the create route and marked Name invalid. A single fictional last-name-only submission with blank email reached `#Contact/view/<id>`, displayed the expected name, and showed Edit. The record was not reopened in that probe. The demo's reset cadence, invalid-email and duplicate behaviors, session expiry, and host-region reachability remain unverified. The login describes a shared demo. [EspoCRM U.S. demo](https://demo.us.espocrm.com/)

## Acceptance matrix

The discovery probes above are separate from the project test suite. See the Milestone 1 results below for executed browser checks.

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

## Milestone 1 live Playwright results

Ran locally with Python 3.13, Playwright 1.58.0, and installed Google Chrome against the U.S. demo.

| Check | Result |
| --- | --- |
| Login and form navigation | Passed. Used the visible login button and exact observed Contacts and Create Contact link targets. The authenticated URL included `?l=en_US`. |
| Missing last name | Passed. The browser adapter rejected the empty draft before Save. |
| Invalid email | Passed. The adapter read the native email input validity and rejected `invalid` before Save. EspoCRM's own malformed-email submission behavior remains untested. |
| Cancel before Save | Passed in the headless CLI run. Entering CANCEL exited before the save method. |
| Correction, Save, and reopen | Passed in headed Chrome. The run changed Smith to Miller-f74811e6, received explicit CLI approval, and matched the displayed name and email before and after reloading the same record ID, `8329e238880884b6d`. |
| Reconcile a verification failure | An earlier run submitted successfully but its verifier timed out while returning from Edit. A separate read-only Contacts list check reopened record `dbb734635dc3f834a` and found the expected name and email. The final implementation verifies the detail fields directly and reloads the record without entering Edit. |

The browser portions above were exercised. Text and voice acceptance, deployment, and injected save failures remain pending.
