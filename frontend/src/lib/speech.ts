// The browser's own speech recognition and synthesis (FR-VOICE-1, FR-VOICE-7).
// No audio is recorded or uploaded by the app.

interface RecognitionResultEvent {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}

export interface Recognition {
  lang: string;
  interimResults: boolean;
  onresult: ((event: RecognitionResultEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type RecognitionConstructor = new () => Recognition;

const VOICE_STORAGE_KEY = "jr-sanzy-voice";

export function createRecognition(): Recognition | null {
  if (typeof window === "undefined") return null;
  const speechWindow = window as Window & {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  };
  const Constructor = speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition;
  if (Constructor === undefined) return null;
  const recognition = new Constructor();
  recognition.lang = "en-IE";
  recognition.interimResults = false;
  return recognition;
}

export function readPreferredVoice(): string {
  try {
    return window.localStorage.getItem(VOICE_STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function savePreferredVoice(name: string): void {
  try {
    window.localStorage.setItem(VOICE_STORAGE_KEY, name);
  } catch {
    // Storage can be unavailable in private windows; the default voice is used then.
  }
}

export function speak(text: string): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const utterance = new SpeechSynthesisUtterance(text);
  const preferred = readPreferredVoice();
  const voice = window.speechSynthesis.getVoices().find((option) => option.name === preferred);
  if (voice !== undefined) utterance.voice = voice;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}
