import Link from "next/link";

import { FoodTotals } from "@/components/food/FoodTotals";
import { Card } from "@/components/ui/Card";
import type { FoodDaySummary } from "@/lib/api/types";

export function FoodSummary({ summary }: { summary: FoodDaySummary }) {
  return (
    <Card
      title="Food today"
      titleId="food-summary-title"
      action={
        <Link href="/food" className="text-sm font-medium text-accent hover:underline">
          Open
        </Link>
      }
    >
      <FoodTotals summary={summary} />
    </Card>
  );
}
