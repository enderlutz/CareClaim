"use client";

import { useCurrentUser } from "@/hooks/useCurrentUser";
import { useEffect, useState } from "react";
import { MetricsGrid } from "@/components/dashboard/MetricsGrid";
import { RevenueLiftChart } from "@/components/dashboard/RevenueLiftChart";
import { getDashboardMetrics, getRevenueLift, formatCurrency } from "@/lib/api";
import { useAgencyId } from "@/lib/useAgencyId";
import { useAccessToken } from "@/lib/useAuthenticatedApi";
import type { DashboardMetrics, RevenueLiftData } from "@/types";
import {
  ShieldCheckIcon,
  CurrencyDollarIcon,
  DocumentCheckIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/outline";
import { SparklesIcon as SparklesSolid } from "@heroicons/react/24/solid";
import { Sparkles } from "lucide-react";
import Link from "next/link";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/Button";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";

export default function DashboardPage() {
  const { user } = useCurrentUser();
  const agencyId = useAgencyId();
  const token = useAccessToken();
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [revenueLift, setRevenueLift] = useState<RevenueLiftData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!agencyId) return;

    const load = async () => {
      try {
        const [metricsData, liftData] = await Promise.all([
          getDashboardMetrics(agencyId, token ?? undefined),
          getRevenueLift(agencyId, 6, token ?? undefined),
        ]);
        setMetrics(metricsData);
        setRevenueLift(liftData);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load dashboard data");
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [agencyId, token]);

  const greeting = () => {
    const hour = new Date().getHours();
    if (hour < 12) return "Good morning";
    if (hour < 17) return "Good afternoon";
    return "Good evening";
  };

  const firstName = user?.given_name || user?.name?.split(" ")[0] || user?.email?.split("@")[0] || "there";

  const briefingItems = metrics
    ? [
        {
          icon: DocumentCheckIcon,
          label: "Claims reviewed this month",
          value: String(metrics.this_month.claims_count),
          color: "text-blue-300",
          bg: "bg-blue-500/10",
        },
        {
          icon: ExclamationTriangleIcon,
          label: "Awaiting your review",
          value: String(metrics.claims.pending_review),
          color: "text-amber-300",
          bg: "bg-amber-500/10",
        },
        {
          icon: ShieldCheckIcon,
          label: "Clean claim rate",
          value: `${(metrics.quality.clean_claim_rate * 100).toFixed(0)}%`,
          color: "text-green-300",
          bg: "bg-green-500/10",
        },
        {
          icon: CurrencyDollarIcon,
          label: "Revenue this month",
          value: formatCurrency(metrics.this_month.billed_amount),
          color: "text-purple-300",
          bg: "bg-purple-500/10",
        },
      ]
    : null;

  return (
    <div className="p-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="mb-6">
        <p className="text-sm font-medium text-gray-400 mb-0.5 uppercase tracking-wide">
          {new Date().toLocaleDateString("en-US", {
            weekday: "long",
            month: "long",
            day: "numeric",
          })}
        </p>
        <h1 className="text-2xl font-bold text-gray-900">
          {`${greeting()}, ${firstName}.`}
        </h1>
        <p className="mt-0.5 text-gray-500 text-sm">
          Here&apos;s ARIA&apos;s briefing for today.
        </p>
      </div>

      {/* Error state */}
      {error && (
        <Card className="mb-6 border-red-200 bg-red-50">
          <CardContent className="pt-4">
            <p className="text-sm text-red-700">
              <strong>Error loading dashboard:</strong> {error}
            </p>
          </CardContent>
        </Card>
      )}

      {/* ARIA Briefing Banner */}
      <Card className="mb-8 overflow-hidden border-0 bg-gradient-to-br from-slate-900 to-slate-800 shadow-lg text-white">
        <CardContent className="p-6">
          <div className="flex items-center gap-2 mb-4">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-white/15">
              <SparklesSolid className="h-4 w-4 text-amber-300" />
            </div>
            <span className="text-sm font-semibold text-white">ARIA&apos;s Activity</span>
            <div className="flex items-center gap-1.5 ml-auto">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-green-400" />
              <span className="text-xs text-white/50">Pipeline active</span>
            </div>
          </div>

          {loading ? (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              {[...Array(4)].map((_, i) => (
                <Skeleton key={i} className="h-16 rounded-xl bg-white/10" />
              ))}
            </div>
          ) : briefingItems ? (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              {briefingItems.map((item) => (
                <div key={item.label} className={`rounded-xl ${item.bg} px-4 py-3`}>
                  <div className="flex items-center gap-2 mb-1">
                    <item.icon className={`h-4 w-4 ${item.color}`} />
                  </div>
                  <p className={`text-xl font-bold ${item.color}`}>{item.value}</p>
                  <p className="text-xs text-white/50 leading-snug mt-0.5">{item.label}</p>
                </div>
              ))}
            </div>
          ) : null}

          {/* Action strip */}
          {metrics && metrics.claims.pending_review > 0 && (
            <>
              <Separator className="mt-5 mb-3 bg-white/10" />
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-amber-300" />
                  <p className="text-sm text-white/80">
                    <span className="font-semibold text-white">
                      {metrics.claims.pending_review} claims
                    </span>{" "}
                    need your approval before ARIA can submit them
                  </p>
                </div>
                <Button
                  asChild
                  size="sm"
                  className="bg-white text-slate-900 hover:bg-white/90 font-semibold text-xs"
                >
                  <Link href="/dashboard/verification">Review now →</Link>
                </Button>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Metrics Grid */}
      <MetricsGrid metrics={metrics} loading={loading} />

      {/* Charts Row */}
      <div className="mt-8 grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Revenue Lift Chart */}
        <Card className="xl:col-span-2">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between">
              <div>
                <CardTitle className="text-base font-semibold">AI Revenue Lift</CardTitle>
                <p className="text-sm text-gray-500 mt-0.5">
                  Additional revenue captured by ARIA vs manual coding — last 6 months
                </p>
              </div>
              {revenueLift && (
                <div className="text-right">
                  <p className="text-2xl font-bold text-emerald-600">
                    ${(revenueLift.summary.total_ai_revenue_lift / 1000).toFixed(0)}K
                  </p>
                  <p className="text-xs text-gray-500">total AI lift</p>
                </div>
              )}
            </div>
          </CardHeader>
          <CardContent>
            <RevenueLiftChart data={revenueLift} loading={loading} />
          </CardContent>
        </Card>

        {/* Claim Status Summary */}
        <Card className="flex flex-col">
          <CardHeader className="pb-2">
            <CardTitle className="text-base font-semibold">Claims by Status</CardTitle>
          </CardHeader>
          <CardContent className="flex-1 flex flex-col">
            {loading ? (
              <div className="space-y-3 flex-1">
                {[...Array(5)].map((_, i) => (
                  <Skeleton key={i} className="h-8 rounded-lg" />
                ))}
              </div>
            ) : metrics ? (
              <div className="space-y-3 flex-1">
                {[
                  {
                    label: "Pending Review",
                    value: metrics.claims.pending_review,
                    color: "bg-amber-500",
                  },
                  { label: "Approved", value: metrics.claims.approved, color: "bg-green-500" },
                  { label: "Submitted", value: metrics.claims.submitted, color: "bg-blue-500" },
                  { label: "Paid", value: metrics.claims.paid, color: "bg-emerald-500" },
                  { label: "Denied", value: metrics.claims.denied, color: "bg-red-500" },
                ].map(({ label, value, color }) => {
                  const pct =
                    metrics.claims.total > 0 ? (value / metrics.claims.total) * 100 : 0;
                  return (
                    <div key={label}>
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-sm text-gray-600">{label}</span>
                        <span className="text-sm font-semibold text-gray-900">{value}</span>
                      </div>
                      <Progress
                        value={pct}
                        className="h-2"
                        indicatorClassName={color}
                      />
                    </div>
                  );
                })}
              </div>
            ) : null}

            {/* ARIA monitoring footer */}
            <div className="mt-4 flex items-center gap-2 pt-4 border-t border-gray-100">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-green-500" />
              <p className="text-xs text-gray-400">ARIA is monitoring all submitted claims</p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
