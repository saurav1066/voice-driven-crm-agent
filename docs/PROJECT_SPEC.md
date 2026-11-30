# Project specification

The reviewer can start and end a microphone session, request contact creation, see the actual CRM page navigate, supply or correct fields in any order, ask a contextual question, explicitly approve the readback, and inspect the verified saved record. The agent responds aloud. The interface includes text input, transcript, workflow outcome, and listening, thinking, speaking, and browser-action indicators.

Start with first name, last name, and optional email. The live discovery probe verified that last name alone can be saved. Confirm email validation and readback behavior before exposing email through the agent. Ask for missing or ambiguous data. A contextual question preserves the draft. An unsupported request leaves the CRM untouched.

A completed action requires browser evidence. For Save, require a contact detail route with a record ID and matching displayed values. Keep that record visible and expose its observed URL. Explicit cancellation before dispatch prevents submission. After dispatch, reconcile the actual result and report uncertainty when the UI cannot establish it.

The demo uses fictional data and supports one workflow. A hosted reviewer session owns its own browser context, transcript, and workflow state. EspoCRM data remains shared across demo users. See [acceptance criteria](TEST_PLAN.md).
