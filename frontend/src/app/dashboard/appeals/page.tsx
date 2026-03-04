"use client";

import { useEffect, useState } from "react";
import { format } from "date-fns";
import {
  MegaphoneIcon,
  DocumentTextIcon,
  SparklesIcon,
  CheckCircleIcon,
  ClockIcon,
  ExclamationCircleIcon,
} from "@heroicons/react/24/outline";
import { SparklesIcon as SparklesSolid } from "@heroicons/react/24/solid";
import { useAccessToken } from "@/lib/useAuthenticatedApi";
import axios from "axios";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { X } from "lucide-react";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface AppealRecord {
  appeal_id: string;
  claim_id: string;
  denial_code?: string;
  denial_reason: string;
  status: string;
  appeal_reference?: string;
  submitted_at?: string;
  created_at: string;
}

interface AppealDetail {
  appeal_id: string;
  claim_id: string;
  denial_code?: string;
  denial_reason: string;
  status: string;
  appeal_reference?: string;
  letter_preview: string;
  submitted_at?: string;
  response_received_at?: string;
  created_at: string;
}

const STATUS_CONFIG: Record<
  string,
  { label: string; variant: "default" | "secondary" | "destructive" | "outline" }
> = {
  generated: { label: "Generated", variant: "secondary" },
  submitted: { label: "Submitted", variant: "default" },
  acknowledged: { label: "Acknowledged", variant: "secondary" },
  approved: { label: "Approved", variant: "default" },
  rejected: { label: "Rejected", variant: "destructive" },
  submission_failed: { label: "Failed", variant: "destructive" },
};

const COMMON_REASONS = [
  "Medical necessity not established",
  "Homebound status not documented",
  "Duplicate claim",
  "Service not covered under plan",
  "Prior authorization required",
  "Documentation incomplete",
];

export default function AppealsPage() {
  const token = useAccessToken();
  const [appeals, setAppeals] = useState<AppealRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [showGenerate, setShowGenerate] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [selectedDetail, setSelectedDetail] = useState<AppealDetail | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Generate form state
  const [claimId, setClaimId] = useState("");
  const [denialReason, setDenialReason] = useState("");
  const [denialCode, setDenialCode] = useState("");

  const loadAppeals = async () => {
    try {
      const client = token
        ? axios.create({
            baseURL: `${API_BASE_URL}/api/v1`,
            headers: { Authorization: `Bearer ${token}` },
          })
        : axios.create({ baseURL: `${API_BASE_URL}/api/v1` });
      const res = await client.get("/appeals/");
      setAppeals(res.data);
    } catch {
      // show empty state
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAppeals();
  }, [token]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleGenerate = async () => {
    setGenerating(true);
    setErrorMsg(null);
    try {
      const client = token
        ? axios.create({
            baseURL: `${API_BASE_URL}/api/v1`,
            headers: { Authorization: `Bearer ${token}` },
          })
        : axios.create({ baseURL: `${API_BASE_URL}/api/v1` });
      await client.post(`/appeals/${claimId}`, {
        denial_reason: denialReason,
        denial_code: denialCode || undefined,
        auto_submit: false,
      });
      setShowGenerate(false);
      setClaimId("");
      setDenialReason("");
      setDenialCode("");
      setSuccessMsg("Appeal letter generated successfully. ARIA has drafted your letter.");
      setTimeout(() => setSuccessMsg(null), 5000);
      await loadAppeals();
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string }; status?: number } };
      setErrorMsg(
        err.response?.data?.detail ||
          "Failed to generate appeal. Check that the claim is in DENIED status."
      );
    } finally {
      setGenerating(false);
    }
  };

  const handleViewLetter = async (appealId: string) => {
    try {
      const client = token
        ? axios.create({
            baseURL: `${API_BASE_URL}/api/v1`,
            headers: { Authorization: `Bearer ${token}` },
          })
        : axios.create({ baseURL: `${API_BASE_URL}/api/v1` });
      const res = await client.get(`/appeals/${appealId}`);
      setSelectedDetail(res.data);
    } catch {
      // ignore
    }
  };

  const stats = {
    total: appeals.length,
    submitted: appeals.filter((a) => ["submitted", "acknowledged"].includes(a.status)).length,
    approved: appeals.filter((a) => a.status === "approved").length,
    pending: appeals.filter((a) => a.status === "generated").length,
  };

  return (
    <div className="p-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="mb-6 flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Appeals</h1>
          <p className="mt-1 text-gray-500 text-sm">
            ARIA drafts CMS-compliant appeal letters for denied claims
          </p>
        </div>
        <Button onClick={() => setShowGenerate(true)}>
          <SparklesIcon className="h-4 w-4 mr-2" />
          Generate Appeal
        </Button>
      </div>

      {/* Success / Error */}
      {successMsg && (
        <Card className="mb-4 border-green-200 bg-green-50">
          <CardContent className="pt-4 flex items-start gap-3">
            <CheckCircleIcon className="h-5 w-5 text-green-600 flex-shrink-0 mt-0.5" />
            <p className="text-sm text-green-800">{successMsg}</p>
          </CardContent>
        </Card>
      )}
      {errorMsg && (
        <Card className="mb-4 border-red-200 bg-red-50">
          <CardContent className="pt-4 flex items-start gap-3">
            <ExclamationCircleIcon className="h-5 w-5 text-red-600 flex-shrink-0 mt-0.5" />
            <p className="text-sm text-red-800 flex-1">{errorMsg}</p>
            <button onClick={() => setErrorMsg(null)} className="text-red-400 hover:text-red-600">
              <X className="h-4 w-4" />
            </button>
          </CardContent>
        </Card>
      )}

      {/* Stats row */}
      <div className="mb-6 grid grid-cols-4 gap-4">
        {[
          { label: "Total Appeals", value: stats.total, color: "text-gray-900" },
          { label: "Pending Review", value: stats.pending, color: "text-blue-600" },
          { label: "Submitted", value: stats.submitted, color: "text-purple-600" },
          { label: "Approved", value: stats.approved, color: "text-green-600" },
        ].map((s) => (
          <Card key={s.label}>
            <CardContent className="pt-4 pb-4">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                {s.label}
              </p>
              <p className={`mt-1 text-2xl font-bold ${s.color}`}>{s.value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Appeals list */}
      <Card>
        <CardContent className="p-0">
          {loading ? (
            <div className="p-6 space-y-3">
              {[...Array(4)].map((_, i) => (
                <Skeleton key={i} className="h-16 rounded-lg" />
              ))}
            </div>
          ) : appeals.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 text-center">
              <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-purple-50">
                <MegaphoneIcon className="h-8 w-8 text-purple-400" />
              </div>
              <h3 className="font-semibold text-gray-900 mb-1">No appeals yet</h3>
              <p className="text-sm text-gray-500 max-w-xs mb-4">
                When a claim is denied, ARIA can draft a professional appeal letter citing CMS
                regulations.
              </p>
              <Button onClick={() => setShowGenerate(true)}>
                <SparklesSolid className="h-4 w-4 mr-2" />
                Generate your first appeal
              </Button>
            </div>
          ) : (
            <div className="divide-y divide-gray-100">
              {/* Table header */}
              <div className="grid grid-cols-[1fr_2fr_140px_100px_100px] gap-4 px-4 py-3 bg-gray-50 rounded-t-xl">
                {["Claim", "Denial Reason", "Status", "Created", ""].map((h) => (
                  <span
                    key={h}
                    className="text-xs font-semibold text-gray-500 uppercase tracking-wide"
                  >
                    {h}
                  </span>
                ))}
              </div>
              {appeals.map((appeal) => {
                const cfg = STATUS_CONFIG[appeal.status] || STATUS_CONFIG.generated;
                return (
                  <div
                    key={appeal.appeal_id}
                    className="grid grid-cols-[1fr_2fr_140px_100px_100px] gap-4 px-4 py-4 items-center hover:bg-gray-50 transition-colors"
                  >
                    <div>
                      <p className="text-xs font-mono text-gray-500">
                        {appeal.claim_id.slice(0, 8)}...
                      </p>
                      {appeal.denial_code && (
                        <span className="inline-block mt-0.5 rounded bg-red-50 px-1.5 py-0.5 text-xs font-medium text-red-700">
                          {appeal.denial_code}
                        </span>
                      )}
                    </div>
                    <p className="text-sm text-gray-700 truncate">{appeal.denial_reason}</p>
                    <div>
                      <Badge variant={cfg.variant}>{cfg.label}</Badge>
                    </div>
                    <p className="text-sm text-gray-500">
                      {format(new Date(appeal.created_at), "MM/dd/yy")}
                    </p>
                    <div className="flex justify-end">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => handleViewLetter(appeal.appeal_id)}
                      >
                        View letter
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* ARIA note */}
      <div className="mt-4 flex items-start gap-3 rounded-xl bg-purple-50 p-4 ring-1 ring-purple-100">
        <SparklesSolid className="h-4 w-4 text-purple-500 flex-shrink-0 mt-0.5" />
        <p className="text-sm text-purple-700">
          <span className="font-semibold">ARIA generates appeal letters</span> citing specific CMS
          regulations, ICD-10 coding guidelines, and homebound criteria. Letters must be reviewed
          and submitted manually via the payer&apos;s portal or by mail.
        </p>
      </div>

      {/* Generate Appeal Dialog */}
      <Dialog open={showGenerate} onOpenChange={(open) => !open && setShowGenerate(false)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-purple-50">
                <SparklesSolid className="h-5 w-5 text-purple-600" />
              </div>
              <div>
                <DialogTitle>Generate Appeal Letter</DialogTitle>
                <p className="text-xs text-gray-500">ARIA will draft a CMS-compliant letter</p>
              </div>
            </div>
          </DialogHeader>

          <div className="space-y-4 py-2">
            <div className="space-y-1.5">
              <Label htmlFor="claim-id">
                Claim ID <span className="text-red-500">*</span>
              </Label>
              <Input
                id="claim-id"
                type="text"
                value={claimId}
                onChange={(e) => setClaimId(e.target.value)}
                placeholder="UUID of the denied claim"
                className="font-mono"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="denial-code">Denial Code (optional)</Label>
              <Input
                id="denial-code"
                type="text"
                value={denialCode}
                onChange={(e) => setDenialCode(e.target.value)}
                placeholder="e.g. CO-50, PR-1, N517"
              />
            </div>

            <div className="space-y-1.5">
              <Label>
                Denial Reason <span className="text-red-500">*</span>
              </Label>
              <div className="flex flex-wrap gap-1.5 mb-2">
                {COMMON_REASONS.map((r) => (
                  <button
                    key={r}
                    onClick={() => setDenialReason(r)}
                    className={`rounded-full px-2.5 py-1 text-xs transition-colors ${
                      denialReason === r
                        ? "bg-purple-600 text-white"
                        : "bg-gray-100 text-gray-600 hover:bg-gray-200"
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
              <textarea
                value={denialReason}
                onChange={(e) => setDenialReason(e.target.value)}
                placeholder="Describe the reason for denial..."
                rows={3}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm
                           text-gray-700 placeholder:text-gray-400 focus:border-ring focus:outline-none
                           focus:ring-1 focus:ring-ring resize-none"
              />
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setShowGenerate(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleGenerate}
              disabled={!claimId.trim() || !denialReason.trim() || generating}
            >
              {generating ? (
                <>
                  <span className="mr-2 h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent" />
                  Generating...
                </>
              ) : (
                <>
                  <SparklesIcon className="h-4 w-4 mr-2" />
                  Generate with ARIA
                </>
              )}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Letter Preview Dialog */}
      <Dialog
        open={!!selectedDetail}
        onOpenChange={(open) => !open && setSelectedDetail(null)}
      >
        <DialogContent className="sm:max-w-2xl max-h-[90vh] flex flex-col">
          <DialogHeader>
            <DialogTitle>Appeal Letter</DialogTitle>
            {selectedDetail && (
              <p className="text-xs text-gray-500 font-mono">
                {selectedDetail.appeal_reference || selectedDetail.appeal_id.slice(0, 16)}
              </p>
            )}
          </DialogHeader>
          <Separator />
          <ScrollArea className="flex-1 min-h-0 max-h-[60vh]">
            <div className="p-4">
              <pre className="whitespace-pre-wrap text-sm text-gray-700 font-sans leading-relaxed">
                {selectedDetail?.letter_preview}
              </pre>
            </div>
          </ScrollArea>
          <Separator />
          <div className="pt-2">
            <p className="text-xs text-gray-500">
              This letter was generated by ARIA. Review and submit via your payer&apos;s portal or
              by mail.
            </p>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
