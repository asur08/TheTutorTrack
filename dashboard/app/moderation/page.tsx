"use client"

import React from "react"
import { SidebarProvider, SidebarInset } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/dashboard/app-sidebar"
import { TopNavbar } from "@/components/dashboard/top-navbar"
import { Users, MessageSquare, ShieldAlert } from "lucide-react"
import { Empty } from "@/components/ui/empty"
import { Button } from "@/components/ui/button"

export default function ModerationPage() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-h-screen flex flex-col">
        <TopNavbar />
        <main className="flex-1 overflow-auto bg-background/50">
          <div className="container mx-auto p-4 md:p-6 space-y-6">
            <div className="flex flex-col gap-1">
              <h1 className="text-3xl font-black tracking-tight text-slate-900 leading-none">
                Moderation Queue
              </h1>
              <p className="text-muted-foreground font-medium">
                Review and approve student posts before they go live on the Student Corner.
              </p>
            </div>

            <div className="bg-white rounded-3xl border border-slate-200 p-12 shadow-sm">
              <Empty
                icon={<ShieldAlert className="size-12 text-primary" />}
                title="All Clear!"
                description="There are no pending posts in your moderation queue right now. You're all caught up!"
                action={
                  <Button variant="outline" onClick={() => window.location.href = "/dashboard"}>
                    Return to Dashboard
                  </Button>
                }
              />
            </div>
          </div>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
