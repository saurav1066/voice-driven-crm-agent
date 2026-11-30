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

function handleEvent({ kind, text }) {
  if (kind === "user" || kind === "agent") {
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
    if (kind === "listening" && !ending) setControls(true, true);
  }
}

function start(selectedMode) {
  if (socket) return;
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

  const connection = new WebSocket(`ws://${location.host}/session?mode=${mode}`);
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
