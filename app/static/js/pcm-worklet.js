// Passes raw microphone samples to the page in blocks of about 40 ms, each with the time at which it was full:
// a busy page gets them late.
class PcmTap extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(2048);
    this.filled = 0;
  }
  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel) {
      for (const sample of channel) {
        this.block[this.filled++] = sample;
        if (this.filled === this.block.length) {
          this.port.postMessage({ samples: this.block.slice(), at: Date.now() });
          this.filled = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor("pcm-tap", PcmTap);
