"use client";

import { useEffect, useState, useCallback } from "react";
import { getVerificationQueue, approveClaim, rejectClaim } from "@/lib/api";
import { useAgencyId } from "@/lib/useAgencyId";
import { useAccessToken } from "@/lib/useAuthenticatedApi";
import { ClaimCard } from "@/components/verification/ClaimCard";
import type { VerificationQueueItem } from "@/types";
import { Filter, RefreshCw, CheckCircle2, AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const PRIORITY_FILTERS = ["all", "urgent", "high", "normal", "low"] as const;
type PriorityFilter = (typeof PRIORITY_FILTERS)[number];

export default function VerificationQueuePage() {
  const agencyId = useAgencyId();
  const token = useAccessToken();
  const [queue, setQueue] = useState<VerificationQueueItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [filterPriority, setFilterPriority] = useState<PriorityFilter>("all");
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    if (!agencyId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getVerificationQueue(
        { agency_id: agencyId, limit: 30 },
        token ?? undefined
      );
      setQueue(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load verification queue");
    } finally {
      setLoading(false);
    }
  }, [agencyId, token]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  const handleApprove = async (claimId: string, payload: Record<string, unknown>) => {
    setActionLoading(claimId);
    try {
      await approveClaim(claimId, payload, token ?? undefined);
      setQueue((prev) => prev.filter((item) => item.claim_id !== claimId));
      setSuccessMessage("Claim approved and queued for submission.");
      setTimeout(() => setSuccessMessage(null), 4000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to approve claim");
    } finally {
      setActionLoading(null);
    }
  };

  const handleReject = async (claimId: string, reason: string) => {
    setActionLoading(claimId);
    try {
      await rejectClaim(claimId, { rejection_reason: reason }, token ?? undefined);
      setQueue((prev) => prev.filter((item) => item.claim_id !== claimId));
      setSuccessMessage("Claim returned to draft for correction.");
      setTimeout(() => setSuccessMessage(null), 4000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reject claim");
    } finally {
      setActionLoading(null);
    }
  };

  const filteredQueue =
    filterPriority === "all"
      ? queue
      : queue.filter((item) => item.priority === filterPriority);

  const urgentCount = queue.filter((i) => i.priority === "urgent").length;
  const highCount = queue.filter((i) => i.priority === "high").length;
  const avgRisk =
    queue.length > 0
      ? `${((queue.reduce((sum, i) => sum + i.denial_risk_score, 0) / queue.length) * 100).toFixed(0)}%`
      : "—";

  const stats = [
    { label: "Total in Queue", value: queue.length, valueClass: "text-gray-900" },
    { label: "Urgent", value: urgentCount, valueClass: "text-red-600" },
    { label: "High Priority", value: highCount, valueClass: "text-orange-600" },
    { label: "Avg Risk Score", value: avgRisk, valueClass: "text-gray-900" },
  ];

  return (
    <div className="p-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="mb-6 flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Verification Queue</h1>
          <p className="mt-1 text-gray-500">
            Review AI-coded claims before submission to clearinghouse
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={loadQueue}
          disabled={loading}
          className="flex items-center gap-2"
        >
          <RefreshCw className={cn("h-4 w-4", loading && "animate-spin")} />
          Refresh
        </Button>
      </div>

      {/* Stats row */}
      <div className="mb-6 grid grid-cols-4 gap-4">
        {stats.map((stat) => (
          <Card key={stat.label}>
            <CardContent className="p-4 text-center">
              <p className={cn("text-2xl font-bold", stat.valueClass)}>{stat.value}</p>
              <p className="mt-0.5 text-xs text-gray-500">{stat.label}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Filter bar */}
      <div className="mb-4 flex items-center gap-2">
        <Filter className="h-4 w-4 text-gray-400 flex-shrink-0" />
        <span className="text-sm text-gray-600 mr-1">Filter:</span>
        {PRIORITY_FILTERS.map((p) => (
          <button
            key={p}
            onClick={() => setFilterPriority(p)}
            className={cn(
              "rounded-full px-3 py-1 text-xs font-medium capitalize transition-colors",
              filterPriority === p
                ? "bg-slate-700 text-white shadow-sm"
                : "bg-gray-100 text-gray-600 hover:bg-gray-200"
            )}
          >
            {p === "all" ? `All (${queue.length})` : p}
          </button>
        ))}
      </div>

      {/* Success toast */}
      {successMessage && (
        <div className="mb-4 flex items-center gap-2 rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">
          <CheckCircle2 className="h-4 w-4 flex-shrink-0 text-green-600" />
          {successMessage}
        </div>
      )}

      {/* Error banner */}
      {error && (
        <div className="mb-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 flex-shrink-0 text-red-500" />
          {error}
        </div>
      )}

      {/* Loading skeleton */}
      {loading && (
        <div className="space-y-4">
          {[...Array(3)].map((_, i) => (
            <Card key={i}>
              <CardContent className="p-6">
                <div className="mb-4 flex items-center justify-between">
                  <Skeleton className="h-5 w-48" />
                  <Skeleton className="h-6 w-20 rounded-full" />
                </div>
                <div className="grid grid-cols-3 gap-4">
                  {[...Array(3)].map((_, j) => (
                    <Skeleton key={j} className="h-24 rounded-lg" />
                  ))}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Empty state */}
      {!loading && !error && filteredQueue.length === 0 && (
        <div className="py-20 text-center">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-green-100">
            <CheckCircle2 className="h-8 w-8 text-green-600" />
          </div>
          <h3 className="text-lg font-semibold text-gray-900">Queue is clear!</h3>
          <p className="mt-1 text-gray-500">All claims have been reviewed.</p>
        </div>
      )}

      {/* Claim Cards */}
      {!loading && (
        <div className="space-y-4">
          {filteredQueue.map((item) => (
            <ClaimCard
              key={item.claim_id}
              item={item}
              onApprove={handleApprove}
              onReject={handleReject}
              isLoading={actionLoading === item.claim_id}
            />
          ))}
        </div>
      )}
    </div>
  );
}
