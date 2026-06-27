/**
 * Service to capture browser microphone input, resample it using
 * an AudioWorklet, and yield raw Int16 PCM audio buffers.
 */
export class AudioCaptureService {
  private audioContext: AudioContext | null = null;
  private mediaStream: MediaStream | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private workletNode: AudioWorkletNode | null = null;
  private isRecordingState: boolean = false;

  constructor() {}

  /**
   * Request microphone permissions, initialize the Web Audio API context,
   * load the AudioWorklet processor, and begin capturing audio.
   *
   * @param onChunk Callback that receives each Float32Array channel buffer
   *                converted to raw 16kHz Int16 PCM ArrayBuffer.
   */
  async startCapture(onChunk: (pcmBuffer: ArrayBuffer) => void): Promise<void> {
    if (this.isRecordingState) {
      return;
    }

    // 1. Check browser API support
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("Your browser does not support microphone capture APIs.");
    }

    if (!window.AudioContext) {
      throw new Error("Your browser does not support the Web Audio API.");
    }

    // 2. Request mic access
    try {
      this.mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
    } catch (err: any) {
      throw new Error(`Microphone permission denied: ${err.message || err}`);
    }

    // 3. Create AudioContext (runs at native rate e.g. 44.1kHz or 48kHz)
    this.audioContext = new AudioContext();
    this.sourceNode = this.audioContext.createMediaStreamSource(this.mediaStream);

    // 4. Load AudioWorklet module
    try {
      await this.audioContext.audioWorklet.addModule("/audio-processor.js");
    } catch (err: any) {
      this.cleanup();
      throw new Error(
        `Failed to initialize the audio worklet module: ${err.message || err}. ` +
          "Ensure public/audio-processor.js exists and is accessible."
      );
    }

    // 5. Instantiate and connect AudioWorkletNode
    this.workletNode = new AudioWorkletNode(
      this.audioContext,
      "audio-resample-processor"
    );

    // 6. Listen for resampled PCM buffers from processor thread
    this.workletNode.port.onmessage = (event: MessageEvent) => {
      if (this.isRecordingState) {
        onChunk(event.data);
      }
    };

    // Connect flow: Mic source -> Worklet Resampler -> Context Destination (silent)
    this.sourceNode.connect(this.workletNode);
    // Connect to destination but we can also leave it disconnected to avoid hearing ourselves
    // workletNode.connect(this.audioContext.destination);

    this.isRecordingState = true;
  }

  /**
   * Stop recording, disconnect audio nodes, and release the microphone.
   */
  stopCapture(): void {
    this.cleanup();
  }

  /**
   * True if currently recording and streaming mic audio.
   */
  get isRecording(): boolean {
    return this.isRecordingState;
  }

  private cleanup(): void {
    this.isRecordingState = false;

    if (this.workletNode) {
      this.workletNode.disconnect();
      this.workletNode = null;
    }

    if (this.sourceNode) {
      this.sourceNode.disconnect();
      this.sourceNode = null;
    }

    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach((track) => track.stop());
      this.mediaStream = null;
    }

    if (this.audioContext) {
      if (this.audioContext.state !== "closed") {
        this.audioContext.close();
      }
      this.audioContext = null;
    }
  }
}
