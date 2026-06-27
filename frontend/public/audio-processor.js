/**
 * AudioWorklet Processor — PCM Resampler
 *
 * Receives mono audio from the microphone at the native sample rate,
 * resamples to 16 kHz using linear interpolation, converts Float32
 * samples to Int16 PCM, and posts the buffer to the main thread.
 *
 * The global `sampleRate` variable is provided by AudioWorkletGlobalScope.
 */

class AudioResampleProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._targetSampleRate = 16000;
  }

  /**
   * Resample a Float32Array from the native sample rate to the target rate
   * using linear interpolation.
   *
   * @param {Float32Array} inputSamples
   * @param {number} inputRate
   * @param {number} outputRate
   * @returns {Float32Array}
   */
  _resample(inputSamples, inputRate, outputRate) {
    if (inputRate === outputRate) {
      return inputSamples;
    }

    const ratio = inputRate / outputRate;
    const outputLength = Math.round(inputSamples.length / ratio);
    const output = new Float32Array(outputLength);

    for (let i = 0; i < outputLength; i++) {
      const srcIndex = i * ratio;
      const srcIndexFloor = Math.floor(srcIndex);
      const srcIndexCeil = Math.min(srcIndexFloor + 1, inputSamples.length - 1);
      const fraction = srcIndex - srcIndexFloor;

      output[i] =
        inputSamples[srcIndexFloor] * (1 - fraction) +
        inputSamples[srcIndexCeil] * fraction;
    }

    return output;
  }

  /**
   * Convert Float32 samples in the range [-1, 1] to Int16 PCM.
   *
   * @param {Float32Array} float32Samples
   * @returns {Int16Array}
   */
  _float32ToInt16(float32Samples) {
    const int16 = new Int16Array(float32Samples.length);

    for (let i = 0; i < float32Samples.length; i++) {
      // Clamp to [-1, 1] then scale to Int16 range
      const clamped = Math.max(-1, Math.min(1, float32Samples[i]));
      int16[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    }

    return int16;
  }

  /**
   * Called by the Audio Worklet runtime for each render quantum (128 frames).
   *
   * @param {Float32Array[][]} inputs
   * @param {Float32Array[][]} _outputs
   * @param {Record<string, Float32Array>} _parameters
   * @returns {boolean}
   */
  process(inputs, _outputs, _parameters) {
    const input = inputs[0];

    // No input channels — mic may not be ready yet
    if (!input || input.length === 0 || input[0].length === 0) {
      return true;
    }

    // Use the first (mono) channel
    const monoChannel = input[0];

    // Resample to 16 kHz
    const resampled = this._resample(monoChannel, sampleRate, this._targetSampleRate);

    // Convert to Int16 PCM
    const pcm = this._float32ToInt16(resampled);

    // Transfer the underlying ArrayBuffer to the main thread
    this.port.postMessage(pcm.buffer, [pcm.buffer]);

    return true;
  }
}

registerProcessor('audio-resample-processor', AudioResampleProcessor);
