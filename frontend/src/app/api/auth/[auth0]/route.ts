/**
 * Cognito auth routes — handled client-side by AWS Amplify.
 *
 * Sign-in:  call `signInWithRedirect()` from "aws-amplify/auth" (redirects to Cognito Hosted UI)
 * Sign-out: call `signOut()` from "aws-amplify/auth" (clears local session + Cognito global sign-out)
 *
 * This route file is kept as a placeholder. Actual auth flows are client-side:
 *   - Login button  → signInWithRedirect()  in src/app/page.tsx
 *   - Sign out link → signOut()             in src/app/dashboard/layout.tsx
 *
 * Cognito Hosted UI redirect URLs to configure in AWS Console:
 *   Sign-in callback:  http://localhost:3000/   (prod: https://app.aria.careclaim.ai/)
 *   Sign-out callback: http://localhost:3000/   (prod: https://app.aria.careclaim.ai/)
 *
 * SSO (SAML 2.0 / OIDC): add identity providers in Cognito User Pool → Sign-in experience
 * → Federated identity provider sign-in. No code changes required.
 */
import { NextResponse } from "next/server";

export function GET() {
  return NextResponse.json(
    { message: "Auth is handled client-side via AWS Amplify/Cognito" },
    { status: 200 }
  );
}
