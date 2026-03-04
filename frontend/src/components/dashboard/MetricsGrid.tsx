import type { DashboardMetrics } from "@/types";
import { clsx } from "clsx";
import { ArrowUpIcon, ArrowDownIcon } from "@heroicons/react/20/solid";
import { formatCurrency } from "@/lib/api";

interface MetricsGridProps {
  metrics: DashboardMetrics | null;
  loading: boolean;
}

interface MetricCardProps {
  label: string;
  value: string;
  sub?: string;
  change?: number;
  changeLabel?: string;
  accent?: string;
  loading: boolean;
}

function MetricCard({ label, value, sub, change, changeLabel, accent = "text-gray-900", loading }: MetricCardProps) {
  const isPositive = (change ?? 0) >= 0;
  return (
    <div className="card p-5">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">{label}</p>
      {loading ? (
        <div className="mt-2 space-y-2">
          <div className="h-8 w-32 rounded bg-gray-100 animate-pulse" />
          <div className="h-3 w-24 rounded bg-gray-100 animate-pulse" />
        </div>
      ) : (
        <>
          <p className={clsx("mt-2 text-3xl font-bold tabular-nums", accent)}>{value}</p>
          {(sub || change != null) && (
            <div className="mt-1.5 flex items-center gap-2">
              {change != null && (
                <span className={clsx(
                  "flex items-center gap-0.5 text-xs font-medium",
                  isPositive ? "text-medical-600" : "text-red-600"
                )}>
                  {isPositive ? (
                    <ArrowUpIcon className="h-3 w-3" />
                  ) : (
                    <ArrowDownIcon className="h-3 w-3" />
                  )}
                  {Math.abs(change).toFixed(1)}%
                </span>
              )}
              {sub && <span className="text-xs text-gray-500">{sub}</span>}
              {changeLabel && <span className="text-xs text-gray-400">{changeLabel}</span>}
            </div>
          )}
        </>
      )}
    </div>
  );
}

export function MetricsGrid({ metrics, loading }: MetricsGridProps) {
  const cards = [
    {
      label: "Total Billed (All Time)",
      value: metrics ? formatCurrency(metrics.revenue.total_billed) : "—",
      sub: `${formatCurrency(metrics?.revenue.total_paid)} collected`,
      accent: "text-gray-900",
    },
    {
      label: "This Month",
      value: metrics ? formatCurrency(metrics.this_month.billed_amount) : "—",
      change: metrics?.mom_change.billed_pct,
      changeLabel: "vs last month",
      accent: "text-primary-700",
    },
    {
      label: "Clean Claim Rate",
      value: metrics ? `${(metrics.quality.clean_claim_rate * 100).toFixed(1)}%` : "—",
      sub: "First-pass acceptance rate",
      accent: (metrics?.quality.clean_claim_rate ?? 0) >= 0.95 ? "text-medical-600" : "text-amber-600",
    },
    {
      label: "Denial Rate",
      value: metrics ? `${(metrics.quality.denial_rate * 100).toFixed(1)}%` : "—",
      sub: "Claims denied by payer",
      accent: (metrics?.quality.denial_rate ?? 1) <= 0.05 ? "text-medical-600" : "text-red-600",
    },
    {
      label: "Pending Review",
      value: metrics ? String(metrics.claims.pending_review) : "—",
      sub: "Claims in verification queue",
      accent: (metrics?.claims.pending_review ?? 0) > 0 ? "text-amber-600" : "text-gray-900",
    },
    {
      label: "Avg AI Confidence",
      value: metrics ? `${(metrics.quality.avg_coding_confidence * 100).toFixed(0)}%` : "—",
      sub: "Coding accuracy score",
      accent: (metrics?.quality.avg_coding_confidence ?? 0) >= 0.90 ? "text-medical-600" : "text-amber-600",
    },
    {
      label: "Avg Denial Risk",
      value: metrics ? `${(metrics.quality.avg_denial_risk_score * 100).toFixed(0)}%` : "—",
      sub: "Pre-submission risk score",
      accent: (metrics?.quality.avg_denial_risk_score ?? 1) <= 0.20 ? "text-medical-600" : "text-orange-600",
    },
    {
      label: "Claims This Month",
      value: metrics ? String(metrics.this_month.claims_count) : "—",
      change: metrics?.mom_change.claims_pct,
      changeLabel: "vs last month",
      accent: "text-gray-900",
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
      {cards.map((card) => (
        <MetricCard key={card.label} loading={loading} {...card} />
      ))}
    </div>
  );
}
