"use client";

import { useCallback, useState } from "react";
import { uploadFile, getIngestionStatus } from "@/lib/api";
import { CloudArrowUpIcon, DocumentTextIcon } from "@heroicons/react/24/outline";
import { format } from "date-fns";
import { useAgencyId } from "@/lib/useAgencyId";
import { useAccessToken } from "@/lib/useAuthenticatedApi";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/Badge";
import { Separator } from "@/components/ui/separator";
import { CheckCircle2, XCircle, Upload } from "lucide-react";
import { cn } from "@/lib/utils";

const ACCEPTED_TYPES = ".csv,.xlsx,.xls,.pdf";

interface UploadResult {
  upload_id: string;
  filename?: string;
  status: string;
  task_id?: string;
  message: string;
}

export default function UploadPage() {
  const agencyId = useAgencyId();
  const token = useAccessToken();
  const [isDragging, setIsDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadNotes, setUploadNotes] = useState("");
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [recentUploads, setRecentUploads] = useState<
    {
      upload_id: string;
      filename: string;
      status: string;
      uploaded_at: string;
      processed_records?: number;
      total_records?: number;
    }[]
  >([]);

  const handleDrop = useCallback((e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) setSelectedFile(file);
  }, []);

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) setSelectedFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile || !agencyId) return;
    setUploading(true);
    setError(null);
    setResult(null);

    try {
      const res = await uploadFile(
        { agencyId, file: selectedFile, uploadNotes },
        token ?? undefined
      );
      setResult(res);
      setSelectedFile(null);
      setUploadNotes("");

      // Refresh history
      const status = await getIngestionStatus(agencyId, token ?? undefined);
      setRecentUploads(status.recent_uploads || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const formatFileSize = (bytes?: number) => {
    if (!bytes) return "";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  };

  const uploadStatusVariant = (status: string): "default" | "secondary" | "destructive" | "outline" => {
    if (status === "completed") return "default";
    if (status === "failed") return "destructive";
    return "secondary";
  };

  return (
    <div className="p-6 max-w-3xl mx-auto">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Upload Clinical Files</h1>
        <p className="mt-1 text-gray-500">
          Upload visit reports from Alora, CSV exports, or scanned documents for AI processing
        </p>
      </div>

      {/* Upload Card */}
      <Card>
        <CardContent className="pt-6">
          {/* Drop Zone */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            className={cn(
              "relative rounded-xl border-2 border-dashed p-12 text-center transition-all cursor-pointer",
              isDragging
                ? "border-blue-500 bg-blue-50"
                : selectedFile
                ? "border-green-400 bg-green-50"
                : "border-gray-300 bg-gray-50 hover:border-gray-400 hover:bg-gray-100"
            )}
          >
            <input
              type="file"
              accept={ACCEPTED_TYPES}
              onChange={handleFileSelect}
              className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
            />

            {selectedFile ? (
              <div className="flex flex-col items-center gap-3">
                <div className="flex h-14 w-14 items-center justify-center rounded-full bg-green-100">
                  <DocumentTextIcon className="h-7 w-7 text-green-600" />
                </div>
                <div>
                  <p className="font-semibold text-gray-900">{selectedFile.name}</p>
                  <p className="text-sm text-gray-500">{formatFileSize(selectedFile.size)}</p>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedFile(null);
                  }}
                  className="text-xs text-red-500 hover:text-red-700"
                >
                  Remove file
                </button>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-3">
                <div className="flex h-14 w-14 items-center justify-center rounded-full bg-gray-200">
                  <CloudArrowUpIcon className="h-7 w-7 text-gray-500" />
                </div>
                <div>
                  <p className="font-semibold text-gray-700">Drag and drop your file here</p>
                  <p className="text-sm text-gray-500 mt-1">
                    or <span className="text-blue-600 font-medium">click to browse</span>
                  </p>
                </div>
                <p className="text-xs text-gray-400">
                  Supported formats: CSV, Excel (.xlsx, .xls), PDF &middot; Max 50MB
                </p>
              </div>
            )}
          </div>

          {/* Notes field */}
          <div className="mt-4 space-y-1.5">
            <Label htmlFor="upload-notes">Upload notes (optional)</Label>
            <textarea
              id="upload-notes"
              value={uploadNotes}
              onChange={(e) => setUploadNotes(e.target.value)}
              placeholder="e.g., January 2024 visit reports, Alora export v3.2..."
              rows={2}
              className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm
                         text-gray-700 placeholder:text-gray-400 focus:border-ring focus:outline-none
                         focus:ring-1 focus:ring-ring resize-none"
            />
          </div>

          {/* Upload button */}
          <Button
            onClick={handleUpload}
            disabled={!selectedFile || uploading || !agencyId}
            className="mt-4 w-full"
            size="lg"
          >
            {uploading ? (
              <>
                <span className="mr-2 h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                Uploading...
              </>
            ) : (
              <>
                <Upload className="mr-2 h-4 w-4" />
                Upload &amp; Process
              </>
            )}
          </Button>

          {/* Success message */}
          {result && (
            <div className="mt-4 rounded-xl border border-green-200 bg-green-50 p-4">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="h-5 w-5 text-green-600 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="font-medium text-green-800">File uploaded successfully</p>
                  <p className="text-sm text-green-700 mt-0.5">{result.message}</p>
                  <p className="text-xs text-green-600 mt-1 font-mono">
                    Upload ID: {result.upload_id}
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Error message */}
          {error && (
            <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4">
              <div className="flex items-start gap-3">
                <XCircle className="h-5 w-5 text-red-600 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="font-medium text-red-800">Upload failed</p>
                  <p className="text-sm text-red-700 mt-0.5">{error}</p>
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Format guide */}
      <div className="mt-8">
        <h3 className="text-sm font-semibold text-gray-900 mb-3">Supported File Formats</h3>
        <div className="grid grid-cols-3 gap-3">
          {[
            { type: "CSV", desc: "Alora visit exports, custom data exports", ext: ".csv" },
            { type: "Excel", desc: "Visit reports, patient rosters", ext: ".xlsx / .xls" },
            { type: "PDF", desc: "Scanned clinical notes, OASIS forms", ext: ".pdf" },
          ].map((fmt) => (
            <Card key={fmt.type}>
              <CardContent className="pt-4 pb-4">
                <p className="font-semibold text-gray-900 text-sm">{fmt.type}</p>
                <p className="text-xs text-gray-500 mt-0.5">{fmt.desc}</p>
                <p className="text-xs text-blue-600 mt-1 font-mono">{fmt.ext}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>

      {/* Recent uploads */}
      {recentUploads.length > 0 && (
        <div className="mt-8">
          <h3 className="text-sm font-semibold text-gray-900 mb-3">Recent Uploads</h3>
          <Card>
            <CardContent className="p-0">
              <div className="divide-y divide-gray-100">
                {recentUploads.map((upload) => (
                  <div
                    key={upload.upload_id}
                    className="flex items-center justify-between p-4"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-gray-900">
                        {upload.filename}
                      </p>
                      <p className="text-xs text-gray-500">
                        {format(new Date(upload.uploaded_at), "MM/dd/yyyy HH:mm")}
                        {upload.processed_records != null && (
                          <span className="ml-2">
                            {upload.processed_records}/{upload.total_records} records
                          </span>
                        )}
                      </p>
                    </div>
                    <Badge variant={uploadStatusVariant(upload.status)} className="ml-4">
                      {upload.status}
                    </Badge>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
