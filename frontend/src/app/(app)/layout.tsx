import type { ReactNode } from "react";

import { AuthGuard } from "@/components/auth/AuthGuard";
import { BottomNav } from "@/components/layout/BottomNav";
import { LiveHeader, LiveSidebar } from "@/components/layout/LiveChrome";

// Everything here sits behind a client-side login check, so there is no content to
// validate for instant navigation. Documented opt-out in the Next.js instant-navigation guide.
export const instant = false;

interface AppLayoutProps {
  children: ReactNode;
}

export default function AppLayout({ children }: AppLayoutProps) {
  return (
    <AuthGuard>
      <LiveSidebar />
      <div className="flex min-h-dvh flex-col md:pl-16 lg:pl-56">
        <LiveHeader />
        <main className="flex-1 px-4 pb-[calc(5rem+env(safe-area-inset-bottom))] pt-4 md:pb-8 lg:px-6">
          {children}
        </main>
      </div>
      <BottomNav />
    </AuthGuard>
  );
}
