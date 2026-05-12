'use client'

import * as React from 'react'

export function DebugErrorTrap({ children }: { children: React.ReactNode }) {
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    const handleError = (event: ErrorEvent) => {
      setError(event.message)
      alert("CRASH: " + event.message)
    }

    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      setError(event.reason?.message || String(event.reason))
      alert("PROMISE CRASH: " + (event.reason?.message || String(event.reason)))
    }

    window.addEventListener('error', handleError)
    window.addEventListener('unhandledrejection', handleUnhandledRejection)
    
    // Also set window.onerror as requested
    window.onerror = (msg) => {
      alert("CRASH (onerror): " + msg)
      return false
    }

    return () => {
      window.removeEventListener('error', handleError)
      window.removeEventListener('unhandledrejection', handleUnhandledRejection)
    }
  }, [])

  if (error) {
    return (
      <div className="fixed inset-0 z-[99999] bg-red-600 text-white p-6 overflow-auto font-mono">
        <h1 className="text-2xl font-bold mb-4 underline">APPLICATION CRASHED</h1>
        <pre className="whitespace-pre-wrap text-sm">{error}</pre>
        <button 
          onClick={() => window.location.reload()}
          className="mt-6 px-4 py-2 bg-white text-red-600 rounded-lg font-bold"
        >
          Reload App
        </button>
      </div>
    )
  }

  try {
    return <>{children}</>
  } catch (err) {
    console.error("Caught error in DebugErrorTrap:", err)
    return (
      <div className="fixed inset-0 z-[99999] bg-red-600 text-white p-6 overflow-auto font-mono">
        <h1 className="text-2xl font-bold mb-4 underline">RENDER CRASH</h1>
        <pre className="whitespace-pre-wrap text-sm">
          {err instanceof Error ? err.message : String(err)}
        </pre>
      </div>
    )
  }
}
