class NagoriPcmOutput extends AudioWorkletProcessor {
  constructor() {
    super();
    this.queue = [];
    this.head = 0;
    this.offset = 0;
    this.phase = 0;
    this.rate = 48000;
    this.queuedFrames = 0;
    this.blocks = 0;
    this.port.onmessage = (event) => {
      const message = event.data || {};
      if (message.type === 'pcm' && message.buffer) {
        const samples = new Int16Array(message.buffer);
        if (samples.length < 2 || (samples.length & 1)) return;
        this.rate = Number(message.rate) > 0 ? Number(message.rate) : this.rate;
        this.queue.push(samples);
        this.queuedFrames += samples.length >> 1;
        // Bound latency if the page was backgrounded or the audio context was suspended.
        while (this.queuedFrames > this.rate * 2 && this.head < this.queue.length) {
          const first = this.queue[this.head++];
          this.queuedFrames -= first.length >> 1;
          this.offset = 0;
        }
        this.compact();
      } else if (message.type === 'reset') {
        this.queue = [];
        this.head = 0;
        this.offset = 0;
        this.phase = 0;
        this.queuedFrames = 0;
      }
    };
  }

  compact() {
    if (this.head > 16) {
      this.queue = this.queue.slice(this.head);
      this.head = 0;
    }
  }

  sample(ahead, channel) {
    let index = this.head;
    let frame = this.offset + ahead;
    while (index < this.queue.length) {
      const chunk = this.queue[index];
      const frames = chunk.length >> 1;
      if (frame < frames) return chunk[(frame << 1) + channel];
      frame -= frames;
      index++;
    }
    return 0;
  }

  advanceFrame() {
    if (this.head >= this.queue.length) return;
    this.offset++;
    this.queuedFrames--;
    while (this.head < this.queue.length && this.offset >= (this.queue[this.head].length >> 1)) {
      this.head++;
      this.offset = 0;
    }
    this.compact();
  }

  process(_inputs, outputs) {
    const output = outputs[0];
    if (!output || !output.length) return true;
    const left = output[0];
    const right = output[1] || output[0];
    const ratio = this.rate / sampleRate;
    let peak = 0;
    for (let i = 0; i < left.length; i++) {
      if (this.head >= this.queue.length) {
        left[i] = 0;
        if (right !== left) right[i] = 0;
        continue;
      }
      const l0 = this.sample(0, 0), r0 = this.sample(0, 1);
      const l1 = this.sample(1, 0), r1 = this.sample(1, 1);
      const l = (l0 + (l1 - l0) * this.phase) / 32768;
      const r = (r0 + (r1 - r0) * this.phase) / 32768;
      left[i] = l;
      if (right !== left) right[i] = r;
      peak = Math.max(peak, Math.abs(l), Math.abs(r));
      this.phase += ratio;
      while (this.phase >= 1) {
        this.advanceFrame();
        this.phase -= 1;
      }
    }
    if (++this.blocks % 20 === 0) {
      this.port.postMessage({type: 'nagori-audio-meter', peak, queuedFrames: this.queuedFrames, rate: this.rate});
    }
    return true;
  }
}
registerProcessor('nagori-pcm-output', NagoriPcmOutput);
