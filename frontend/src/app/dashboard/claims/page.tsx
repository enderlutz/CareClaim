"use client";

import { useEffect, useState } from "react";
import { getClaims, formatCurrency, getStatusColor } from "@/lib/api";
import type { Claim, ClaimStatus } from "@/types";
import { format } from "date-fns";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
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
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const STATUS_OPTIONS: { value: ClaimStatus | "all"; label: string }[] = [
  { value: "all", label: "All Statuses" },
  { value: "DRAFT", label: "Draft" },
  { value: "PENDING_REVIEW", label: "Pending Review" },
  { value: "APPROVED", label: "Approved" },
  { value: "SUBMITTED", label: "Submitted" },
  { value: "PAID", label: "Paid" },
  { value: "DENIED", label: "Denied" },
  { value: "APPEALING", label: "Appealing" },
];

export default function ClaimsPage() {
  const [claims, setClaims] = useState<Claim[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<ClaimStatus | "">("");
  const [loading, setLoading] = useState(true);
  const pageSize = 25;

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const result = await getClaims({
          page,
          page_size: pageSize,
          ...(statusFilter ? { status: statusFilter } : {}),
        });
        setClaims(result.items);
        setTotal(result.total);
      } catch (err) {
        console.error("Failed to load claims:", err);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [page, statusFilter]);

  const totalPages = Math.ceil(total / pageSize);

  return (
    <div className="p-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Claims</h1>
          <p className="mt-1 text-gray-500">
            {total} total claims across all episodes
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="mb-4 flex items-center gap-3">
        <Select
          value={statusFilter || "all"}
          onValueChange={(val) => {
            setStatusFilter(val === "all" ? "" : (val as ClaimStatus));
            setPage(1);
          }}
        >
          <SelectTrigger className="w-48">
            <SelectValue placeholder="All Statuses" />
          </SelectTrigger>
          <SelectContent>
            {STATUS_OPTIONS.map((opt) => (
              <SelectItem key={opt.value} value={opt.value}>
                {opt.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* Table */}
      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Patient ID</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Episode Dates</TableHead>
                <TableHead>Payer</TableHead>
                <TableHead>Billed</TableHead>
                <TableHead>Risk</TableHead>
                <TableHead>Confidence</TableHead>
                <TableHead>Updated</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading ? (
                [...Array(8)].map((_, i) => (
                  <TableRow key={i}>
                    {[...Array(8)].map((_, j) => (
                      <TableCell key={j}>
                        <Skeleton className="h-4 w-full" />
                      </TableCell>
                    ))}
                  </TableRow>
                ))
              ) : claims.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={8} className="py-12 text-center text-gray-500">
                    No claims found
                  </TableCell>
                </TableRow>
              ) : (
                claims.map((claim) => (
                  <TableRow key={claim.id}>
                    <TableCell className="font-mono text-xs text-gray-600">
                      {claim.patient_id.slice(0, 8)}...
                    </TableCell>
                    <TableCell>
                      <span
                        className={cn(
                          "inline-flex items-center rounded-md px-2.5 py-0.5 text-xs font-semibold",
                          getStatusColor(claim.status)
                        )}
                      >
                        {claim.status.replace(/_/g, " ")}
                      </span>
                    </TableCell>
                    <TableCell className="text-sm text-gray-700">
                      {claim.episode_start_date
                        ? format(new Date(claim.episode_start_date), "MM/dd/yyyy")
                        : "—"}
                      {claim.episode_end_date && (
                        <span className="text-gray-400">
                          {" – "}
                          {format(new Date(claim.episode_end_date), "MM/dd/yyyy")}
                        </span>
                      )}
                    </TableCell>
                    <TableCell className="text-sm text-gray-700">
                      {claim.payer_name || "—"}
                    </TableCell>
                    <TableCell className="text-sm font-medium text-gray-900">
                      {formatCurrency(claim.billed_amount)}
                    </TableCell>
                    <TableCell>
                      {claim.denial_risk_score != null ? (
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-16 rounded-full bg-gray-100">
                            <div
                              className={`h-1.5 rounded-full ${
                                claim.denial_risk_score >= 0.75
                                  ? "bg-red-500"
                                  : claim.denial_risk_score >= 0.5
                                  ? "bg-orange-500"
                                  : claim.denial_risk_score >= 0.25
                                  ? "bg-amber-500"
                                  : "bg-green-500"
                              }`}
                              style={{ width: `${claim.denial_risk_score * 100}%` }}
                            />
                          </div>
                          <span className="text-xs text-gray-600">
                            {Math.round(claim.denial_risk_score * 100)}%
                          </span>
                        </div>
                      ) : (
                        "—"
                      )}
                    </TableCell>
                    <TableCell className="text-sm text-gray-600">
                      {claim.coding_confidence != null
                        ? `${Math.round(claim.coding_confidence * 100)}%`
                        : "—"}
                    </TableCell>
                    <TableCell className="text-xs text-gray-500">
                      {format(new Date(claim.updated_at), "MM/dd HH:mm")}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="mt-4 flex items-center justify-between text-sm text-gray-600">
          <p>
            Showing {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total}
          </p>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page === 1}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={page === totalPages}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
