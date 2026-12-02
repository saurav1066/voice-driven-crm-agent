# EspoCRM Voice Agent

Create a contact in the [EspoCRM public demo](https://demo.us.espocrm.com/) by talking to an agent. The app shows the Chrome window the agent controls, so you can watch it fill the form, correct a field, and open the saved record. Your Mac runs the models. The reviewer page uses the browser’s microphone and speakers.

## Run it

Use an Apple silicon Mac with Python 3.13, Google Chrome, [Ollama](https://ollama.com/), and headphones. Open Ollama before running the commands below. Internet access is needed for the initial downloads and for EspoCRM.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-ui.txt
ollama pull qwen3:4b
.venv/bin/python -m uvicorn reviewer_app:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Select **Start voice** and allow microphone access when Chrome prompts you. The first voice session downloads the Whisper English model (about 141 MiB). Wait for **Listening** before speaking.

In a noisy room, select **Use push-to-talk** before starting voice. Hold the button while speaking, then release to send one turn. With the button focused, you can also hold Space or Enter. Hands-free listening is the default.

## Try a contact

The agent supports first name, last name, and email. Only the last name is required.

1. Say “Help me create a contact.” Watch the CRM open the contact form.
2. Say “Her name is Avery Smith.” While the agent reads it back, say “Actually, change her last name to Miller.” Check the transcript and the form.
3. Ask “Can I leave the email blank?” You can also say “Don't save yet” to withdraw the pending approval.
4. Say “Show me the draft again.” After the agent reads back **Avery Miller**, say “Save it.” Check the saved details in the CRM pane or select **Open CRM record**.
5. Select **End session** when you're done.

Use fictional details in the shared demo. **Start text** runs the same workflow without audio. If the form disappears before Save, type or say “restart draft” to open a fresh form. If a save result is uncertain, check the CRM before starting another submission.

## How it works

Whisper transcribes microphone input locally. Qwen3 runs through Ollama and turns each instruction into a typed request, such as opening the form or changing a name. Python handles confirmation and Playwright performs the browser actions. Before clicking Save, the adapter checks that the current form still matches the confirmed readback. It then reopens the record and verifies the displayed name and email.

Speech detection keeps running during playback. A new utterance stops playback, and the agent discards results from superseded turns. A Save already sent to the browser may finish, so the agent checks the outcome and reports what happened.

The web app runs on localhost. You can run it on your Mac or see it in a live screen share. Model-routed turns took about 9–15 seconds in the recorded acceptance run. Use headphones to keep playback from feeding back into the microphone. See [test results and remaining voice checks](docs/testing.md).

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m unittest discover -s tests -p 'browser_failures.py' -v
```

The browser tests use fixture pages in Chrome and create no records. For a browser-only smoke test against EspoCRM, run `.venv/bin/python demo_contact.py` and explicitly confirm the fictional draft if you want to save it.

## Share a temporary demo link

For a scheduled remote review, you can run the app on your Mac behind a free [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/). Keep the Mac awake with Ollama, the app, and the tunnel running.

Start the tunnel first:

```sh
cloudflared tunnel --url http://127.0.0.1:8765 --protocol http2
```

In a second terminal, use the HTTPS origin that Cloudflare printed:

```sh
export REVIEWER_ORIGIN='https://your-link.trycloudflare.com'
export REVIEWER_ACCESS_CODE="$(.venv/bin/python -c 'from secrets import token_urlsafe; print(token_urlsafe(32))')"
printf '%s/#access=%s\n' "$REVIEWER_ORIGIN" "$REVIEWER_ACCESS_CODE"
.venv/bin/python -m uvicorn reviewer_app:app --host 127.0.0.1 --port 8765 --ws-max-size 4096 --no-access-log
```

Share the complete link privately, including the access key after `#`. The browser asks the reviewer for microphone access and plays replies on their device. The app admits one active session. The address can change if you restart the tunnel.
