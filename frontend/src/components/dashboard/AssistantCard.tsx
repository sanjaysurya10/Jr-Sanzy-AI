"use client";

import { useRef, useState } from "react";
import type { FormEvent } from "react";

import { Card } from "@/components/ui/Card";
import { Orb, type OrbState } from "@/components/ui/Orb";
import { useSendMessage, useUndoAction } from "@/hooks/useAssistant";
import type { AssistantMessageCreate } from "@/lib/api/types";
import { createRecognition, speak, type Recognition } from "@/lib/speech";

const DICTATION_HINT =
  "Voice input isn't available here. Use the microphone key on your keyboard.";

export function AssistantCard() {
  const [text, setText] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [hint, setHint] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const recognitionRef = useRef<Recognition | null>(null);
  const sendMessage = useSendMessage();
  const undoAction = useUndoAction();

  function send(message: string, channel: AssistantMessageCreate["channel"]): void {
    const trimmed = message.trim();
    if (trimmed === "") return;
    setHint(null);
    undoAction.reset();
    sendMessage.mutate(
      { text: trimmed, channel },
      {
        onSuccess: (reply) => {
          setText("");
          if (channel === "pwa_mic") speak(reply.reply_text);
        },
      },
    );
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    send(text, "text");
  }

  function fallBackToKeyboard(): void {
    setHint(DICTATION_HINT);
    inputRef.current?.focus();
  }

  function handleMicClick(): void {
    if (isListening) {
      recognitionRef.current?.stop();
      return;
    }
    const recognition = createRecognition();
    if (recognition === null) {
      fallBackToKeyboard();
      return;
    }
    recognition.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript ?? "";
      setText(transcript);
      send(transcript, "pwa_mic");
    };
    recognition.onerror = () => {
      setIsListening(false);
      fallBackToKeyboard();
    };
    recognition.onend = () => setIsListening(false);
    recognitionRef.current = recognition;
    setHint(null);
    setIsListening(true);
    recognition.start();
  }

  const orbState: OrbState = isListening
    ? "listening"
    : sendMessage.isPending
      ? "thinking"
      : "idle";
  const reply = sendMessage.data;
  const actionId = reply?.action_id ?? null;
  const errorMessage = sendMessage.error?.message ?? undoAction.error?.message ?? null;

  return (
    <Card title="Ask Jr Sanzy" titleId="assistant-title">
      <form onSubmit={handleSubmit} className="flex items-center gap-2">
        <button
          type="button"
          onClick={handleMicClick}
          aria-label={isListening ? "Stop listening" : "Speak a command"}
          aria-pressed={isListening}
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full"
        >
          <Orb state={orbState} size={44} />
        </button>
        <input
          ref={inputRef}
          value={text}
          onChange={(event) => setText(event.target.value)}
          aria-label="Command"
          placeholder="Add task call the bank tomorrow"
          maxLength={500}
          className="min-h-11 min-w-0 flex-1 rounded-md border border-border bg-background px-3 text-base"
        />
        <button
          type="submit"
          disabled={sendMessage.isPending || text.trim() === ""}
          className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
        >
          Send
        </button>
      </form>

      {hint !== null ? <p className="mt-2 text-sm text-muted">{hint}</p> : null}

      <div role="status" className="text-sm">
        {reply !== undefined ? (
          <div className="mt-3">
            <p className="font-medium">{undoAction.data?.reply_text ?? reply.reply_text}</p>
            {reply.reply_detail !== null ? (
              <p className="mt-1 whitespace-pre-line text-muted">{reply.reply_detail}</p>
            ) : null}
            {actionId !== null && undoAction.data === undefined ? (
              <button
                type="button"
                onClick={() => undoAction.mutate(actionId)}
                disabled={undoAction.isPending}
                className="mt-1 min-h-11 text-sm font-medium text-accent hover:underline"
              >
                Undo
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      {errorMessage !== null ? (
        <p role="alert" className="mt-2 text-sm text-critical">
          {errorMessage}
        </p>
      ) : null}
    </Card>
  );
}
