"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/ui/Card";
import { readPreferredVoice, savePreferredVoice, speak } from "@/lib/speech";

export function VoicePicker() {
  const [voiceNames, setVoiceNames] = useState<string[]>([]);
  const [selected, setSelected] = useState("");

  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const synthesis = window.speechSynthesis;
    // Browsers load the voice list late and announce it with "voiceschanged".
    function loadVoices(): void {
      setVoiceNames(synthesis.getVoices().map((voice) => voice.name));
      setSelected(readPreferredVoice());
    }
    loadVoices();
    synthesis.addEventListener("voiceschanged", loadVoices);
    return () => synthesis.removeEventListener("voiceschanged", loadVoices);
  }, []);

  function handleChange(name: string): void {
    setSelected(name);
    savePreferredVoice(name);
    speak("This is how I will sound.");
  }

  return (
    <Card title="Spoken replies" titleId="voice-title">
      {voiceNames.length === 0 ? (
        <p className="text-sm text-muted">This browser has no voices to choose from.</p>
      ) : (
        <label className="block text-sm font-medium">
          Voice on this device
          <select
            value={selected}
            onChange={(event) => handleChange(event.target.value)}
            className="mt-1 min-h-11 w-full rounded-md border border-border bg-background px-3 text-base"
          >
            <option value="">System default</option>
            {voiceNames.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
      )}
    </Card>
  );
}
