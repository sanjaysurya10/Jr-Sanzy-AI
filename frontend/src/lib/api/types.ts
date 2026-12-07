// Aliases for types generated from the backend's OpenAPI spec (schema.d.ts).
// Nothing here is hand-written; regenerate with `npm run gen:api`.
import type { components } from "@/lib/api/schema";

type Schemas = components["schemas"];

export type TaskRead = Schemas["TaskRead"];
export type TaskCreate = Schemas["TaskCreate"];
export type TaskUpdate = Schemas["TaskUpdate"];
export type TaskList = Schemas["TaskList"];
export type DashboardRead = Schemas["DashboardRead"];
export type TasksByPriority = Schemas["TasksByPriority"];
export type ActivityRead = Schemas["ActivityRead"];
export type PushSubscribeRequest = Schemas["PushSubscribeRequest"];
export type PushTestResult = Schemas["PushTestResult"];
export type VapidPublicKeyRead = Schemas["VapidPublicKeyRead"];
export type UsageSnapshot = Schemas["UsageSnapshot"];
export type UsageSummaryRead = Schemas["UsageSummaryRead"];
export type UsageList = Schemas["UsageList"];
export type UsageRowRead = Schemas["UsageRowRead"];
export type BudgetRead = Schemas["BudgetRead"];
export type BudgetUpdate = Schemas["BudgetUpdate"];
export type ApiKeyCreate = Schemas["ApiKeyCreate"];
export type ApiKeyCreated = Schemas["ApiKeyCreated"];
export type ApiKeyList = Schemas["ApiKeyList"];
export type AssistantMessageCreate = Schemas["AssistantMessageCreate"];
export type AssistantReply = Schemas["AssistantReply"];
export type UndoResult = Schemas["UndoResult"];
export type DecisionList = Schemas["DecisionList"];
export type DecisionRead = Schemas["DecisionRead"];
export type TaskProposal = Schemas["TaskProposal"];
export type EmailItemList = Schemas["EmailItemList"];
export type EmailItemRead = Schemas["EmailItemRead"];
export type GmailConnect = Schemas["GmailConnect"];
export type GmailStatus = Schemas["GmailStatus"];
export type SyncResult = Schemas["SyncResult"];
export type FoodDaySummary = Schemas["FoodDaySummary"];
export type FoodItem = Schemas["FoodItem"];
export type FoodLogCreate = Schemas["FoodLogCreate"];
export type FoodLogList = Schemas["FoodLogList"];
export type FoodLogRead = Schemas["FoodLogRead"];
export type FoodLogUpdate = Schemas["FoodLogUpdate"];
export type SettingsRead = Schemas["SettingsRead"];
export type SettingsUpdate = Schemas["SettingsUpdate"];
export type BriefingRead = Schemas["BriefingRead"];
export type WakeEventList = Schemas["WakeEventList"];
export type MeRead = Schemas["MeRead"];
export type MeUpdate = Schemas["MeUpdate"];
export type ActivityList = Schemas["ActivityList"];
export type JobRunList = Schemas["JobRunList"];

export type TaskPriority = TaskRead["priority"];
export type TaskStatus = TaskRead["status"];

export const PRIORITY_ORDER: readonly TaskPriority[] = ["critical", "high", "normal", "low"];

export const PRIORITY_LABELS: Record<TaskPriority, string> = {
  critical: "Critical",
  high: "High",
  normal: "Normal",
  low: "Low",
};
