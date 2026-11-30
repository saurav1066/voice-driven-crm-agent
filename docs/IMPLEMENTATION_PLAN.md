# Implementation plan

Complete each gate before moving on. Record branch-specific setup and demo commands when the corresponding entry points exist.

| Milestone | Work and exit gate |
| --- | --- |
| 0. Discovery and architecture | Inspect the public demo, record evidence and open questions, and document scope, design, and acceptance gates. |
| 1. Browser automation | Build only the typed Playwright browser flow. Run it against the U.S. public demo with a unique fictional contact. Exercise required and invalid inputs, change a draft value, save once, then reopen and verify the stored fields. |
| 2. Text agent | Connect local Ollama function calls to the workflow service through the text CLI. Exercise clarification, contextual questions, out-of-order input, corrections, confirmation, and verified completion through text. |
| 3. Voice | Add real microphone input, local transcription, VAD, spoken responses, and browser tool execution. Time speech end to first response audio and tool start to verified observation. Run the whole workflow by voice. |
| 4. Interruptions | Test barge-in, queued cancellation, late tool responses, interruption of a fill, confirmation invalidation, and both sides of the Save dispatch boundary. |
| 5. Reviewer interface | Show frames from the controlled browser with start and end controls, transcript, state, and final record. Check hosted access and session isolation. |
| 6. Acceptance review | Execute the matrix, reproduce and fix failures, and document coverage and known limits. |
| 7. Submission | Verify clean setup and private reviewer link, rehearse the demo, and document the actual deployment and recovery steps. |

Confirm the submission date, whether a read-only browser pane meets reviewer expectations, and the available API project and spend limit before the corresponding work. Milestone 1 requires neither a model key nor a hosting account.
