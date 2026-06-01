import { StrictMode, useState, useEffect } from 'react';
import { createRoot } from 'react-dom/client';
import * as Sentry from "@sentry/react";
import './index.css';
import AddStudentForm from './components/AddStudentForm/AddStudentForm';
import FastOnboard from './components/FastOnboard/FastOnboard';
import CourseDetailsPage from './components/CourseDetailsPage/CourseDetailsPage';
import ParentPortalPage from './components/ParentPortalPage/ParentPortalPage';
import { supabase } from './services/supabaseClient';

Sentry.init({
  dsn: "https://04addd4b0a32d2b473472e365e9bdcf9@o4511394093924352.ingest.us.sentry.io/4511394101723136",
  integrations: [
    Sentry.browserTracingIntegration(),
    Sentry.replayIntegration(),
  ],
  tracesSampleRate: 1.0,
  replaysSessionSampleRate: 0.1,
  replaysOnErrorSampleRate: 1.0,
});

type AppView = 'course' | 'standard' | 'fast' | 'portal';

const APP_VIEWS: { id: AppView; label: string }[] = [
  { id: 'course',   label: 'Course Details' },
  { id: 'standard', label: 'Add Student'    },
  { id: 'fast',     label: 'Fast-Onboard'   },
];

function App() {
  const [view, setView] = useState<AppView>('course');
  const [accessToken, setAccessToken] = useState<string | null>(null);

  useEffect(() => {
    const fetchUser = async () => {
      const { data: { user } } = await supabase.auth.getUser();
      if (user) {
        Sentry.setUser({ id: user.id, email: user.email, teacherId: user.id });
        Sentry.setTag("TeacherID", user.id);
      }
    };
    fetchUser();

    // Capture token parameter if the client-side path matches /portal/p/:accessToken
    const path = window.location.pathname;
    const match = path.match(/^\/portal\/p\/([^/]+)/);
    if (match) {
      setView('portal');
      setAccessToken(match[1]);
    }
  }, []);

  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      {/* ── Top app bar ── */}
      <div className="flex items-center justify-between mb-10 flex-wrap gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-slate-900">
            TutorTrack AI
          </h1>
          <p className="text-slate-500 mt-1 text-sm">Your intelligent teaching assistant.</p>
        </div>

        {/* View switcher (only visible if not in parent portal) */}
        {view !== 'portal' && (
          <div
            role="navigation"
            aria-label="App sections"
            className="flex bg-slate-100 p-1 rounded-2xl gap-0.5"
          >
            {APP_VIEWS.map(({ id, label }) => (
              <button
                key={id}
                id={`nav-${id}`}
                onClick={() => setView(id)}
                className={`px-4 py-2 text-sm font-bold rounded-xl transition-all ${
                  view === id
                    ? 'bg-white text-indigo-600 shadow-sm'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* ── Panel area ── */}
      <div className="animate-in fade-in slide-in-from-top-4 duration-500">
        {view === 'portal' && accessToken && <ParentPortalPage accessToken={accessToken} />}
        
        {view === 'course' && <CourseDetailsPage />}

        {view === 'standard' && (
          <div className="bg-white p-8 rounded-3xl border border-slate-100 shadow-sm max-w-md">
            <h2 className="text-xl font-bold mb-6">Add Single Student</h2>
            <AddStudentForm
              batchId={1}
              onCreated={(id) => console.log('created', id)}
            />
          </div>
        )}

        {view === 'fast' && <FastOnboard />}
      </div>
    </main>
  );
}

const SentryApp = Sentry.withErrorBoundary(App, {
  fallback: (
    <div className="flex flex-col items-center justify-center min-h-screen p-4 bg-slate-50">
      <div className="max-w-md w-full bg-white p-8 rounded-3xl shadow-xl border border-slate-100 text-center">
        <div className="w-16 h-16 bg-red-50 text-red-600 rounded-2xl flex items-center justify-center mx-auto mb-6">
          <svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
        </div>
        <h2 className="text-2xl font-bold text-slate-900 mb-2">Oops! Something went wrong</h2>
        <p className="text-slate-600 mb-8">We've been notified and are working to fix this. Please try refreshing the page.</p>
        <button 
          onClick={() => window.location.reload()}
          className="w-full py-3 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl transition-all shadow-lg shadow-indigo-100"
        >
          Refresh Page
        </button>
      </div>
    </div>
  ),
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <SentryApp />
  </StrictMode>,
);

