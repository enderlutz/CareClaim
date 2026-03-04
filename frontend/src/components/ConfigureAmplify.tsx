"use client";

/**
 * Client component that configures Amplify once on app startup.
 * Must be rendered inside RootLayout (server component) as a child component.
 *
 * IMPORTANT: The configure call is guarded by `typeof window !== "undefined"`.
 * Without this guard, Next.js SSR executes this module on the server where
 * localStorage is unavailable, causing Amplify to fall back to in-memory
 * storage. When the browser then navigates to Cognito and back, the PKCE
 * verifier stored in memory is gone and the token exchange silently fails.
 */
import { Amplify } from "aws-amplify";
import { amplifyConfig } from "@/lib/amplify-config";

// Only configure on the client where localStorage is available for PKCE storage
if (typeof window !== "undefined") {
  Amplify.configure(amplifyConfig);
}

export function ConfigureAmplify() {
  // Renders nothing — just runs the configure side-effect
  return null;
}
