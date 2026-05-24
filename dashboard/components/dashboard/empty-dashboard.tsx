"use client"

import { Rocket, MessageSquare, Plus, Zap } from "lucide-react"
import { motion } from "framer-motion"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"

interface EmptyDashboardProps {
  name?: string
}

export function EmptyDashboard({ name = "Teacher" }: EmptyDashboardProps) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.5 }}
      className="w-full"
    >
      <div className="relative overflow-hidden bg-white rounded-[2.5rem] border border-indigo-100/50 shadow-2xl shadow-indigo-100/20 p-8 md:p-16 text-center">
        {/* Illustration Placeholder */}
        <div className="relative mb-8 mx-auto size-48 flex items-center justify-center">
          <div className="absolute inset-0 bg-indigo-100/50 rounded-full animate-pulse" />
          <div className="absolute inset-4 bg-indigo-200/50 rounded-full" />
          <div className="relative z-10 size-24 bg-white rounded-3xl shadow-xl flex items-center justify-center">
            <Rocket className="size-12 text-indigo-600" />
          </div>
          {/* Decorative floating elements */}
          <motion.div 
            animate={{ y: [0, -10, 0] }} 
            transition={{ duration: 3, repeat: Infinity }}
            className="absolute top-0 right-0 size-12 bg-purple-100 rounded-2xl flex items-center justify-center"
          >
            <Plus className="size-6 text-purple-600" />
          </motion.div>
          <motion.div 
            animate={{ y: [0, 10, 0] }} 
            transition={{ duration: 4, repeat: Infinity }}
            className="absolute bottom-4 left-0 size-10 bg-amber-100 rounded-full flex items-center justify-center"
          >
            <Zap className="size-5 text-amber-600" />
          </motion.div>
        </div>

        <div className="max-w-2xl mx-auto space-y-4">
          <h2 className="text-4xl font-black tracking-tight text-slate-900">
            Welcome to TutorTrack, {name}!
          </h2>
          <p className="text-xl text-muted-foreground font-medium">
            Let&apos;s get your first batch running. Choose how you&apos;d like to start.
          </p>
        </div>

        <div className="mt-12 flex flex-col sm:flex-row items-center justify-center gap-6">
          <Button 
            size="lg" 
            className="h-16 px-10 rounded-2xl font-bold text-lg bg-indigo-600 hover:bg-indigo-700 shadow-2xl shadow-indigo-200 transition-all hover:scale-105 active:scale-95 group"
          >
            <MessageSquare className="mr-3 size-6 group-hover:animate-bounce" />
            Import Students from WhatsApp
          </Button>
          <Button 
            variant="outline" 
            size="lg" 
            className="h-16 px-10 rounded-2xl font-bold text-lg border-2 border-indigo-100 hover:bg-indigo-50 transition-all hover:scale-105 active:scale-95 group"
          >
            <Plus className="mr-2 size-6 group-hover:rotate-90 transition-transform duration-300" />
            Create Manual Class
          </Button>
        </div>

        {/* Amethyst decorative blobs */}
        <div className="absolute -top-24 -right-24 size-64 bg-purple-500/5 rounded-full blur-3xl" />
        <div className="absolute -bottom-24 -left-24 size-64 bg-indigo-500/5 rounded-full blur-3xl" />
      </div>
    </motion.div>
  )
}
