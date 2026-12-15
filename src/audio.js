// Thunder through WebAudio. The clips are the ones blender/synth_thunder.py writes, the same
// files the Blender edit puts on the film.

import { asset } from "./assets.js";

export class ThunderAudio {
  constructor() {
    this.context = null;
    this.buffers = [];
    this.muted = false;
  }

  /** Has to run inside a user gesture: browsers keep an AudioContext suspended until then. */
  async start() {
    this.context = new AudioContext();
    if (this.context.state === "suspended") await this.context.resume();
    const clips = await Promise.all(
      [0, 1, 2, 3].map((variant) => fetch(asset(`audio/thunder_${variant}.wav`)).then((response) => response.arrayBuffer())),
    );
    this.buffers = await Promise.all(clips.map((data) => this.context.decodeAudioData(data)));
  }

  /**
   * @param variant 0..3, @param delay seconds, @param gain 0..1, @param pan -1 (left) .. 1 (right)
   */
  play(variant, { delay = 0, gain = 1, pan = 0 } = {}) {
    const buffer = this.buffers[variant];
    if (!buffer || this.muted) return;
    const source = this.context.createBufferSource();
    source.buffer = buffer;
    const volume = this.context.createGain();
    volume.gain.value = gain;
    const panner = this.context.createStereoPanner();
    panner.pan.value = Math.max(-1, Math.min(1, pan));
    source.connect(volume).connect(panner).connect(this.context.destination);
    source.start(this.context.currentTime + delay);
  }
}
