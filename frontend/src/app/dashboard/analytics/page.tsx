"use client";

import { useEffect, useState } from "react";
import { getDashboardMetrics, getRevenueLift, getDenialRates, formatCurrency } from "@/lib/api";
import { RevenueLiftChart } from "@/components/dashboard/RevenueLiftChart";
import type { DashboardMetrics, RevenueLiftData } from "@/types";
import { useAgencyId } from "@/lib/useAgencyId";
import { useAccessToken } from "@/lib/useAuthenticatedApi";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/Card";
import {
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
} from "@/components/ui/tabs";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Progress } from "@/components/ui/progress";

export default function AnalyticsPage() {
  const agencyId = useAgencyId();
  const token = useAccessToken();
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [revenueLift, setRevenueLift] = useState<RevenueLiftData | null>(null);
  const [denialRates, setDenialRates] = useState<{
    monthly_data: { month: string; denial_rate: number; total_submitted: number }[];
    by_payer: { payer_name?: string; denial_rate: number; total_submitted: number }[];
    summary: { overall_denial_rate: number; trend: string };
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [months, setMonths] = useState(6);

  useEffect(() => {
    if (!agencyId) return;
    const load = async () => {
      setLoading(true);
      try {
        const [m, lift, denial] = await Promise.all([
          getDashboardMetrics(agencyId, token ?? undefined),
          getRevenueLift(agencyId, months, token ?? undefined),
          getDenialRates(agencyId, months, token ?? undefined),
        ]);
        setMetrics(m);
        setRevenueLift(lift);
        setDenialRates(denial as typeof denialRates);
      } catch (err) {
        console.error("Analytics load error:", err);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [agencyId, token, months]);

  const kpis = [
    {
      label: "Clean Claim Rate",
      value: metrics ? `${(metrics.quality.clean_claim_rate * 100).toFixed(1)}%` : "—",
      sub: "Claims paid on first submission",
      good: (metrics?.quality.clean_claim_rate ?? 0) >= 0.95,
    },
    {
      label: "Denial Rate",
      value: metrics ? `${(metrics.quality.denial_rate * 100).toFixed(1)}%` : "—",
      sub: "Claims denied by payer",
      good: (metrics?.quality.denial_rate ?? 1) <= 0.05,
    },
    {
      label: "Avg Coding Confidence",
      value: metrics ? `${(metrics.quality.avg_coding_confidence * 100).toFixed(0)}%` : "—",
      sub: "AI confidence in assigned codes",
      good: (metrics?.quality.avg_coding_confidence ?? 0) >= 0.90,
    },
    {
      label: "Collection Rate",
      value: metrics ? `${(metrics.revenue.collection_rate * 100).toFixed(1)}%` : "—",
      sub: "Paid / billed amount",
      good: (metrics?.revenue.collection_rate ?? 0) >= 0.85,
    },
  ];

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Analytics</h1>
          <p className="mt-1 text-gray-500">Revenue performance and denial rate trends</p>
        </div>
        <Select
          value={String(months)}
          onValueChange={(val) => setMonths(Number(val))}
        >
          <SelectTrigger className="w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {[3, 6, 12, 24].map((m) => (
              <SelectItem key={m} value={String(m)}>
                {m} months
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        {kpis.map((kpi) => (
          <Card key={kpi.label}>
            <CardContent className="pt-5">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                {kpi.label}
              </p>
              {loading ? (
                <Skeleton className="mt-2 h-8 w-24" />
              ) : (
                <p
                  className={`mt-2 text-3xl font-bold ${
                    kpi.good ? "text-emerald-600" : "text-red-600"
                  }`}
                >
                  {kpi.value}
                </p>
              )}
              <p className="mt-1 text-xs text-gray-500">{kpi.sub}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Tabs */}
      <Tabs defaultValue="revenue" className="space-y-6">
        <TabsList className="grid w-full max-w-md grid-cols-2">
          <TabsTrigger value="revenue">Revenue Lift</TabsTrigger>
          <TabsTrigger value="denials">Denial Rates</TabsTrigger>
        </TabsList>

        {/* Revenue Tab */}
        <TabsContent value="revenue">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle>Revenue Lift — AI vs Manual Coding</CardTitle>
                  <CardDescription>
                    Estimated additional revenue captured by AI coding
                  </CardDescription>
                </div>
                {revenueLift && (
                  <div className="text-right">
                    <p className="text-xl font-bold text-emerald-600">
                      +{formatCurrency(revenueLift.summary.total_ai_revenue_lift)}
                    </p>
                    <p className="text-xs text-gray-500">total AI lift ({months}mo)</p>
                  </div>
                )}
              </div>
            </CardHeader>
            <CardContent>
              <RevenueLiftChart data={revenueLift} loading={loading} />
            </CardContent>
          </Card>
        </TabsContent>

        {/* Denials Tab */}
        <TabsContent value="denials">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Monthly Denial Rate */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  Monthly Denial Rate
                  {denialRates?.summary && (
                    <span
                      className={`text-sm font-normal ${
                        denialRates.summary.trend === "improving"
                          ? "text-green-600"
                          : "text-gray-500"
                      }`}
                    >
                      ({denialRates.summary.trend})
                    </span>
                  )}
                </CardTitle>
              </CardHeader>
              <CardContent>
                {loading ? (
                  <div className="space-y-3">
                    {[...Array(6)].map((_, i) => (
                      <Skeleton key={i} className="h-8 w-full" />
                    ))}
                  </div>
                ) : denialRates?.monthly_data ? (
                  <div className="space-y-3">
                    {denialRates.monthly_data.map((row) => (
                      <div key={row.month}>
                        <div className="flex items-center justify-between mb-1 text-xs">
                          <span className="text-gray-600">{row.month}</span>
                          <span className="font-semibold text-gray-900">
                            {(row.denial_rate * 100).toFixed(1)}%
                            <span className="font-normal text-gray-400 ml-1">
                              ({row.total_submitted} claims)
                            </span>
                          </span>
                        </div>
                        <Progress
                          value={Math.min(row.denial_rate * 100 * 5, 100)}
                          className="h-2"
                          indicatorClassName={
                            row.denial_rate > 0.1
                              ? "bg-red-500"
                              : row.denial_rate > 0.05
                              ? "bg-amber-500"
                              : "bg-green-500"
                          }
                        />
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-gray-500">No denial data available</p>
                )}
              </CardContent>
            </Card>

            {/* By Payer */}
            <Card>
              <CardHeader>
                <CardTitle>Denial Rate by Payer</CardTitle>
              </CardHeader>
              <CardContent>
                {loading ? (
                  <div className="space-y-2">
                    {[...Array(5)].map((_, i) => (
                      <Skeleton key={i} className="h-10 w-full" />
                    ))}
                  </div>
                ) : denialRates?.by_payer ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Payer</TableHead>
                        <TableHead className="text-right">Submitted</TableHead>
                        <TableHead className="text-right">Denial Rate</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {denialRates.by_payer.slice(0, 6).map((payer, i) => (
                        <TableRow key={i}>
                          <TableCell className="font-medium text-sm">
                            {payer.payer_name || "Unknown Payer"}
                          </TableCell>
                          <TableCell className="text-right text-sm text-gray-500">
                            {payer.total_submitted}
                          </TableCell>
                          <TableCell className="text-right">
                            <span
                              className={`text-sm font-bold ${
                                payer.denial_rate > 0.15
                                  ? "text-red-600"
                                  : payer.denial_rate > 0.08
                                  ? "text-amber-600"
                                  : "text-green-600"
                              }`}
                            >
                              {(payer.denial_rate * 100).toFixed(1)}%
                            </span>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <p className="text-sm text-gray-500">No payer data available</p>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
