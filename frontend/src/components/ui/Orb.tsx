export type OrbState = "idle" | "thinking" | "listening" | "alert";

interface OrbProps {
  state?: OrbState;
  size?: number;
}

export function Orb({ state = "idle", size = 32 }: OrbProps) {
  const color = state === "alert" ? "var(--high)" : "var(--accent)";
  const isPulsing = state === "listening" || state === "alert";
  const isThinking = state === "thinking";

  return (
    <svg
      viewBox="0 0 100 100"
      width={size}
      height={size}
      aria-hidden="true"
      data-orb-state={state}
      className="shrink-0"
    >
      {isPulsing ? (
        <>
          <circle className="orb-pulse-ring" cx="50" cy="50" r="24" fill="none" stroke={color} strokeWidth="2" />
          <circle
            className="orb-pulse-ring"
            style={{ animationDelay: "1.2s" }}
            cx="50"
            cy="50"
            r="24"
            fill="none"
            stroke={color}
            strokeWidth="2"
          />
        </>
      ) : null}
      <circle
        className={isThinking ? "orb-spin-ring" : undefined}
        cx="50"
        cy="50"
        r="38"
        fill="none"
        stroke={isThinking ? color : "var(--border)"}
        strokeWidth="2"
        strokeDasharray={isThinking ? "20 12" : "3 7"}
      />
      <circle cx="50" cy="50" r="24" fill="var(--accent-soft)" stroke={color} strokeWidth="3" />
      <circle className={state === "idle" ? "orb-core" : undefined} cx="50" cy="50" r="10" fill={color} />
    </svg>
  );
}
