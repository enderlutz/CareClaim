/**
 * Returns the current Cognito access token from the server-side cookie session.
 * Used by ARIAChat and other components that need the bearer token for API calls.
 *
 * The token is set by Amplify's cookie storage (ssr: true) on the client after sign-in.
 */
import { NextResponse } from "next/server";
import { cookies } from "next/headers";
import { fetchAuthSession } from "aws-amplify/auth/server";
import { runWithAmplifyServerContext } from "@/lib/amplify-server-utils";

export async function GET() {
  try {
    const session = await runWithAmplifyServerContext({
      nextServerContext: { cookies },
      operation: (ctx) => fetchAuthSession(ctx),
    });

    const accessToken = session.tokens?.accessToken?.toString();
    if (!accessToken) {
      return NextResponse.json({ error: "Not authenticated" }, { status: 401 });
    }

    return NextResponse.json({ accessToken });
  } catch {
    return NextResponse.json({ error: "Not authenticated" }, { status: 401 });
  }
}
