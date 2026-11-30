# Test plan and evidence

## Discovery evidence

In a temporary Chromium session, the U.S. demo accepted its visible Administrator login without a password. Contacts linked to `#Contact` and Create Contact to `#Contact/create`. The name inputs expose `data-name="firstName"` and `data-name="lastName"`. Scope the email input to the `emailAddress` field. The Save button exposes `data-action="save"`. Prefer role-based link and button locators where they resolve uniquely and use the observed attributes for scoped fields.

An empty submission stayed on the create route and marked Name invalid. A single fictional last-name-only submission with blank email reached `#Contact/view/<id>`, displayed the expected name, and showed Edit. The record was not reopened in that probe. The demo's reset cadence, invalid-email and duplicate behaviors, session expiry, and host-region reachability remain unverified. The login describes a shared demo. [EspoCRM U.S. demo](https://demo.us.espocrm.com/)

## Acceptance matrix

The discovery probes above are separate from the project test suite. See the milestone results below for executed checks.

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
| Session isolation | Local integration | A competing tab receives no session data. A subsequent session gets a fresh browser context and transcript. |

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

## Milestone 2 text results

Six unit tests passed with a scripted model and browser. They cover typed tool arguments, out-of-order details and corrections, cancellation, non-authorizing model output, a changed browser snapshot, and blocking a second submission after an unresolved Save.

The live integration used Ollama Qwen3 4B and headed Chrome. It rejected a request to delete an existing contact, opened a draft, accepted email first, asked for a last name, entered Sarah Smith, updated the surname to Miller-0a1116aa, and answered the optional-email question. Cancellation withheld Save, and a new readback required explicit approval. After “save it,” Playwright reloaded record `2c9a7694ebb202c83` and verified the corrected name and email. The integration asserted the expected draft before authorizing the one fictional submission.

The seven model-routed turns took 9.86–15.11 seconds end to end on this machine. Cancellation used a deterministic path and returned immediately at the timing resolution used. Local model latency is a priority for the voice milestone. Microphone, synthesis, and barge-in tests remain pending.

## Milestone 3 voice results

Ten unit tests passed, including the voice turn detector's pre-roll, end silence, transient noise handling, rejection of clipped turns, and filtering of Whisper's blank-audio marker.

On an Apple M3 Pro with Python 3.13, the physical speaker-to-microphone run captured the create request, name, correction, and optional-email question and played their responses. Last detected speech to transcript was 0.80–0.81 seconds for the four accepted turns. Workflow time ranged from 8.52 to 43.26 seconds. Reply playback took 2.82–11.71 seconds. An earlier run transcribed “Tamsin” as “Tamsen,” which appeared in the draft readback. The final acoustic confirmation yielded an empty transcript, so that run stopped before any save. The test input was synthesized and played through the speaker. Human microphone acceptance remains pending.

A separate integration run decoded synthesized PCM through the same VAD and Whisper code, passed each transcript through the actual Ollama and headed Chrome workflow, and played the replies with macOS speech. The recorded “Save it” confirmed the current readback. Playwright reopened `7475a14af096168cf` and verified Alice Miller with blank email. Whisper processing after turn detection was 0.05–0.07 seconds on these fixtures, and the verified Save took 3.33 seconds. This run validates the audio-to-CRM pipeline independently of physical microphone reliability.

## Milestone 4 interruption results

All 16 unit tests passed. The new tests cover late model results, an in-flight fill followed by a correction, invalidation of a readback across overlapping turns, playback cancellation during readback, and both sides of Save dispatch. The post-dispatch test verified that one save was reported even when the next turn requested a stop.

Headed Chrome against the public demo blocked Save when the revision guard rejected the turn and when the form changed after initial validation. Both cases remained on the create form with zero dispatched saves. A separate headed run through the changed dispatcher saved and reopened fictional contact `37fb386fb309802af`, verifying its corrected name and email.

The actual macOS speech process exited 2 ms after cancellation was requested in one isolated run. That timing starts at software cancellation and excludes speech detection and audio buffering. Live human barge-in with headphones remains pending. The app currently relies on headphones for playback isolation.

## Milestone 5 reviewer interface results

All 16 existing unit tests passed. The JavaScript parsed and the installed Python dependencies passed their consistency check.

A Chrome integration run opened the localhost page, received live 1200-pixel frames from the controlled Chrome session, entered a fictional contact through the text composer, and verified the saved contact in EspoCRM. The final preview showed the actual contact detail and matching fields alongside the transcript and record link. A cross-origin WebSocket was rejected and a second tab could not receive the first tab's frames. After moving Chrome ownership to the local server, one run saved and verified record `b9358c2c8bcc5c485`, ended the text session, opened a fresh voice session with the Mac's physical microphone and an empty transcript, and ended capture from the page.

Human spoken interaction and acoustic barge-in through the reviewer page remain pending.

## Milestone 6 acceptance review

The table combines rerun checks, earlier live evidence, and outstanding acceptance. The browser fault fixtures are intercepted locally and create no records.

| Case | Evidence and status |
| --- | --- |
| Happy path and correction | Live text against EspoCRM, prior reviewer UI save, and prior generated-audio integration. Human microphone-to-save remains pending. |
| Speech interruption | Automated turn and playback tests plus a prior real macOS playback-process cancellation. Human barge-in remains pending. |
| Contextual question | Live text and prior generated-audio integration preserved the draft. Human voice remains pending. |
| Out-of-order details and missing information | Live text supplied email before name and prompted for the missing last name. |
| Invalid information | The browser adapter rejected malformed email before dispatch. EspoCRM's own malformed-email behavior remains untested. |
| Cancel before Save and stale actions | Unit tests cover cancellation, late model results, overlapping input, an in-flight fill, and the dispatch boundary. Prior live Chrome rejection tests exercised revision and DOM changes. |
| Browser failure | A missing Save control is reported before dispatch and the fixture can be reopened. A unit test covers the explicit restart command after the draft disappears. |
| Save failure and uncertain result | A fixture shows a save error after one click. Another redirects to a detail view with the wrong name. Both withhold verified success and block another write. Prior manual reconciliation through Contacts found a record after a reported verification failure. |
| Unsupported request | A live text request to delete an existing contact was rejected. |
| Session isolation | Local Chrome integration rejects a competing tab and cross-origin socket. A new voice session starts with an empty transcript and a fresh context. |

A single-prompt Ollama benchmark produced a correct correction tool call in 8.31 seconds at the default context and 8.07 seconds with a 2,048-token context after a context change. A warm repeat took 6.57 seconds. A separate comparison found that the model still emitted hundreds of evaluation tokens and unused prose with `think: false`, including with a `/no_think` suffix. These spot measurements do not establish a reliable improvement, so the model configuration remains unchanged.

The first live rerun halted before Save because the model classified “Show me the draft again” as a form question. Known readback phrases now go directly through browser verification and request confirmation. Broader paraphrases still use the local model. The second live run verified record `d52a5d6fef3bee83a` after the correction. The direct readback took 0.03 seconds, and model-routed turns took 8.73–14.95 seconds. The reviewer lifecycle rerun also passed, including physical microphone start and stop.

### Outstanding human check

With headphones, start voice from the reviewer page. Give a fictional email before the name, then interrupt a readback with a surname correction. Verify that playback stops and the new readback shows the corrected surname. Ask whether email is optional, say “don't save yet,” and check that the form stays open. Request a fresh readback, say “save it,” and compare the visible saved record with the confirmed values. Record any recognition errors, response delays, and whether the record was actually verified.

## Milestone 7 clean-checkout rehearsal

Exported merged source to a fresh directory and installed `requirements-ui.txt` in a new Python 3.13 virtual environment on Apple silicon. The Mac already had Google Chrome, Ollama, and Qwen3 4B. Whisper downloaded into the fresh checkout during its first voice session. Dependency consistency, all 17 unit tests, and all 3 isolated Playwright fault tests passed.

The reviewer UI streamed Chrome and verified fictional EspoCRM record `22eb28112b050c48c` from a text session. It ended the session, opened and stopped the physical microphone in a clean voice session, and closed the service. Python reported one semaphore cleanup warning at process exit. Human microphone-to-save and acoustic barge-in remain pending. The [reviewer guide](REVIEWER_GUIDE.md) includes the rehearsal steps and access options.
