"use client"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { supabase } from "@/lib/supabase"
import { useRouter } from "next/navigation"
import { useState } from "react"

function GoogleIcon({ className }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
        fill="#4285F4"
      />
      <path
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
        fill="#34A853"
      />
      <path
        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
        fill="#FBBC05"
      />
      <path
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
        fill="#EA4335"
      />
    </svg>
  )
}

export function GoogleAuthCard() {
  const router = useRouter()
  const [isLoading, setIsLoading] = useState(false)

  const handleSignIn = async () => {
    if (isLoading) return;
    setIsLoading(true)
    
    try {
      const origin = typeof window !== 'undefined' ? window.location.origin : ''
      const redirectTo = `${origin}/auth/callback`
      
      const { error } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo,
        },
      })

      if (error) throw error
      // Note: If successful, the browser will redirect away.
      // We do NOT set isLoading(false) here to physically prevent double-taps 
      // while the browser handles the navigation.
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : String(error);
      console.error("🚨 GOOGLE AUTH FAILURE DETECTED:", errorMessage);
      setIsLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-white p-4">
      {/* Background AI Glow */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div className="absolute -top-40 -right-40 size-80 rounded-full bg-indigo-100/40 blur-3xl" />
        <div className="absolute -bottom-40 -left-40 size-80 rounded-full bg-violet-100/30 blur-3xl" />
      </div>
      
      <Card className="relative w-full max-w-md backdrop-blur-xl bg-white/70 border-slate-200/60 shadow-[0_32px_64px_-12px_rgba(79,70,229,0.1)] rounded-[2rem] overflow-hidden">
        <CardHeader className="text-center space-y-2 pb-6 pt-10">
          <div className="mx-auto mb-6">
            <img 
              src="/logo_v8.png" 
              alt="TutorTrack AI Logo" 
              className="h-16 w-auto mx-auto hover:scale-105 transition-transform duration-500" 
            />
          </div>
          <CardTitle className="text-3xl font-black text-slate-900 tracking-tighter">Welcome back</CardTitle>
          <CardDescription className="text-base font-medium text-slate-500">
            Sign in to your Teacher Command Center
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6 pb-12 px-10">
          <Button
            variant="outline"
            className="w-full h-14 text-base font-bold gap-3 hover:bg-slate-50 border-slate-200 rounded-2xl shadow-sm transition-all active:scale-[0.98]"
            onClick={handleSignIn}
            disabled={isLoading}
          >
            <GoogleIcon className="size-5" />
            {isLoading ? "Connecting..." : "Continue with Google"}
          </Button>
          
          <p className="text-center text-xs font-bold text-slate-400 px-6 uppercase tracking-widest leading-loose">
            Secure Academic Access
          </p>
        </CardContent>
      </Card>
    </div>
  )
}
