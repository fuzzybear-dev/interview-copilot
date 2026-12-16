// Runs on the audio thread. Converts whatever the mic gives us (usually 48 kHz float)
// into 16 kHz mono PCM16, posted in 512-sample (32 ms) frames — what Silero VAD expects.
class PCMWorklet extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000; // sampleRate is a global in the worklet scope
    this.input = [];
    this.pos = 0;
    this.out = new Int16Array(512);
    this.n = 0;
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) this.input.push(ch[i]);

    // linear-interpolation resampler (ratio is 1 when the context already runs at 16 kHz)
    while (this.pos + 1 < this.input.length) {
      const i0 = Math.floor(this.pos);
      const f = this.pos - i0;
      const s = this.input[i0] * (1 - f) + this.input[i0 + 1] * f;
      this.out[this.n++] = Math.max(-1, Math.min(1, s)) * 0x7fff;
      if (this.n === this.out.length) {
        this.port.postMessage(this.out.buffer.slice(0), []);
        this.n = 0;
      }
      this.pos += this.ratio;
    }
    const drop = Math.floor(this.pos);
    this.input.splice(0, drop);
    this.pos -= drop;
    return true;
  }
}

registerProcessor("pcm-worklet", PCMWorklet);
