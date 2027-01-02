import { createClient } from '@supabase/supabase-js'
import { NextResponse } from 'next/server'

export async function GET(request: Request) {
  const { searchParams, origin } = new URL(request.url)
  const code = searchParams.get('code')
  
  if (code) {
    try {
      const url = process.env.NEXT_PUBLIC_SUPABASE_URL
      const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY
      if (!url || !key) {
        throw new Error("Supabase environment variables are missing.")
      }

      const supabase = createClient(url, key, {
        auth: { autoRefreshToken: false, persistSession: false, detectSessionInUrl: false },
      })
      const { data, error } = await supabase.auth.exchangeCodeForSession(code)
      
      if (!error && data.user) {
        const email = data.user.email
        const uuid = data.user.id
        
        // Perform Auth Reconciliation via Flask API
        try {
          const apiUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000'
          await fetch(`${apiUrl}/api/auth/reconcile`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, uuid }),
          })
        } catch (err) {
          console.error('Reconciliation failed:', err)
        }
        
        return NextResponse.redirect(`${origin}/`)
      }
    } catch (err) {
      console.error('Auth callback error:', err)
    }
  }

  return NextResponse.redirect(`${origin}/login?error=auth_failed`)
}
