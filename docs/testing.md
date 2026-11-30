# Testing

The local setup was tested on Apple silicon using Python 3.13, Google Chrome, and Ollama with Qwen3 4B. A fresh virtual environment installed the UI dependencies, and the first voice session downloaded Whisper.

| Check | Result |
| --- | --- |
| Unit tests | 17 passed. Covers turn detection, playback cancellation, late model results, readback, and confirmation. |
| Browser failure tests | 3 passed in Chrome. A missing Save button, a failed submission, and a mismatched record all withheld a success claim. A dispatched but unresolved attempt blocked a second write. |
| Live text | Passed against the public CRM. The agent accepted email before the name, handled a surname correction and an optional-email question, and verified the saved contact after explicit confirmation. |
| Reviewer page | Live Chrome frames, a text-to-save run, record display, and microphone start and stop passed. A competing tab and a cross-origin WebSocket were rejected. |
| Audio fixtures | Generated speech passed through VAD, Whisper, the local agent, and the public CRM. The agent verified the saved contact after the fixture said “Save it.” |
| Physical microphone | An acoustic run captured a name and correction, but the final confirmation produced an empty transcript. Human microphone-to-save and barge-in remain unverified. |

In the acceptance run, model-routed turns took 8.73–14.95 seconds. The direct “Show me the draft again” path took 0.03 seconds. In a separate physical-microphone run, accepted turns reached transcription in about 0.8 seconds after detected speech ended. The first clean-checkout run closed with one Python semaphore cleanup warning.

A separate Chrome session connected over a real Cloudflare Quick Tunnel. An invalid access key was rejected. Generated speech entered through a browser audio stream, interrupted a reply in the browser, corrected Alice Smith to Alice Miller, and confirmed Save. The app verified record `d0a6725314ff853f5` through the live CRM and completed session cleanup. This checks remote audio transport and interruption with generated input. A human headset run remains to be done.
