"use client";

import { useCurrentUser } from "@/hooks/useCurrentUser";
import { startSignIn, handleCallback } from "@/lib/pkce-auth";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { SparklesIcon } from "@heroicons/react/24/solid";
import {
  ShieldCheckIcon,
  ChartBarIcon,
  BoltIcon,
  DocumentCheckIcon,
} from "@heroicons/react/24/outline";

const FEATURES = [
  {
    icon: BoltIcon,
    title: "Autonomous AI Coding",
    desc: "ICD-10, CPT & HCPCS codes assigned automatically from clinical notes — no manual effort.",
    stat: "97% accuracy",
    statColor: "text-green-400",
  },
  {
    icon: ShieldCheckIcon,
    title: "Denial Prevention",
    desc: "Every claim scored for denial risk before submission. ARIA flags issues before payers reject them.",
    stat: "<5% denial rate",
    statColor: "text-green-400",
  },
  {
    icon: ChartBarIcon,
    title: "Revenue Lift",
    desc: "AI finds codes human billers miss. More complete coding means more revenue captured per episode.",
    stat: "+10% revenue lift",
    statColor: "text-green-400",
  },
  {
    icon: DocumentCheckIcon,
    title: "Smart Appeals",
    desc: "ARIA drafts professional appeal letters citing CMS regulations — ready for submission in seconds.",
    stat: "Minutes, not days",
    statColor: "text-blue-400",
  },
];

const TRUST_BADGES = [
  { label: "HIPAA", sub: "Compliant" },
  { label: "SOC 2", sub: "Type II" },
  { label: "HITRUST", sub: "Certified" },
];

export default function HomePage() {
  const { user, isLoading } = useCurrentUser();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [authError, setAuthError] = useState<string | null>(null);
  const [signingIn, setSigningIn] = useState(false);

  const code = searchParams.get("code");
  const state = searchParams.get("state");
  const isHandlingCallback = Boolean(code && state);

  // Normal redirect: already signed in
  useEffect(() => {
    if (!isLoading && user) {
      router.replace("/dashboard");
    }
  }, [user, isLoading, router]);

  // OAuth callback: Cognito redirected back with ?code=&state=
  // We own the PKCE verifier in localStorage — exchange it directly.
  useEffect(() => {
    if (!isHandlingCallback || !code || !state) return;

    handleCallback(code, state)
      .then(() => {
        router.replace("/dashboard");
      })
      .catch((err: Error) => {
        setAuthError(err.message || "Sign-in failed. Please sign in again.");
      });
  }, [isHandlingCallback, code, state, router]);

  async function handleSignIn() {
    setAuthError(null);
    setSigningIn(true);
    try {
      await startSignIn();
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : String(err);
      setAuthError(message);
      setSigningIn(false);
    }
  }

  // Mock mode bypass - skip Cognito and go straight to dashboard
  if (process.env.NEXT_PUBLIC_USE_MOCK_DATA === "true") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="text-center">
          <h1 className="text-3xl font-bold text-gray-900 mb-4">Development Mode</h1>
          <p className="text-gray-600 mb-6">Skip Cognito login for preview</p>
          <button
            onClick={() => router.push("/dashboard")}
            className="bg-primary-600 text-white px-8 py-3 rounded-lg font-semibold hover:bg-primary-700 transition-colors"
          >
            Enter Dashboard
          </button>
        </div>
      </div>
    );
  }

  // OAuth callback in progress — show spinner while we exchange the code
  if (isHandlingCallback || isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-primary-900">
        <div className="flex flex-col items-center gap-4">
          <div className="h-12 w-12 animate-spin rounded-full border-4 border-white/30 border-t-white" />
          <p className="text-white/60 text-sm tracking-wide">
            {isHandlingCallback
              ? authError
                ? authError
                : "Completing sign-in…"
              : "Loading ARIA…"}
          </p>
          {authError && (
            <button
              onClick={() => {
                setAuthError(null);
                router.replace("/");
              }}
              className="mt-2 text-xs text-white/50 underline hover:text-white/80"
            >
              Back to sign in
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen">
      {/* ── Left Panel (feature showcase) ──────────────────────────────── */}
      <div className="hidden lg:flex lg:w-3/5 flex-col bg-gradient-to-br from-primary-900 via-primary-900 to-primary-800 relative overflow-hidden">
        {/* Subtle geometric background */}
        <div className="absolute inset-0 overflow-hidden pointer-events-none">
          <div className="absolute -top-32 -left-32 h-96 w-96 rounded-full bg-primary-700/20 blur-3xl" />
          <div className="absolute bottom-0 right-0 h-96 w-96 rounded-full bg-primary-600/10 blur-3xl" />
          <svg
            className="absolute inset-0 h-full w-full opacity-[0.03]"
            xmlns="http://www.w3.org/2000/svg"
          >
            <defs>
              <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                <path d="M 40 0 L 0 0 0 40" fill="none" stroke="white" strokeWidth="1" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#grid)" />
          </svg>
        </div>

        <div className="relative flex flex-col flex-1 px-12 py-12">
          {/* Brand */}
          <div className="flex items-center gap-3 mb-16">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/15 ring-1 ring-white/20">
              <svg viewBox="0 0 32 32" className="h-6 w-6 fill-white" aria-hidden>
                <path d="M16 2L3 9v14l13 7 13-7V9L16 2zm0 3.16L26.5 10.5v11.16L16 26.84 5.5 21.66V10.5L16 5.16z" />
                <circle cx="16" cy="16" r="4" />
              </svg>
            </div>
            <div>
              <p className="text-[10px] tracking-widest font-semibold text-primary-400 uppercase">CareClaim</p>
              <p className="text-lg font-bold text-white leading-none">ARIA</p>
            </div>
          </div>

          {/* Hero copy */}
          <div className="mb-12">
            <div className="mb-4 inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 ring-1 ring-white/15">
              <SparklesIcon className="h-3.5 w-3.5 text-amber-300" />
              <span className="text-xs font-medium text-white/80">AI-Native Revenue Cycle Management</span>
            </div>
            <h1 className="text-4xl font-bold text-white leading-tight mb-4">
              Your AI billing<br />
              co-pilot for<br />
              <span className="text-primary-300">home health</span>
            </h1>
            <p className="text-primary-300 text-lg leading-relaxed max-w-md">
              ARIA reads your clinical notes, assigns the right codes, prevents denials, and submits claims — autonomously.
            </p>
          </div>

          {/* Feature cards */}
          <div className="grid grid-cols-2 gap-4 flex-1">
            {FEATURES.map((f) => (
              <div
                key={f.title}
                className="rounded-xl bg-white/5 p-4 ring-1 ring-white/10 hover:bg-white/8 transition-colors"
              >
                <div className="mb-3 flex items-center justify-between">
                  <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/10">
                    <f.icon className="h-4 w-4 text-white/80" />
                  </div>
                  <span className={`text-xs font-bold ${f.statColor}`}>{f.stat}</span>
                </div>
                <p className="text-sm font-semibold text-white mb-1">{f.title}</p>
                <p className="text-xs text-primary-300 leading-snug">{f.desc}</p>
              </div>
            ))}
          </div>

          {/* Trust badges */}
          <div className="mt-8 flex items-center gap-4">
            {TRUST_BADGES.map((b) => (
              <div
                key={b.label}
                className="flex items-center gap-1.5 rounded-full bg-white/8 px-3 py-1.5 ring-1 ring-white/10"
              >
                <ShieldCheckIcon className="h-3.5 w-3.5 text-green-400" />
                <span className="text-xs font-semibold text-white/80">{b.label}</span>
                <span className="text-xs text-white/40">{b.sub}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* ── Right Panel (login) ─────────────────────────────────────────── */}
      <div className="flex w-full lg:w-2/5 flex-col items-center justify-center bg-white px-8 py-12">
        {/* Mobile logo (hidden on desktop) */}
        <div className="mb-8 flex items-center gap-3 lg:hidden">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-900">
            <svg viewBox="0 0 32 32" className="h-6 w-6 fill-white" aria-hidden>
              <path d="M16 2L3 9v14l13 7 13-7V9L16 2zm0 3.16L26.5 10.5v11.16L16 26.84 5.5 21.66V10.5L16 5.16z" />
              <circle cx="16" cy="16" r="4" />
            </svg>
          </div>
          <div>
            <p className="text-[10px] tracking-widest font-semibold text-gray-400 uppercase">CareClaim</p>
            <p className="text-lg font-bold text-gray-900 leading-none">ARIA</p>
          </div>
        </div>

        <div className="w-full max-w-sm">
          {/* Heading */}
          <div className="mb-8">
            <h2 className="text-2xl font-bold text-gray-900 mb-2">Welcome back</h2>
            <p className="text-gray-500 text-sm leading-relaxed">
              Sign in to access your revenue cycle dashboard and work with ARIA on your claims.
            </p>
          </div>

          {/* Auth error */}
          {authError && (
            <div className="mb-4 rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
              {authError}
            </div>
          )}

          {/* Sign in button */}
          <button
            onClick={handleSignIn}
            disabled={signingIn}
            className="flex w-full items-center justify-center gap-3 rounded-xl bg-primary-600 px-6 py-3.5
                       text-sm font-semibold text-white shadow-lg shadow-primary-600/25
                       transition-all hover:bg-primary-700 hover:shadow-primary-700/30
                       active:scale-[0.98] disabled:opacity-60 disabled:cursor-not-allowed"
          >
            {signingIn ? (
              <div className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
            ) : (
              <SparklesIcon className="h-4 w-4" />
            )}
            {signingIn ? "Redirecting…" : "Sign Into CareClaim"}
          </button>

          {/* Divider */}
          <div className="my-6 flex items-center gap-3">
            <div className="flex-1 h-px bg-gray-100" />
            <span className="text-xs font-medium text-gray-400 uppercase tracking-wide">Secure SSO</span>
            <div className="flex-1 h-px bg-gray-100" />
          </div>

          {/* Trust badges */}
          <div className="grid grid-cols-3 gap-3">
            {TRUST_BADGES.map((b) => (
              <div
                key={b.label}
                className="flex flex-col items-center rounded-xl border border-gray-100 bg-gray-50 py-3 px-2"
              >
                <ShieldCheckIcon className="mb-1 h-4 w-4 text-green-500" />
                <p className="text-xs font-bold text-gray-700">{b.label}</p>
                <p className="text-[10px] text-gray-400">{b.sub}</p>
              </div>
            ))}
          </div>

          {/* Testimonial */}
          <div className="mt-8 rounded-xl bg-primary-50 p-4 ring-1 ring-primary-100">
            <p className="text-sm text-primary-800 italic leading-relaxed">
              &ldquo;ARIA reduced our denial rate from 12% to under 4% in 90 days. It&apos;s like having a senior coder review every chart.&rdquo;
            </p>
            <p className="mt-2 text-xs font-semibold text-primary-600">
              — Director of Operations, home health agency
            </p>
          </div>
        </div>

        <p className="mt-10 text-xs text-gray-400">
          © {new Date().getFullYear()} CareClaim, Inc. · ARIA v1.0
        </p>
      </div>
    </div>
  );
}
