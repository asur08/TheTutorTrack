"use client"

import { Rocket, MessageSquare, Plus } from "lucide-react"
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

export function EmptyDashboard() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5 }}
      className="w-full py-12"
    >
      <Empty className="border-none bg-primary/5 rounded-[2rem] p-8 md:p-16">
        <EmptyHeader>
          <EmptyMedia variant="icon" className="size-16 bg-primary/20 text-primary mb-6">
            <Rocket className="size-8" />
          </EmptyMedia>
          <EmptyTitle className="text-3xl font-black tracking-tight text-slate-900 mb-2">
            Welcome, Teacher!
          </EmptyTitle>
          <EmptyDescription className="text-lg text-muted-foreground max-w-md mx-auto">
            Let's get your first batch started. Choose how you'd like to bring in your students.
          </EmptyDescription>
        </EmptyHeader>
        <EmptyContent className="mt-8 flex flex-col sm:flex-row gap-4">
          <Button 
            size="lg" 
            className="h-14 px-8 rounded-2xl font-bold text-lg bg-indigo-600 hover:bg-indigo-700 shadow-xl shadow-indigo-200 transition-all group"
          >
            <MessageSquare className="mr-2 size-5 group-hover:scale-110 transition-transform" />
            Import from WhatsApp
          </Button>
          <Button 
            variant="outline" 
            size="lg" 
            className="h-14 px-8 rounded-2xl font-bold text-lg border-2 border-indigo-100 hover:bg-indigo-50 transition-all group"
          >
            <Plus className="mr-2 size-5 group-hover:rotate-90 transition-transform duration-300" />
            Create Manually
          </Button>
        </EmptyContent>
      </Empty>
    </motion.div>
  )
}
