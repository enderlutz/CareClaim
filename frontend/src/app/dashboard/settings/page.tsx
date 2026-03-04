"use client";

import { useEffect, useState } from "react";
import {
  BuildingOfficeIcon,
  CurrencyDollarIcon,
  SparklesIcon,
  CloudArrowUpIcon,
  Cog6ToothIcon,
} from "@heroicons/react/24/outline";
import { SparklesIcon as SparklesSolid } from "@heroicons/react/24/solid";
import axios from "axios";
import { useAgencyId } from "@/lib/useAgencyId";
import { useAccessToken } from "@/lib/useAuthenticatedApi";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/Card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import { CheckCircle2 } from "lucide-react";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface AgencyData {
  id: string;
  name: string;
  npi: string;
  contact_name?: string;
  contact_email?: string;
  contact_phone?: string;
  ingestion_mode: string;
  ehr_type?: string;
  clearinghouse: string;
  historical_billing_baseline?: number;
  upload_reminder_hours?: number;
  active: boolean;
}

function ReadOnlyField({ label, value }: { label: string; value?: string | null }) {
  return (
    <div>
      <p className="text-xs font-medium text-gray-500 mb-1">{label}</p>
      <p className="text-sm text-gray-900 font-medium">
        {value || <span className="text-gray-400">—</span>}
      </p>
    </div>
  );
}

export default function SettingsPage() {
  const agencyId = useAgencyId();
  const token = useAccessToken();
  const [agency, setAgency] = useState<AgencyData | null>(null);
  const [loading, setLoading] = useState(true);
  const [baseline, setBaseline] = useState("");
  const [reminderHours, setReminderHours] = useState("48");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!agencyId) return;
    const load = async () => {
      try {
        const client = axios.create({
          baseURL: `${API_BASE_URL}/api/v1`,
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        const res = await client.get(`/agencies/${agencyId}`);
        const data: AgencyData = res.data;
        setAgency(data);
        setBaseline(
          data.historical_billing_baseline != null
            ? String(data.historical_billing_baseline)
            : ""
        );
        setReminderHours(String(data.upload_reminder_hours ?? 48));
      } catch {
        // show empty state
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [agencyId, token]);

  const handleSave = async () => {
    if (!agencyId) return;
    setSaving(true);
    try {
      const client = axios.create({
        baseURL: `${API_BASE_URL}/api/v1`,
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      await client.patch(`/agencies/${agencyId}`, {
        historical_billing_baseline: baseline ? parseFloat(baseline) : null,
        upload_reminder_hours: parseInt(reminderHours, 10) || 48,
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch {
      // ignore
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="p-6 max-w-3xl mx-auto space-y-4">
        {[...Array(3)].map((_, i) => (
          <Skeleton key={i} className="h-48 rounded-xl" />
        ))}
      </div>
    );
  }

  return (
    <div className="p-6 max-w-3xl mx-auto">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Settings</h1>
        <p className="mt-1 text-gray-500 text-sm">Configure ARIA for your agency</p>
      </div>

      <div className="space-y-6">
        {/* Agency Profile */}
        <Card>
          <CardHeader className="border-b border-gray-100 bg-gray-50 rounded-t-xl">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50">
                <BuildingOfficeIcon
                  className="text-blue-600"
                  style={{ width: "1.125rem", height: "1.125rem" }}
                />
              </div>
              <div>
                <CardTitle className="text-sm">Agency Profile</CardTitle>
                <CardDescription className="text-xs">Your organization details</CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="pt-5">
            {agency ? (
              <div className="grid grid-cols-2 gap-5">
                <ReadOnlyField label="Agency Name" value={agency.name} />
                <ReadOnlyField label="NPI Number" value={agency.npi} />
                <ReadOnlyField label="Contact Name" value={agency.contact_name} />
                <ReadOnlyField label="Contact Email" value={agency.contact_email} />
                <ReadOnlyField label="Contact Phone" value={agency.contact_phone} />
                <div>
                  <p className="text-xs font-medium text-gray-500 mb-1">Status</p>
                  <Badge variant="outline" className={agency.active ? "border-green-300 text-green-700 bg-green-50" : "border-red-300 text-red-700 bg-red-50"}>
                    <span className={`mr-1.5 h-1.5 w-1.5 rounded-full inline-block ${agency.active ? "bg-green-500" : "bg-red-500"}`} />
                    {agency.active ? "Active" : "Inactive"}
                  </Badge>
                </div>
              </div>
            ) : (
              <p className="text-sm text-gray-500">
                Unable to load agency data. Check your connection.
              </p>
            )}
            <p className="mt-4 text-xs text-gray-400">
              Contact CareClaim support to update agency profile details.
            </p>
          </CardContent>
        </Card>

        {/* Revenue Baseline */}
        <Card>
          <CardHeader className="border-b border-gray-100 bg-gray-50 rounded-t-xl">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50">
                <CurrencyDollarIcon
                  className="text-emerald-600"
                  style={{ width: "1.125rem", height: "1.125rem" }}
                />
              </div>
              <div>
                <CardTitle className="text-sm">Revenue Baseline</CardTitle>
                <CardDescription className="text-xs">
                  Used to calculate your real AI revenue lift
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="pt-5 space-y-4">
            <p className="text-sm text-gray-600 leading-relaxed">
              Enter your agency&apos;s annual revenue <strong>before</strong> using ARIA. This lets
              ARIA calculate how much additional revenue it&apos;s capturing for your agency
              compared to your historical billing.
            </p>

            <div className="space-y-1.5">
              <Label htmlFor="baseline">Annual Revenue Baseline (USD)</Label>
              <div className="flex items-center gap-3">
                <div className="relative flex-1 max-w-xs">
                  <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 text-sm">
                    $
                  </span>
                  <Input
                    id="baseline"
                    type="number"
                    value={baseline}
                    onChange={(e) => setBaseline(e.target.value)}
                    placeholder="e.g. 2500000"
                    className="pl-7"
                  />
                </div>
                <span className="text-xs text-gray-400">per year</span>
              </div>
              <p className="text-xs text-gray-400">
                Leave blank if unknown — ARIA will estimate based on industry averages
              </p>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="reminder-hours">Upload Reminder Threshold</Label>
              <div className="flex items-center gap-3">
                <Input
                  id="reminder-hours"
                  type="number"
                  value={reminderHours}
                  onChange={(e) => setReminderHours(e.target.value)}
                  min={12}
                  max={168}
                  className="w-24"
                />
                <span className="text-xs text-gray-400">
                  hours without an upload before ARIA sends a reminder email
                </span>
              </div>
            </div>

            <div className="flex items-center gap-3 pt-1">
              <Button
                onClick={handleSave}
                disabled={saving}
              >
                {saving && (
                  <span className="mr-2 h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent" />
                )}
                {saving ? "Saving..." : "Save Changes"}
              </Button>
              {saved && (
                <div className="flex items-center gap-1.5 text-sm text-green-600">
                  <CheckCircle2 className="h-4 w-4" />
                  Saved
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* ARIA Configuration */}
        <Card>
          <CardHeader className="border-b border-gray-100 bg-gray-50 rounded-t-xl">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-purple-50">
                <SparklesIcon
                  className="text-purple-600"
                  style={{ width: "1.125rem", height: "1.125rem" }}
                />
              </div>
              <div>
                <CardTitle className="text-sm">ARIA Configuration</CardTitle>
                <CardDescription className="text-xs">
                  AI pipeline settings (contact support to change)
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="pt-5">
            <div className="grid grid-cols-2 gap-5">
              <div>
                <p className="text-xs font-medium text-gray-500 mb-1">Auto Submission</p>
                <div className="flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-amber-500" />
                  <p className="text-sm text-gray-900">Disabled — human approval required</p>
                </div>
                <p className="text-xs text-gray-400 mt-0.5">
                  Claims require reviewer sign-off before submission
                </p>
              </div>
              <div>
                <p className="text-xs font-medium text-gray-500 mb-1">Min Confidence Threshold</p>
                <p className="text-sm font-semibold text-gray-900">60%</p>
                <p className="text-xs text-gray-400 mt-0.5">Claims below this stay in DRAFT</p>
              </div>
              <div>
                <p className="text-xs font-medium text-gray-500 mb-1">Denial Risk Threshold</p>
                <p className="text-sm font-semibold text-gray-900">75%</p>
                <p className="text-xs text-gray-400 mt-0.5">Claims above this are flagged critical</p>
              </div>
              <div>
                <p className="text-xs font-medium text-gray-500 mb-1">AI Model</p>
                <p className="text-sm font-semibold text-gray-900">Claude claude-sonnet-4-6</p>
                <p className="text-xs text-gray-400 mt-0.5">Coding, denial prediction &amp; appeals</p>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Ingestion Mode */}
        <Card>
          <CardHeader className="border-b border-gray-100 bg-gray-50 rounded-t-xl">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-50">
                <CloudArrowUpIcon
                  className="text-sky-600"
                  style={{ width: "1.125rem", height: "1.125rem" }}
                />
              </div>
              <div>
                <CardTitle className="text-sm">Data Ingestion</CardTitle>
                <CardDescription className="text-xs">
                  How ARIA receives your clinical data
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="pt-5">
            {agency ? (
              <div className="grid grid-cols-2 gap-5">
                <div>
                  <p className="text-xs font-medium text-gray-500 mb-1">Ingestion Mode</p>
                  <Badge
                    variant="outline"
                    className={
                      agency.ingestion_mode === "fhir"
                        ? "border-blue-300 text-blue-700 bg-blue-50"
                        : "border-gray-300 text-gray-700 bg-gray-50"
                    }
                  >
                    <Cog6ToothIcon className="h-3 w-3 mr-1" />
                    {agency.ingestion_mode === "fhir"
                      ? "FHIR R4 (live sync)"
                      : "File Upload (CSV/Excel/PDF)"}
                  </Badge>
                </div>
                {agency.ehr_type && (
                  <ReadOnlyField
                    label="EHR System"
                    value={agency.ehr_type
                      .replace(/_/g, " ")
                      .replace(/\b\w/g, (c) => c.toUpperCase())}
                  />
                )}
                <ReadOnlyField
                  label="Clearinghouse"
                  value={
                    agency.clearinghouse === "waystar"
                      ? "Waystar"
                      : agency.clearinghouse === "changehealthcare"
                      ? "Change Healthcare"
                      : agency.clearinghouse
                  }
                />
              </div>
            ) : (
              <p className="text-sm text-gray-500">Unable to load configuration.</p>
            )}
            <Separator className="my-4" />
            <p className="text-xs text-gray-400">
              Contact CareClaim support to switch ingestion mode or update EHR credentials.
            </p>
          </CardContent>
        </Card>

        {/* ARIA branding note */}
        <div className="flex items-start gap-3 rounded-xl bg-purple-50 p-4 ring-1 ring-purple-100">
          <SparklesSolid className="h-4 w-4 text-purple-500 flex-shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-purple-800">ARIA is continuously learning</p>
            <p className="text-xs text-purple-600 mt-0.5">
              ARIA tracks reviewer override patterns to improve coding recommendations for your
              agency over time. The more claims you review, the smarter ARIA gets.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
