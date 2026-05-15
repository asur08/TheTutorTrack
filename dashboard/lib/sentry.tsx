"use client";

import * as Sentry from "@sentry/react";

/**
 * Call once at the top of the app (layout.tsx) to initialize Sentry.
 * The DSN is read from NEXT_PUBLIC_SENTRY_DSN in .env.local
 */
export function initSentry() {
  const dsn = process.env.NEXT_PUBLIC_SENTRY_DSN;
  if (!dsn) return; // Silently disabled when DSN is not configured

  Sentry.init({
    dsn,
    integrations: [
      Sentry.browserTracingIntegration(),
      Sentry.replayIntegration(),
    ],
    // Performance Monitoring
    tracesSampleRate: 1.0,
    // Session Replay
    replaysSessionSampleRate: 0.1,
    replaysOnErrorSampleRate: 1.0,
  });
}

/**
 * Wrap your root component to catch rendering errors.
 * Usage:  <SentryErrorBoundary>{children}</SentryErrorBoundary>
 */
export function SentryErrorBoundary({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <Sentry.ErrorBoundary
      fallback={
        <div className="flex min-h-screen items-center justify-center p-8 text-center">
          <div>
            <h2 className="text-xl font-bold text-red-600 mb-2">Something went wrong</h2>
            <p className="text-slate-500 text-sm">
              Our team has been notified. Please refresh the page.
            </p>
            <button
              onClick={() => window.location.reload()}
              className="mt-4 px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-semibold"
            >
              Refresh
            </button>
          </div>
        </div>
      }
    >
      {children}
    </Sentry.ErrorBoundary>
  );
}
