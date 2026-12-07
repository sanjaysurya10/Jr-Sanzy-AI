import { ApiKeysSection } from "@/components/settings/ApiKeysSection";
import { DataSection } from "@/components/settings/DataSection";
import { ProfileSection } from "@/components/settings/ProfileSection";
import { WakeSettings } from "@/components/settings/WakeSettings";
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
      <ProfileSection />
      <NotificationToggle />
      <WakeSettings />
      <InstallGuide />
      <VoicePicker />
      <NutritionTargets />
      <GmailSection />
      <JobPreferences />
      <ApiKeysSection />
      <UsageSection />
      <DataSection />
    </div>
  );
}
