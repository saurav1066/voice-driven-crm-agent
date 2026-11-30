# Voice-driven EspoCRM agent

A Cedric engineering assessment prototype for creating one contact through the public EspoCRM demo. The intended reviewer experience is to speak, watch the actual browser, correct the draft, confirm it, and see the saved record.

## Start the reviewer demo

The verified setup uses an Apple silicon Mac, Python 3.13, Google Chrome, Ollama, and internet access to the EspoCRM public demo. Use headphones for voice interruptions. Start the Ollama app or run `ollama serve` in a separate terminal if it is not already running.

From the repository root:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-ui.txt
ollama pull qwen3:4b
.venv/bin/python -m uvicorn reviewer_app:app --host 127.0.0.1 --port 8000
```

Open [the reviewer interface](http://127.0.0.1:8000) on that Mac. Choose **Start voice** and allow microphone access for the app running Python if macOS asks. The first voice session downloads an English Whisper model (about 141 MiB). **Start text** runs the same CRM workflow in silence. Keep the session open to inspect the verified record, then select **End session**.

The interface is local and can be screen-shared. It requires no cloud API or hosting account. See the [reviewer walkthrough and access instructions](docs/REVIEWER_GUIDE.md) and the [recorded test results](docs/TEST_PLAN.md).

## Run the browser milestone

Requires Python 3.11 or later, Google Chrome, and internet access to the public EspoCRM demo. No API or hosting account is required.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python demo_contact.py
```

Watch Chrome open the Contacts form. The script checks validation for a missing last name and an invalid email, changes Smith to a uniquely suffixed Miller, and prints the values read from the form. Type `SAVE` to create one fictional contact or `CANCEL` to exit before submission. After Save, the script reloads the detail view, verifies the displayed name and email, and prints the record URL. Press Enter to close Chrome. Use `--headless` for a terminal-only run. If a save result is uncertain, inspect the CRM before running another submission.

- [Project scope and success criteria](docs/PROJECT_SPEC.md)
- [Architecture and decisions](docs/ARCHITECTURE.md)
- [Implementation milestones](docs/IMPLEMENTATION_PLAN.md)
- [Acceptance tests and discovery results](docs/TEST_PLAN.md)

## Run the local text agent

With Ollama installed and running, download the Qwen model once. The model download is about 2.5 GB. Inference runs on your machine and requires no provider account. [Qwen3 model](https://ollama.com/library/qwen3:4b)

```sh
ollama pull qwen3:4b
.venv/bin/python text_agent.py
```

Try “Help me create a contact,” then give an email and a fictional name. Correct the surname, ask whether email is optional, and check the latest readback. Type `save it` to confirm or `don't save yet` to withdraw approval. The verified record remains in Chrome until you type `/exit`. Start a fresh session for another contact.

Run the workflow unit tests with `.venv/bin/python -m unittest discover -s tests -v`.

## Run the local voice agent on macOS

The voice setup was tested on Apple silicon with Python 3.13. Start Ollama with the text milestone's model installed, allow microphone access for the app launching Python if macOS asks, and make sure audio output is audible. The first voice run downloads the Whisper English model (about 141 MiB). Audio stays in memory. Inference and speaking run locally.

```sh
.venv/bin/python -m pip install -r requirements-voice.txt
.venv/bin/python voice_agent.py
```

Use headphones and wait for **Listening continuously**, then speak one instruction at a time. Pause briefly to end the turn. Check the printed transcript and CRM form, then say “save it” when the readback is correct. Say “end session” while listening or press Ctrl+C to close the demo. You can interrupt while the agent speaks. If you interrupt a readback, review the draft again before confirming. Speakers can feed the agent’s own voice back into the microphone, so headphones are needed for the current interruption mode.

If the default input is unavailable, run `.venv/bin/python voice_agent.py --list-devices` and pass the microphone number with `--device`. The separate text CLI remains available.

## Run the browser failure checks

```sh
.venv/bin/python -m unittest discover -s tests -p 'browser_failures.py' -v
```

These checks run in Chrome with intercepted fixture pages and create no CRM records. If the live draft disappears, “restart draft” explicitly opens a fresh form. If Save was dispatched and verification failed, inspect the CRM before creating another contact.
