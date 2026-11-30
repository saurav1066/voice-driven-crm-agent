# Reviewer guide

The prototype creates one contact through the public EspoCRM browser UI. The local reviewer page shows the same Chrome session the agent controls. It also shows the conversation and the verified result. The repository is private and the demo runs on localhost.

## Access and preflight

- **Self-serve on a Mac.** With repository access, clone the repository and follow the [reviewer setup](../README.md#start-the-reviewer-demo). Open the app locally. The browser requires internet access to the public EspoCRM demo.
- **Live review.** Run the app on the applicant's Mac and share its reviewer window. The Mac running the service captures the microphone and plays responses. Confirm the call setup lets the reviewer hear the agent before starting. A localhost URL is available only on the machine running the app.
- **Before the call.** Start Ollama and open one voice session to warm the model and check microphone permission, headset output, and live CRM frames. Say “Help me create a contact” and check the transcript and visible form. End that session before rehearsal or review to start with a fresh browser context.

For private repository access, request the reviewer's GitHub username and invite them as a collaborator in GitHub. Ask them to confirm they can open the repository before relying on self-serve access.

## Demo script

Use fictional details. Plan for a few minutes and allow for model response delays.

1. Select **Start voice**, wait for **Listening**, and say “Help me create a contact.” Watch Chrome log in and open the form.
2. Say “Her name is Avery Smith.” Check the entered name and transcript.
3. While the agent reads back the draft, say “Actually, change her last name to Miller.” Check that playback stops and the form switches to Miller. If recognition is wrong, correct the field and wait for the new readback.
4. Ask “What happens if I leave email empty?” Then say “Don't save yet.” The CRM should still show the draft.
5. Say “Show me the draft again.” Once the correct name has been read back, say “Save it.” Wait for the agent to verify the record. The pane should show the saved contact with the corrected name and the page should show **Open CRM record**.
6. End the session.

If microphone access or recognition gets in the way, select **Start text** in a new session and type the same instructions. If the draft page disappears before Save, say or type “restart draft” to open a fresh form. After an uncertain Save, inspect the CRM before starting another submission. The public demo is shared and may reset.

## What to discuss

The model proposes a typed intent and optional field patch. Python compares an explicit confirmation with the current DOM values before dispatch. Speech onset advances a revision, and stale model results cannot apply browser changes. If speech arrives after Playwright receives the Save operation, verification continues and the agent reports the observed outcome. The preview streams frames from that same browser context.

The current limitation is voice responsiveness. In the recorded acceptance run, model-routed turns took roughly 9–15 seconds. Headphones are required for the current interruption mode. Human microphone-to-save and acoustic barge-in remain to be confirmed in a live rehearsal. See the [acceptance evidence](TEST_PLAN.md#milestone-6-acceptance-review).

## Submission note

> I built a local voice agent that creates a contact in the EspoCRM public demo. It shows the actual CRM browser as it works, accepts corrections, and verifies the saved record after confirmation. The private repository includes setup and a short walkthrough for an Apple silicon Mac. I can also demo it live over screen share. Please share the GitHub username you’d like me to grant access to.
