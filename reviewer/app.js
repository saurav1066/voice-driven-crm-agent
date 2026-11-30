const $ = (id) => document.getElementById(id);
const status = $("status");
const transcript = $("transcript");
const frame = $("frame");
const record = $("record");
const input = $("message");
let socket;
let objectUrl;
let mode;
let ending = false;
let microphone;
let audioContext;
let playback;
let captureReady = false;
const access = new URLSearchParams(location.hash.slice(1)).get("access");

function setStatus(state, text) {
  status.dataset.state = state;
  status.textContent = text;
}

function setControls(active, ready = false) {
  $("start-voice").hidden = active;
  $("start-text").hidden = active;
  $("end").hidden = !active;
  $("end").disabled = false;
  $("send").disabled = !ready;
  input.disabled = !ready;
}

function addMessage(kind, text) {
  const row = document.createElement("div");
  row.className = kind === "user" ? "message user" : "message";
  const author = document.createElement("strong");
  author.textContent = kind === "user" ? "You" : "Agent";
  const body = document.createElement("p");
  body.textContent = text;
  row.append(author, body);
  transcript.append(row);
  transcript.scrollTop = transcript.scrollHeight;
}

async function openMicrophone() {
  audioContext = new AudioContext({ sampleRate: 16000 });
  await audioContext.resume();
  if (audioContext.sampleRate !== 16000) {
    throw new Error("This browser does not support 16 kHz audio. Try Chrome.");
  }
  microphone = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  await audioContext.audioWorklet.addModule("/assets/pcm-worklet.js");
  const capture = new AudioWorkletNode(audioContext, "microphone-frames");
  audioContext.createMediaStreamSource(microphone).connect(capture);
  capture.connect(audioContext.destination);
  capture.port.onmessage = ({ data }) => {
    if (!captureReady || ending || socket?.readyState !== WebSocket.OPEN) return;
    if (socket.bufferedAmount > 40_000) {
      setStatus("error", "Audio connection is too slow. Start a new session.");
      socket.close();
      return;
    }
    socket.send(data);
  };
}

function closeMicrophone() {
  captureReady = false;
  microphone?.getTracks().forEach((track) => track.stop());
  microphone = undefined;
  stopPlayback(playback?.id);
  if (audioContext) void audioContext.close().catch(() => {});
  audioContext = undefined;
}

function stopPlayback(id) {
  if (!playback || playback.id !== id) return;
  const { source } = playback;
  playback = undefined;
  if (source) source.stop();
}

function acknowledge(id, played) {
  if (socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ kind: "audio_done", id, played }));
  }
}

async function playReply(id, data) {
  const current = { id };
  playback = current;
  try {
    const bytes = Uint8Array.from(atob(data), (byte) => byte.charCodeAt(0));
    const buffer = await audioContext.decodeAudioData(bytes.buffer);
    if (playback !== current || ending) return;
    const source = audioContext.createBufferSource();
    current.source = source;
    source.buffer = buffer;
    source.connect(audioContext.destination);
    source.onended = () => {
      if (playback !== current) return;
      playback = undefined;
      acknowledge(id, true);
    };
    source.start();
  } catch {
    if (playback !== current) return;
    playback = undefined;
    acknowledge(id, false);
    setStatus("error", "Could not play the response.");
  }
}

function handleEvent({ kind, text, id, data }) {
  if (kind === "audio") {
    if (!ending) void playReply(id, data);
  } else if (kind === "stop_audio") {
    stopPlayback(id);
  } else if (kind === "user" || kind === "agent") {
    addMessage(kind, text);
  } else if (kind === "result") {
    const link = text.match(/https:\/\/demo\.us\.espocrm\.com\/[^\s]+$/)?.[0];
    const message = link ? text.slice(0, -link.length).trim() : text;
    addMessage("agent", message);
    $("result-text").textContent = message;
    $("result").hidden = false;
    record.hidden = !link;
    if (link) record.href = link;
  } else if (kind !== "timing") {
    if (!ending || kind === "ended" || kind === "error") setStatus(kind, text);
    if (kind === "listening" && !ending) {
      captureReady = true;
      setControls(true, true);
    }
  }
}

async function start(selectedMode) {
  if (socket) return;
  if (location.protocol === "https:" && !access) {
    setStatus("error", "Open the complete reviewer link.");
    return;
  }
  mode = selectedMode;
  ending = false;
  transcript.replaceChildren();
  frame.hidden = true;
  frame.removeAttribute("src");
  if (objectUrl) URL.revokeObjectURL(objectUrl);
  objectUrl = undefined;
  $("empty-browser").hidden = false;
  $("empty-browser").textContent = "Opening the CRM browser…";
  $("frame-label").textContent = "Connecting";
  $("active-mode").textContent = mode === "voice" ? "Voice session" : "Text session";
  $("result").hidden = true;
  record.removeAttribute("href");
  setControls(true);
  setStatus("starting", "Starting session");

  if (mode === "voice") {
    $("end").disabled = true;
    try {
      await openMicrophone();
    } catch (error) {
      closeMicrophone();
      setControls(false);
      setStatus("error", `Microphone unavailable · ${error.message}`);
      return;
    }
    $("end").disabled = false;
  }
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const connection = new WebSocket(`${protocol}//${location.host}/session?mode=${mode}`);
  connection.onopen = () => { if (access) connection.send(access); };
  socket = connection;
  connection.onmessage = ({ data }) => {
    if (typeof data === "string") {
      handleEvent(JSON.parse(data));
      return;
    }
    const previousUrl = objectUrl;
    objectUrl = URL.createObjectURL(data);
    frame.src = objectUrl;
    if (previousUrl) URL.revokeObjectURL(previousUrl);
    frame.hidden = false;
    $("empty-browser").hidden = true;
    $("frame-label").textContent = "Live Chrome";
  };
  connection.onerror = () => setStatus("error", "Could not connect to the local session");
  connection.onclose = () => {
    socket = undefined;
    closeMicrophone();
    setControls(false);
    $("frame-label").textContent = frame.hidden ? "Awaiting session" : "Last frame";
    if (frame.hidden) $("empty-browser").textContent = "Start a session to view the live CRM.";
    if (status.dataset.state !== "error") setStatus("ended", "Session ended");
  };
}

$("start-voice").onclick = () => start("voice");
$("start-text").onclick = () => start("text");
$("end").onclick = () => {
  if (socket?.readyState === WebSocket.OPEN) {
    ending = true;
    closeMicrophone();
    setStatus("ending", "Ending session…");
    $("end").disabled = true;
    input.disabled = true;
    $("send").disabled = true;
    socket.send(JSON.stringify({ kind: "end" }));
  } else {
    socket?.close();
  }
};

$("composer").onsubmit = (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || socket?.readyState !== WebSocket.OPEN) return;
  socket.send(JSON.stringify({ kind: "text", text }));
  input.value = "";
  input.focus();
};
