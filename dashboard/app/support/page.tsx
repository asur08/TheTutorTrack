"use client"

import React from "react"
import { SidebarProvider, SidebarInset } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/dashboard/app-sidebar"
import { TopNavbar } from "@/components/dashboard/top-navbar"
import { Headphones, LifeBuoy, MessageCircle } from "lucide-react"
import { Empty } from "@/components/ui/empty"
import { Button } from "@/components/ui/button"

export default function SupportPage() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-h-screen flex flex-col">
        <TopNavbar />
        <main className="flex-1 overflow-auto bg-background/50">
          <div className="container mx-auto p-4 md:p-6 space-y-6">
            <div className="flex flex-col gap-1">
              <h1 className="text-3xl font-black tracking-tight text-slate-900 leading-none">
                Support Center
              </h1>
              <p className="text-muted-foreground font-medium">
                Need help? Our team and AI assistant are here for you 24/7.
              </p>
            </div>

            <div className="grid gap-6 md:grid-cols-2">
              <div className="bg-white rounded-3xl border border-slate-200 p-8 shadow-sm flex flex-col items-center text-center gap-4">
                <div className="size-16 rounded-2xl bg-indigo-50 flex items-center justify-center text-indigo-600">
                  <MessageCircle className="size-8" />
                </div>
                <h3 className="text-xl font-bold text-slate-900">AI Assistant</h3>
                <p className="text-muted-foreground">Get instant answers about platform features and troubleshooting.</p>
                <Button className="w-full">Start Chat</Button>
              </div>

              <div className="bg-white rounded-3xl border border-slate-200 p-8 shadow-sm flex flex-col items-center text-center gap-4">
                <div className="size-16 rounded-2xl bg-slate-50 flex items-center justify-center text-slate-600">
                  <LifeBuoy className="size-8" />
                </div>
                <h3 className="text-xl font-bold text-slate-900">Raise a Ticket</h3>
                <p className="text-muted-foreground">Send a message to our human support team for complex issues.</p>
                <Button variant="outline" className="w-full">Create Ticket</Button>
              </div>
            </div>
          </div>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
