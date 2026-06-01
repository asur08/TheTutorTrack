import { supabase } from './supabase';

export async function globalLogout() {
  // 1. Sign out from Supabase
  await supabase.auth.signOut();

  // 2. Clear local storage
  if (typeof window !== 'undefined') {
    localStorage.clear();
    sessionStorage.clear();
    
    // 3. Clear any impersonation tokens
    localStorage.removeItem('impersonationToken');
  }

  // 4. Redirect to login
  window.location.href = '/login';
}
