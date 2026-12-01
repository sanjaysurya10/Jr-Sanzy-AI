import { InstallGuide } from "@/components/settings/InstallGuide";
import { NotificationToggle } from "@/components/settings/NotificationToggle";
import { UsageSection } from "@/components/settings/UsageSection";

export default function SettingsPage() {
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <h1 className="text-xl font-semibold">Settings</h1>
      <NotificationToggle />
      <InstallGuide />
      <UsageSection />
    </div>
  );
}
