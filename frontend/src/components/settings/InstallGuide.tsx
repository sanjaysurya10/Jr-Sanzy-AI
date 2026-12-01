import { Card } from "@/components/ui/Card";

const INSTALL_STEPS: readonly string[] = [
  "In Safari, tap the Share button.",
  "Choose Add to Home Screen.",
  "Open Jr Sanzy from the new home screen icon.",
];

export function InstallGuide() {
  return (
    <Card title="Install on iPhone" titleId="install-guide-title">
      <p className="mb-3 text-sm text-muted">
        Push notifications on iPhone only work once Jr Sanzy is installed.
      </p>
      <ol className="flex flex-col gap-2">
        {INSTALL_STEPS.map((step, index) => (
          <li key={step} className="flex items-center gap-3 text-sm">
            <span
              aria-hidden="true"
              className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-accent bg-accent-soft text-xs font-medium text-accent"
            >
              {index + 1}
            </span>
            {step}
          </li>
        ))}
      </ol>
    </Card>
  );
}
