"use client"

import { SidebarProvider, SidebarInset, SidebarTrigger } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/dashboard/app-sidebar"

export default function MobileRepairPage() {
  return (
    <SidebarProvider defaultOpen={true}>
      <AppSidebar />
      <SidebarInset>
        <header className="flex h-16 shrink-0 items-center gap-2 border-b px-4 bg-primary text-primary-foreground">
          <SidebarTrigger />
          <h1 className="font-bold">MOBILE SKELETON (REPAIR MODE)</h1>
        </header>
        <main className="flex-1 p-6 space-y-6">
          <div className="bg-yellow-100 border-l-4 border-yellow-500 p-4 text-yellow-700">
            <p className="font-bold">Repair Mode Active</p>
            <p>All "heavy" components (charts, complex tables) have been stripped. If you can see this and toggle the sidebar, the issue is likely a component crash or Z-index conflict.</p>
          </div>
          
          <div className="space-y-4">
            <div className="h-20 bg-muted animate-pulse rounded-lg" />
            <div className="h-20 bg-muted animate-pulse rounded-lg" />
            <div className="h-64 bg-muted animate-pulse rounded-lg" />
          </div>

          <button 
            onClick={() => alert("Logic Test: Success")}
            className="w-full py-4 bg-teal-600 text-white font-bold rounded-xl shadow-lg"
          >
            TEST BUTTON INTERACTION
          </button>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
