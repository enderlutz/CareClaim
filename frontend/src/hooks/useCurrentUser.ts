"use client";

import { useEffect, useState } from "react";
import { getIdToken, decodeJwtPayload } from "@/lib/pkce-auth";

export type CognitoUser = {
  name?: string;
  email?: string;
  sub?: string;
  [key: string]: unknown;
};

const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK_DATA === "true";

export function useCurrentUser() {
  const [user, setUser] = useState<CognitoUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    if (USE_MOCK) {
      setUser({ email: "demo@careclaim.ai", name: "Demo User", sub: "mock-user" });
      setIsLoading(false);
      return;
    }

    const idToken = getIdToken();
    if (idToken) {
      const payload = decodeJwtPayload(idToken);
      setUser({
        sub: payload.sub as string,
        email: payload.email as string,
        name: (payload.name as string) ?? undefined,
        ...payload,
      });
    } else {
      setUser(null);
    }
    setIsLoading(false);
  }, []);

  return { user, isLoading, error: null };
}
