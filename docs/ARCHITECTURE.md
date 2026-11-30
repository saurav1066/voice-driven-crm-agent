# Architecture and decisions

## Runtime

Use Python, async Playwright, FastAPI, Pydantic, and a thin browser JavaScript client. Begin with one headed Playwright flow and a simple CLI entry point. Keep the text milestone on the CLI and add a single web service when the interface needs it. Keep workflow state in memory per session and use an independent browser context per session. Keep dependencies and the Chromium build pinned when introduced.

The browser adapter exposes typed operations to open a draft, apply a patch, inspect the form, and save with verification. The orchestration layer owns draft revisions, turn IDs, pending confirmation, and save outcomes. Model function calls can request workflow actions. The backend decides whether an action is authorized. Separate intended values from observed DOM values. Return field observations and concise error codes to the model and keep raw DOM content out of tool results.

Use the same workflow service for text and voice. Start text with native function calling. If using hosted voice, use OpenAI Realtime over browser WebRTC and a backend sideband connection. Keep the standard API key on the server. The frontend owns display and audio. The sideband is the sole owner of tool execution and response orchestration. Validate event ordering, VAD configuration, tool ownership, and actual model availability in the voice milestone before pinning a model. [WebRTC documentation](https://developers.openai.com/api/docs/guides/voice-webrtc) · [Realtime server controls](https://developers.openai.com/api/docs/guides/voice-server-controls?api=realtime&site_locale=en)

TypeScript end to end would help share types across a substantial frontend. Here, Python already covers the workflow and Playwright, and a thin JavaScript client handles the browser APIs. A transcription, text model, and speech pipeline offers more explicit transcript control but adds streaming and playback work. Revisit it if the direct Realtime integration cannot reliably support the required turn and interruption semantics.

## Interruption and save

Use WebRTC VAD for barge-in. Pause new mutations as soon as the backend observes speech start. Advance the session's turn ID and discard stale queued work. Use the same invalidation path for text input and stop. Track response and tool-call IDs so repeated events cannot issue a second action. Serialize browser operations while allowing speech events to invalidate pending actions independently. Re-read the form after an interrupted fill settles.

Bind the readback to a normalized DOM snapshot and draft revision. Require an explicit affirmative turn tied to that readback, or the confirmation button. A conservative backend check can recognize short affirmative phrases. Ambiguous phrases or a correction combined with approval require a fresh readback. Immediately before dispatch, re-read and compare the DOM, confirm the expected route, and check the turn ID, revision, and confirmation. A change in any of these prevents dispatch.

Treat dispatch as the point after which cancellation cannot be promised. An interruption received during save verification still allows verification to finish. Mark a timeout after dispatch as unresolved, inspect the detail view, and use Contacts search only when needed. A name match alone is insufficient if identity is ambiguous. Keep repeated Save requests disabled while the prior outcome is unresolved. [Realtime conversation events](https://developers.openai.com/api/docs/guides/realtime-conversations)

## Visibility and hosting

Keep a headed browser for local development and interview fallback. For reviewer access, use one HTTPS Docker service with a private link and a read-only CRM pane. Stream bounded-rate screenshot frames from the same Playwright page over an authenticated session-specific WebSocket. Refresh after actions and leave the verified detail view visible. A direct iframe is blocked by the demo's observed framing headers. Interactive remote browser input would add deployment complexity and manual-edit races. Add it only if reviewer requirements call for it.

Use fresh browser contexts, idle expiry, a small concurrency limit, and redacted diagnostics with timings and outcome codes. Keep the transcript and frame stream scoped to the session. Before choosing a host, test login from its region, Chromium memory, frame responsiveness, and microphone permission from the deployed HTTPS origin. Render is a candidate. Budget $10–$30 for a month of small hosted compute and $10–$30 for API development and rehearsal pending measurements and approval. [Playwright screenshots](https://playwright.dev/python/docs/screenshots) · [Browser contexts](https://playwright.dev/python/docs/browser-contexts) · [Render WebSockets](https://render.com/docs/websocket)

## Account-free demo path

The browser milestone requires only local Python and Chrome plus access to EspoCRM. The account-free plan evaluates a local LLM in Milestone 2, then local speech recognition, voice activity detection, and synthesis in Milestone 3. Keep the same typed browser operations, turn invalidation, and save authorization. Run the reviewer UI on localhost for a screen-shared demo or reviewer setup. Cloud Realtime and hosted deployment remain options if access and budget are approved.

## Milestone 2 implementation

The text prototype uses Ollama and Qwen3 4B over loopback. Each user turn returns one native function call that classifies the request and optionally carries a contact patch. The model gets the latest browser draft for context. Python validates the operation and fields, applies the patch, and produces the response from form observations. There is no model-callable Save. A short explicit confirmation phrase must match a pending readback, and Playwright compares that snapshot with the current form again before clicking.

A CLI exercises the same workflow service that the local voice interface can reuse. A web service is deferred until the voice or reviewer interface needs it. Form answers are limited to verified contact-creation facts.

## Milestone 3 implementation

The macOS voice entry point captures 16 kHz mono microphone PCM with PortAudio. WebRTC VAD groups 30 ms frames into utterances using a short pre-roll and a silence threshold. The audio stays in memory and Whisper base.en transcribes a complete turn locally. The transcript enters the same workflow used by the text CLI and macOS `say` speaks the resulting reply. Record links stay in the terminal. The voice entry point reports end-of-speech to transcript, workflow time, time to reply readiness, and playback duration.

Milestone 3 used half-duplex audio. The turn detector discards clipped utterances instead of passing a partial command to the workflow. The current continuous capture path is described below.

## Milestone 4 implementation

The microphone remains open while the agent transcribes, thinks, and speaks. Detected speech onset advances the turn revision and cancels the active macOS speech process. Interrupting an audible readback invalidates its pending approval. A new turn also invalidates approval that an earlier, still-unresolved turn inherited. Invalid and clipped transcripts clear approval. Use headphones to prevent acoustic feedback. This version does not implement acoustic echo cancellation.

The model runs outside the browser lock. Late model results are ignored and earlier local inference may run to completion. Browser actions serialize per session. Before each subsequent navigation click or field fill, the adapter checks that the turn remains current. An in-flight action can settle and the next turn reads the DOM again before routing or applying a correction.

A Save consumes approval before validation. Python checks the turn again right before handing a single guarded operation to Playwright. Within that operation, the demo origin, create route, visible enabled Save button, and exact input values are checked synchronously with dispatch of the button click. This prevents a DOM edit between validation and dispatch. Once Python hands the operation to Playwright, an interruption may arrive too late to prevent the click. Verification continues and the observed result is reported. A dispatch or verification timeout leaves the attempt unresolved and prevents retries.

## Milestone 5 implementation

FastAPI serves a small localhost reviewer page. A single same-origin WebSocket carries controls, transcript, execution state, and JPEG frames taken directly from the isolated Chrome page used by Playwright. A bounded capture rate and a single event sender keep screenshots from queuing behind status updates. The page presents the actual CRM read-only and exposes the verified record URL as a link.

The browser runs locally in headless mode for the reviewer page. Audio still uses the Mac running Uvicorn. Voice mode opens that microphone and plays replies through macOS. Silent text mode uses the same agent and browser guard without opening audio. One accepted tab owns the active session. Ending it closes that tab's browser context after any dispatched browser action has settled. Chrome itself stays under the local service until shutdown. The next session starts with a fresh browser context and empty transcript. The localhost interface is intended for local use and screen sharing.
