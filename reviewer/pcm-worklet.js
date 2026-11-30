class MicrophoneFrames extends AudioWorkletProcessor {
  constructor() {
    super();
    this.frame = new Int16Array(480);
    this.offset = 0;
  }

  process(inputs) {
    for (const sample of inputs[0]?.[0] ?? []) {
      this.frame[this.offset++] = Math.max(-32768, Math.min(32767, sample * 32768));
      if (this.offset === this.frame.length) {
        this.port.postMessage(this.frame.buffer, [this.frame.buffer]);
        this.frame = new Int16Array(480);
        this.offset = 0;
      }
    }
    return true;
  }
}

registerProcessor("microphone-frames", MicrophoneFrames);
