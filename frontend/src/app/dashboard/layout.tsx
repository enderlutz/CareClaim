"use client";

import { useCurrentUser } from "@/hooks/useCurrentUser";
import { doSignOut } from "@/lib/pkce-auth";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import {
  ChartBarIcon,
  CheckCircleIcon,
  ClipboardDocumentListIcon,
  CloudArrowUpIcon,
  Cog6ToothIcon,
  HomeIcon,
  MegaphoneIcon,
  ArrowLeftOnRectangleIcon,
} from "@heroicons/react/24/outline";
import { clsx } from "clsx";
import { Sparkles } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Separator } from "@/components/ui/separator";
import { ARIAChat, FloatingChatButton } from "@/components/ARIAChat";
import { useAccessToken } from "@/lib/useAuthenticatedApi";

const workflowNav = [
  { name: "Dashboard", href: "/dashboard", icon: HomeIcon },
  {
    name: "Verification Queue",
    href: "/dashboard/verification",
    icon: CheckCircleIcon,
    badge: "queue",
  },
  { name: "Claims", href: "/dashboard/claims", icon: ClipboardDocumentListIcon },
  { name: "Appeals", href: "/dashboard/appeals", icon: MegaphoneIcon },
];

const insightsNav = [
  { name: "Analytics", href: "/dashboard/analytics", icon: ChartBarIcon },
  { name: "Upload Files", href: "/dashboard/upload", icon: CloudArrowUpIcon },
];

const adminNav = [
  { name: "Settings", href: "/dashboard/settings", icon: Cog6ToothIcon },
];

function NavItem({
  item,
  isActive,
}: {
  item: { name: string; href: string; icon: React.ElementType; badge?: string };
  isActive: boolean;
}) {
  return (
    <Link
      href={item.href}
      className={clsx(
        "group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-all",
        isActive
          ? "bg-slate-700 text-white shadow-sm"
          : "text-slate-400 hover:bg-slate-800 hover:text-white"
      )}
    >
      <item.icon
        className={clsx(
          "flex-shrink-0 transition-colors",
          isActive ? "text-white" : "text-slate-500 group-hover:text-white"
        )}
        style={{ width: "1.125rem", height: "1.125rem" }}
        aria-hidden
      />
      <span className="flex-1">{item.name}</span>
      {item.badge === "queue" && (
        <span className="rounded-full bg-amber-500/90 px-1.5 py-0.5 text-xs font-bold text-white shadow-sm">
          •
        </span>
      )}
    </Link>
  );
}

function NavSection({
  label,
  items,
  pathname,
}: {
  label: string;
  items: typeof workflowNav;
  pathname: string;
}) {
  return (
    <div className="mb-4">
      <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
        {label}
      </p>
      <div className="space-y-0.5">
        {items.map((item) => {
          const isActive =
            pathname === item.href ||
            (item.href !== "/dashboard" && pathname.startsWith(item.href));
          return <NavItem key={item.name} item={item} isActive={isActive} />;
        })}
      </div>
    </div>
  );
}

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { user } = useCurrentUser();
  const pathname = usePathname();
  const token = useAccessToken();
  const [chatOpen, setChatOpen] = useState(false);

  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="flex w-60 flex-col bg-slate-900 text-white shadow-xl">
        {/* Logo */}
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/10 ring-1 ring-white/20">
            <Sparkles className="h-5 w-5 text-amber-300" aria-hidden />
          </div>
          <div>
            <p className="text-[10px] tracking-widest font-semibold text-slate-400 uppercase">
              CareClaim
            </p>
            <p className="text-base font-bold leading-none text-white">ARIA</p>
          </div>
        </div>

        {/* AI Status Bar */}
        <div className="mx-3 mb-4 rounded-lg bg-white/5 px-3 py-2.5 ring-1 ring-white/10">
          <div className="flex items-center gap-2">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-green-400 opacity-60" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-green-400" />
            </span>
            <p className="text-xs font-medium text-white/80">AI Active</p>
          </div>
          <p className="mt-0.5 text-[10px] text-slate-500 leading-snug">
            AI pipeline monitoring your claims
          </p>
        </div>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto px-3 py-1">
          <NavSection label="Workflows" items={workflowNav} pathname={pathname} />
          <NavSection label="Insights" items={insightsNav} pathname={pathname} />
          <Separator className="my-2 bg-slate-800" />
          <NavSection label="Admin" items={adminNav} pathname={pathname} />
        </nav>

        {/* Chat with ARIA button */}
        <div className="px-3 pb-2">
          <Button
            variant="outline"
            onClick={() => setChatOpen(true)}
            className="w-full justify-start gap-3 border-slate-700 bg-slate-800/60 text-white
                       hover:bg-slate-700 hover:text-white hover:border-slate-600"
          >
            <Sparkles className="h-4 w-4 flex-shrink-0 text-slate-400" />
            <span className="flex-1 text-left">Chat with ARIA</span>
            <span className="rounded-full bg-slate-700 px-1.5 py-0.5 text-[10px] font-bold text-slate-300">
              AI
            </span>
          </Button>
        </div>

        {/* User info + Sign out */}
        <div className="border-t border-slate-800 px-3 py-4">
          {user && (
            <div className="mb-3 flex items-center gap-3 px-2">
              <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-slate-700 text-sm font-semibold ring-2 ring-slate-600">
                {user.name?.[0]?.toUpperCase() ||
                  user.email?.[0]?.toUpperCase() ||
                  "U"}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-white">
                  {user.name}
                </p>
                <p className="truncate text-xs text-slate-400">{user.email}</p>
              </div>
            </div>
          )}
          <button
            onClick={() => doSignOut()}
            className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium
                       text-slate-400 hover:bg-slate-800 hover:text-white transition-colors"
          >
            <ArrowLeftOnRectangleIcon
              className="flex-shrink-0"
              style={{ width: "1.125rem", height: "1.125rem" }}
              aria-hidden
            />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-y-auto">
        {children}
      </main>

      {/* ARIA Chat Panel */}
      <ARIAChat
        isOpen={chatOpen}
        onClose={() => setChatOpen(false)}
        token={token}
      />

      {/* Floating chat button (visible when panel is closed) */}
      <FloatingChatButton
        onClick={() => setChatOpen(true)}
        isOpen={chatOpen}
      />
    </div>
  );
}
