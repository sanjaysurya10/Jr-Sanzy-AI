import { ApiKeysSection } from "@/components/settings/ApiKeysSection";
import { GmailSection } from "@/components/settings/GmailSection";
import { InstallGuide } from "@/components/settings/InstallGuide";
import { NutritionTargets } from "@/components/settings/NutritionTargets";
import { JobPreferences } from "@/components/settings/JobPreferences";
import { NotificationToggle } from "@/components/settings/NotificationToggle";
import { UsageSection } from "@/components/settings/UsageSection";
import { VoicePicker } from "@/components/settings/VoicePicker";

export default function SettingsPage() {
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <h1 className="text-xl font-semibold">Settings</h1>
      <NotificationToggle />
      <InstallGuide />
      <VoicePicker />
      <NutritionTargets />
      <GmailSection />
      <JobPreferences />
      <ApiKeysSection />
      <UsageSection />
    </div>
  );
}
