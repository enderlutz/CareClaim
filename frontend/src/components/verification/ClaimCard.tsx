"use client";

import { useState } from "react";
import type { VerificationQueueItem, ICD10Code, CPTCode, HCPCSCode, SuggestedCode } from "@/types";
import { Button } from "@/components/ui/Button";
import { formatCurrency } from "@/lib/api";
import {
  ChevronDownIcon,
  ChevronUpIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  CheckIcon,
  XMarkIcon,
  InformationCircleIcon,
  PlusCircleIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import { SparklesIcon as SparklesSolid } from "@heroicons/react/24/solid";
import { format } from "date-fns";
import { clsx } from "clsx";

interface ClaimCardProps {
  item: VerificationQueueItem;
  onApprove: (claimId: string, payload: Record<string, unknown>) => Promise<void>;
  onReject: (claimId: string, reason: string) => Promise<void>;
  isLoading: boolean;
}

interface ConfidenceBarProps {
  value: number;
  size?: "sm" | "md";
}

function ConfidenceBar({ value, size = "md" }: ConfidenceBarProps) {
  const pct = Math.round(value * 100);
  const colorClass =
    value >= 0.90 ? "bg-medical-500" :
    value >= 0.75 ? "bg-amber-400" :
    value >= 0.60 ? "bg-orange-400" : "bg-red-400";

  return (
    <div className="flex items-center gap-2">
      <div className={clsx("rounded-full bg-gray-100 overflow-hidden", size === "sm" ? "h-1 w-16" : "h-1.5 w-20")}>
        <div
          className={`h-full rounded-full transition-all duration-500 ${colorClass}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className={clsx("font-semibold tabular-nums", size === "sm" ? "text-xs" : "text-sm",
        value >= 0.90 ? "text-medical-700" : value >= 0.75 ? "text-amber-700" : "text-red-700"
      )}>
        {pct}%
      </span>
    </div>
  );
}

function RiskBadge({ score, level }: { score: number; level: string }) {
  const styles: Record<string, string> = {
    low: "bg-green-50 text-green-700 border-green-200",
    medium: "bg-amber-50 text-amber-700 border-amber-200",
    high: "bg-orange-50 text-orange-700 border-orange-200",
    critical: "bg-red-50 text-red-700 border-red-200",
  };
  const icons: Record<string, string> = { low: "✓", medium: "⚠", high: "⚠", critical: "✗" };

  return (
    <div className={clsx("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold", styles[level] || styles.medium)}>
      <span>{icons[level] || "?"}</span>
      <span>Denial Risk: {Math.round(score * 100)}%</span>
    </div>
  );
}

function CodeRow({ label, code, confidence, description, excerpt }: {
  label: string;
  code: string;
  confidence: number;
  description: string;
  excerpt?: string;
}) {
  const [showExcerpt, setShowExcerpt] = useState(false);

  return (
    <div className="rounded-lg border border-gray-100 bg-gray-50/50 p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-mono text-xs font-bold text-primary-700 bg-primary-50 px-1.5 py-0.5 rounded">
              {code}
            </span>
            {label && (
              <span className="text-xs text-gray-400 uppercase tracking-wide">{label}</span>
            )}
          </div>
          <p className="mt-1 text-xs text-gray-700 leading-relaxed">{description}</p>
        </div>
        <ConfidenceBar value={confidence} size="sm" />
      </div>

      {excerpt && (
        <div className="mt-2">
          <button
            onClick={() => setShowExcerpt((v) => !v)}
            className="flex items-center gap-1 text-xs text-primary-600 hover:text-primary-800"
          >
            <DocumentTextIcon className="h-3 w-3" />
            {showExcerpt ? "Hide" : "Show"} supporting text
          </button>
          {showExcerpt && (
            <blockquote className="mt-2 rounded bg-white border-l-2 border-primary-300 pl-3 pr-2 py-1.5 text-xs text-gray-600 italic leading-relaxed">
              &ldquo;{excerpt}&rdquo;
            </blockquote>
          )}
        </div>
      )}
    </div>
  );
}

export function ClaimCard({ item, onApprove, onReject, isLoading }: ClaimCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [showRejectForm, setShowRejectForm] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  // Track codes the reviewer has added from the suggestions panel
  const [addedCodes, setAddedCodes] = useState<SuggestedCode[]>([]);

  const handleAddSuggested = (code: SuggestedCode) => {
    setAddedCodes((prev) =>
      prev.some((c) => c.code === code.code) ? prev : [...prev, code]
    );
  };

  const handleRemoveAdded = (code: string) => {
    setAddedCodes((prev) => prev.filter((c) => c.code !== code));
  };

  const handleApprove = () => {
    // Merge reviewer-added codes into the payload
    const extraIcd10 = addedCodes
      .filter((c) => c.code_type === "icd10")
      .map((c) => ({ code: c.code, description: c.description, confidence: c.confidence, is_primary: false }));
    const extraCpt = addedCodes
      .filter((c) => c.code_type === "cpt")
      .map((c) => ({ code: c.code, description: c.description, confidence: c.confidence, units: 1 }));
    const extraHcpcs = addedCodes
      .filter((c) => c.code_type === "hcpcs")
      .map((c) => ({ code: c.code, description: c.description, confidence: c.confidence }));

    onApprove(item.claim_id, {
      reviewer_notes: `Approved via verification queue on ${new Date().toISOString()}`,
      ...(extraIcd10.length > 0 ? { icd10_codes: [...item.icd10_codes.map((c) => ({ ...c })), ...extraIcd10] } : {}),
      ...(extraCpt.length > 0 ? { cpt_codes: [...item.cpt_codes.map((c) => ({ ...c })), ...extraCpt] } : {}),
      ...(extraHcpcs.length > 0 ? { hcpcs_codes: [...item.hcpcs_codes.map((c) => ({ ...c })), ...extraHcpcs] } : {}),
    });
  };

  const handleReject = () => {
    if (rejectReason.trim().length < 10) return;
    onReject(item.claim_id, rejectReason.trim());
    setShowRejectForm(false);
    setRejectReason("");
  };

  const totalCodes =
    item.icd10_codes.length + item.cpt_codes.length + item.hcpcs_codes.length;

  const priorityRing: Record<string, string> = {
    urgent: "ring-1 ring-red-400",
    high: "ring-1 ring-orange-300",
    normal: "",
    low: "",
  };

  return (
    <div
      className={clsx(
        "card overflow-hidden transition-all duration-200 animate-slide-up",
        priorityRing[item.priority] || ""
      )}
    >
      {/* Priority stripe */}
      {item.priority === "urgent" && (
        <div className="h-0.5 w-full bg-gradient-to-r from-red-500 to-red-400" />
      )}
      {item.priority === "high" && (
        <div className="h-0.5 w-full bg-gradient-to-r from-orange-400 to-amber-400" />
      )}

      {/* Card Header */}
      <div className="p-5 pb-4">
        <div className="flex items-start justify-between gap-4">
          {/* Patient + payer info */}
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 flex-wrap mb-1">
              <h3 className="text-base font-semibold text-gray-900">{item.patient_name}</h3>
              {item.priority && (
                <span className={clsx(
                  "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-semibold capitalize",
                  item.priority === "urgent" && "border-red-200 bg-red-50 text-red-700",
                  item.priority === "high" && "border-orange-200 bg-orange-50 text-orange-700",
                  item.priority === "normal" && "border-blue-200 bg-blue-50 text-blue-700",
                  item.priority === "low" && "border-gray-200 bg-gray-50 text-gray-600",
                )}>
                  {item.priority}
                </span>
              )}
            </div>
            <div className="flex items-center gap-4 text-xs text-gray-500 flex-wrap">
              {item.patient_mrn && <span>MRN: {item.patient_mrn}</span>}
              {item.patient_dob && <span>DOB: {item.patient_dob}</span>}
              {item.payer_name && (
                <span className="font-medium text-gray-700">{item.payer_name}</span>
              )}
              {item.episode_start_date && (
                <span>
                  {format(new Date(item.episode_start_date), "MM/dd/yyyy")}
                  {item.episode_end_date &&
                    ` – ${format(new Date(item.episode_end_date), "MM/dd/yyyy")}`}
                </span>
              )}
            </div>
          </div>

          {/* Right: payment + risk */}
          <div className="flex flex-col items-end gap-2">
            {item.episode_payment_amount && (
              <div className="text-right">
                <p className="text-lg font-bold text-gray-900">
                  {formatCurrency(item.episode_payment_amount)}
                </p>
                {item.pdgm_info?.hipps_code && (
                  <p className="text-xs text-gray-400 font-mono">
                    HIPPS: {item.pdgm_info.hipps_code}
                  </p>
                )}
              </div>
            )}
            <RiskBadge score={item.denial_risk_score} level={item.denial_risk_level} />
          </div>
        </div>

        {/* Quality scores */}
        <div className="mt-4 flex items-center gap-6 text-xs flex-wrap">
          <div className="flex items-center gap-2">
            <SparklesSolid className="h-3 w-3 text-primary-400" />
            <span className="text-gray-500">ARIA&apos;s confidence</span>
            <ConfidenceBar value={item.coding_confidence} />
          </div>
          <div className="flex items-center gap-2">
            <span className="text-gray-500">Completeness</span>
            <ConfidenceBar value={item.completeness_score} />
          </div>
          <span className="text-gray-400">{totalCodes} codes · {item.source_document_count} docs</span>
        </div>
      </div>

      {/* Code Summary (always visible — top ICD-10 codes) */}
      <div className="px-5 pb-4">
        {/* Primary diagnosis */}
        {item.icd10_codes.slice(0, 2).map((code, i) => (
          <div key={code.code} className="mb-2">
            <CodeRow
              label={i === 0 && code.is_primary ? "Primary Dx" : "Dx"}
              code={code.code}
              confidence={code.confidence}
              description={code.description}
              excerpt={code.supporting_text}
            />
          </div>
        ))}

        {/* Expand toggle */}
        <button
          onClick={() => setExpanded((v) => !v)}
          className="mt-1 flex w-full items-center justify-center gap-1 rounded-lg py-1.5 text-xs
                     text-gray-500 hover:text-gray-700 hover:bg-gray-50 transition-colors"
        >
          {expanded ? (
            <>
              <ChevronUpIcon className="h-3.5 w-3.5" />
              Show less
            </>
          ) : (
            <>
              <ChevronDownIcon className="h-3.5 w-3.5" />
              Show all codes ({totalCodes}) and excerpts
            </>
          )}
        </button>
      </div>

      {/* Expanded content */}
      {expanded && (
        <div className="px-5 pb-4 space-y-4 border-t border-gray-100 pt-4">
          {/* All ICD-10 codes */}
          {item.icd10_codes.length > 2 && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                Additional Diagnoses
              </h4>
              <div className="space-y-2">
                {item.icd10_codes.slice(2).map((code) => (
                  <CodeRow
                    key={code.code}
                    label="Dx"
                    code={code.code}
                    confidence={code.confidence}
                    description={code.description}
                    excerpt={code.supporting_text}
                  />
                ))}
              </div>
            </div>
          )}

          {/* CPT codes */}
          {item.cpt_codes.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                Procedure Codes (CPT)
              </h4>
              <div className="space-y-2">
                {item.cpt_codes.map((code) => (
                  <CodeRow
                    key={code.code}
                    label="CPT"
                    code={`${code.code}${code.modifier ? `-${code.modifier}` : ""}${code.units > 1 ? ` ×${code.units}` : ""}`}
                    confidence={code.confidence}
                    description={code.description}
                    excerpt={code.supporting_text}
                  />
                ))}
              </div>
            </div>
          )}

          {/* HCPCS codes */}
          {item.hcpcs_codes.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                Supply / Equipment Codes (HCPCS)
              </h4>
              <div className="space-y-2">
                {item.hcpcs_codes.map((code) => (
                  <CodeRow
                    key={code.code}
                    label="HCPCS"
                    code={`${code.code}${code.quantity ? ` ×${code.quantity}` : ""}`}
                    confidence={code.confidence}
                    description={code.description}
                    excerpt={code.supporting_text}
                  />
                ))}
              </div>
            </div>
          )}

          {/* PDGM info */}
          {item.pdgm_info && (
            <div className="rounded-lg bg-primary-50 border border-primary-100 p-3">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold text-primary-700 uppercase tracking-wide mb-2">
                <SparklesSolid className="h-3 w-3" />
                ARIA&apos;s PDGM Calculation
              </h4>
              <div className="grid grid-cols-2 gap-2 text-xs">
                {[
                  ["HIPPS Code", item.pdgm_info.hipps_code],
                  ["Clinical Group", item.pdgm_info.clinical_group?.replace("_", " ")],
                  ["Functional Level", item.pdgm_info.functional_level?.replace("_", " ")],
                  ["Comorbidity Adj", item.pdgm_info.comorbidity_adj],
                ].map(([label, value]) => value && (
                  <div key={label as string}>
                    <span className="text-primary-500">{label}: </span>
                    <span className="font-semibold text-primary-800 font-mono">{value}</span>
                  </div>
                ))}
              </div>
              {item.pdgm_info.episode_payment_amount && (
                <p className="mt-2 text-sm font-bold text-primary-800">
                  Episode Payment: {formatCurrency(item.pdgm_info.episode_payment_amount)}
                </p>
              )}
            </div>
          )}

          {/* Denial risk reasons */}
          {item.denial_risk_reasons.length > 0 && (
            <div className="rounded-lg bg-red-50 border border-red-100 p-3">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold text-red-700 uppercase tracking-wide mb-2">
                <SparklesIcon className="h-3.5 w-3.5" />
                ARIA&apos;s Risk Assessment
              </h4>
              <div className="space-y-2">
                {item.denial_risk_reasons.map((risk, i) => (
                  <div key={i} className="text-xs">
                    <div className="flex items-start gap-2">
                      <span className={clsx(
                        "mt-0.5 rounded-full w-1.5 h-1.5 flex-shrink-0",
                        risk.severity === "critical" ? "bg-red-500" :
                        risk.severity === "high" ? "bg-orange-500" :
                        risk.severity === "medium" ? "bg-amber-500" : "bg-gray-400"
                      )} />
                      <div>
                        <p className="text-red-800 font-medium">{risk.reason}</p>
                        {risk.suggested_fix && (
                          <p className="text-red-600 mt-0.5">
                            Fix: {risk.suggested_fix}
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Suggested Additional Codes panel (FR-053) */}
          {item.suggested_additional_codes.length > 0 && (
            <div className="rounded-lg bg-indigo-50 border border-indigo-100 p-3">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold text-indigo-700 uppercase tracking-wide mb-2">
                <SparklesSolid className="h-3.5 w-3.5" />
                ARIA Suggests Reviewing ({item.suggested_additional_codes.length})
              </h4>
              <p className="text-xs text-indigo-600 mb-3">
                ARIA identified these codes with lower confidence. Review and add any that are clinically supported.
              </p>
              <div className="space-y-2">
                {item.suggested_additional_codes.map((code) => {
                  const isAdded = addedCodes.some((c) => c.code === code.code);
                  return (
                    <div key={code.code} className="flex items-start gap-2 rounded-lg bg-white border border-indigo-100 p-2">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-mono text-xs font-bold text-indigo-700 bg-indigo-50 px-1.5 py-0.5 rounded">
                            {code.code}
                          </span>
                          <span className="text-xs text-gray-400 uppercase tracking-wide">{code.code_type}</span>
                          <span className="text-xs text-amber-600">{Math.round(code.confidence * 100)}% conf.</span>
                        </div>
                        <p className="mt-0.5 text-xs text-gray-700">{code.description}</p>
                        {code.supporting_text && (
                          <p className="mt-0.5 text-xs text-gray-400 italic truncate">&ldquo;{code.supporting_text.slice(0, 120)}&rdquo;</p>
                        )}
                      </div>
                      <button
                        onClick={() => isAdded ? handleRemoveAdded(code.code) : handleAddSuggested(code)}
                        className={clsx(
                          "flex-shrink-0 flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-colors",
                          isAdded
                            ? "bg-green-100 text-green-700 hover:bg-red-50 hover:text-red-600"
                            : "bg-indigo-100 text-indigo-700 hover:bg-indigo-200"
                        )}
                      >
                        {isAdded ? (
                          <><CheckIcon className="h-3 w-3" /> Added</>
                        ) : (
                          <><PlusCircleIcon className="h-3 w-3" /> Add</>
                        )}
                      </button>
                    </div>
                  );
                })}
              </div>
              {addedCodes.length > 0 && (
                <p className="mt-2 text-xs text-green-700 font-medium">
                  ✓ {addedCodes.length} code{addedCodes.length > 1 ? "s" : ""} will be included on approval
                </p>
              )}
            </div>
          )}

          {/* Supporting doc excerpts */}
          {item.supporting_excerpts.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                Clinical Documentation Excerpts
              </h4>
              <div className="space-y-2">
                {item.supporting_excerpts.slice(0, 2).map((excerpt, i) => (
                  <blockquote
                    key={i}
                    className="rounded-lg bg-gray-50 border-l-2 border-gray-300 pl-3 pr-2 py-2 text-xs text-gray-600 italic"
                  >
                    &ldquo;{excerpt.excerpt.slice(0, 300)}{excerpt.excerpt.length > 300 ? "..." : ""}&rdquo;
                    <cite className="block mt-1 not-italic text-gray-400">
                      {excerpt.document_type} · {Math.round(excerpt.relevance_score * 100)}% relevant
                    </cite>
                  </blockquote>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Action bar */}
      <div className="border-t border-gray-100 bg-gray-50/50 px-5 py-4">
        {showRejectForm ? (
          <div>
            <label className="block text-xs font-semibold text-gray-700 mb-1.5">
              Rejection reason <span className="text-red-500">*</span>
            </label>
            <textarea
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="Explain why this claim needs correction (min 10 characters)..."
              rows={2}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm
                         placeholder:text-gray-400 focus:border-red-400 focus:outline-none
                         focus:ring-1 focus:ring-red-300 resize-none"
            />
            <div className="mt-2 flex items-center gap-2">
              <Button
                variant="destructive"
                size="sm"
                onClick={handleReject}
                disabled={rejectReason.trim().length < 10 || isLoading}
              >
                <XMarkIcon className="h-4 w-4" />
                Confirm Rejection
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => { setShowRejectForm(false); setRejectReason(""); }}
              >
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Button
                variant="default"
                size="sm"
                onClick={handleApprove}
                disabled={isLoading}
              >
                <CheckIcon className="h-4 w-4" />
                Approve & Submit
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowRejectForm(true)}
                disabled={isLoading}
              >
                <XMarkIcon className="h-4 w-4" />
                Reject
              </Button>
            </div>

            <div className="flex items-center gap-3 text-xs text-gray-400">
              <span>Queued {format(new Date(item.queued_at), "MM/dd HH:mm")}</span>
              <InformationCircleIcon className="h-4 w-4 cursor-help" title={`Claim ID: ${item.claim_id}`} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
