"use client"

import React from "react"
import { SidebarProvider, SidebarInset } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/dashboard/app-sidebar"
import { TopNavbar } from "@/components/dashboard/top-navbar"
import { BookOpen, GraduationCap, Layout } from "lucide-react"
import { Empty } from "@/components/ui/empty"
import { Button } from "@/components/ui/button"

export default function SyllabusPage() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-h-screen flex flex-col">
        <TopNavbar />
        <main className="flex-1 overflow-auto bg-background/50">
          <div className="container mx-auto p-4 md:p-6 space-y-6">
            <div className="flex flex-col gap-1">
              <h1 className="text-3xl font-black tracking-tight text-slate-900 leading-none">
                Syllabus Manager
              </h1>
              <p className="text-muted-foreground font-medium">
                Track curriculum coverage and manage topics across all your batches.
              </p>
            </div>

            <div className="bg-white rounded-3xl border border-slate-200 p-12 shadow-sm">
              <Empty
                icon={<BookOpen className="size-12 text-primary" />}
                title="Syllabus Management"
                description="This module is currently integrated into the Batch Workspace. We're building a global view soon!"
                action={
                  <Button onClick={() => window.location.href = "/classes"}>
                    Go to My Classes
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
