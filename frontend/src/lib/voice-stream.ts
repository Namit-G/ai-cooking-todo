const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Helper to convert HTTP URL to WS URL
function getWebSocketUrl(path: string): string {
  const url = new URL(path, API_BASE_URL);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

export interface VoiceMessage {
  type: "status" | "transcript" | "meal_plan" | "error";
  message?: string;
  text?: string;
  data?: any;
}

/**
 * Service managing the real-time WebSocket connection to the backend
 * voice interface proxy.
 */
export class VoiceStreamService {
  private ws: WebSocket | null = null;
  private onMessageCallback: (msg: VoiceMessage) => void;
  private onCloseCallback: () => void;
  private isConnecting: boolean = false;

  constructor(
    onMessage: (msg: VoiceMessage) => void,
    onClose: () => void
  ) {
    this.onMessageCallback = onMessage;
    this.onCloseCallback = onClose;
  }

  /**
   * Connect to the WebSocket voice channel with authorization token.
   *
   * @param token Supabase JWT token string
   */
  connect(token: string): Promise<void> {
    if (this.ws || this.isConnecting) {
      return Promise.resolve();
    }

    this.isConnecting = true;
    const wsUrl = getWebSocketUrl(`/api/voice?token=${encodeURIComponent(token)}`);

    return new Promise((resolve, reject) => {
      try {
        this.ws = new WebSocket(wsUrl);
      } catch (err) {
        this.isConnecting = false;
        reject(err);
        return;
      }

      this.ws.onopen = () => {
        this.isConnecting = false;
        resolve();
      };

      this.ws.onmessage = (event) => {
        try {
          const msg: VoiceMessage = JSON.parse(event.data);
          this.onMessageCallback(msg);
        } catch (err) {
          console.error("Failed to parse incoming WebSocket message:", err);
        }
      };

      this.ws.onerror = (err) => {
        console.error("WebSocket connection error:", err);
        this.onMessageCallback({
          type: "error",
          message: "A connection error occurred.",
        });
      };

      this.ws.onclose = () => {
        this.isConnecting = false;
        this.ws = null;
        this.onCloseCallback();
      };
    });
  }

  /**
   * Stream a raw binary Int16 PCM ArrayBuffer down the WebSocket.
   * Converts the buffer to base64 encoding before sending as JSON.
   */
  sendAudio(pcmBuffer: ArrayBuffer): void {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return;
    }

    // Convert ArrayBuffer to base64 string
    const bytes = new Uint8Array(pcmBuffer);
    let binary = "";
    const len = bytes.byteLength;
    for (let i = 0; i < len; i++) {
      binary += String.fromCharCode(bytes[i]);
    }
    const base64Data = btoa(binary);

    const payload = {
      type: "audio",
      data: base64Data,
    };

    this.ws.send(jsonStringify(payload));
  }

  /**
   * Send a text prompt payload down the active WebSocket connection.
   */
  sendText(content: string): void {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return;
    }

    const payload = {
      type: "text",
      content: content,
    };

    this.ws.send(jsonStringify(payload));
  }

  /**
   * Check if the WebSocket is currently open and active.
   */
  get isConnected(): boolean {
    return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
  }

  /**
   * Disconnect and clean up resources.
   */
  disconnect(): void {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.isConnecting = false;
  }
}

// Safer JSON stringifier
function jsonStringify(obj: any): string {
  try {
    return JSON.stringify(obj);
  } catch {
    return "";
  }
}
