"use client"

import React from 'react'
import { CircularProgress } from './circular-progress'

interface MonthlyReportProps {
  studentName: string
  month: string
  attendance: number
  quizScore: number
  aiInsight: string
  completedChapters: string[]
  totalChapters: number
}

export function MonthlyReport({
  studentName,
  month,
  attendance,
  quizScore,
  aiInsight,
  completedChapters = [],
  totalChapters = 12
}: MonthlyReportProps) {
  return (
    <div className="bg-zinc-950 text-white rounded-2xl border border-zinc-800 p-6 shadow-2xl relative overflow-hidden max-w-2xl mx-auto my-8 font-sans">
      {/* Background Math Arcade gradient */}
      <div className="absolute inset-0 bg-gradient-to-br from-amber-500/5 via-transparent to-violet-600/5 pointer-events-none" />

      {/* Header section */}
      <div className="flex justify-between items-start border-b border-zinc-800/80 pb-4 mb-6 relative">
        <div>
          <span className="text-xs font-bold uppercase tracking-widest text-amber-500 bg-amber-500/10 px-2.5 py-1 rounded-full">
            Math Arcade Report
          </span>
          <h2 className="text-2xl font-black mt-2 tracking-tight">
            {studentName}
          </h2>
          <p className="text-xs text-zinc-400 mt-1 uppercase tracking-wide">
            {month}
          </p>
        </div>
        <div className="text-right">
          <p className="text-[10px] text-zinc-500 uppercase tracking-wider font-semibold">Overall Rating</p>
          <p className="text-xl font-black text-indigo-400 mt-0.5">S-TIER</p>
        </div>
      </div>

      {/* Main stats grid */}
      <div className="grid grid-cols-2 gap-4 mb-6 relative">
        <div className="bg-zinc-900/50 backdrop-blur-md border border-zinc-800/60 p-4 rounded-xl flex items-center gap-4">
          <CircularProgress value={attendance} size={48} strokeWidth={4} className="text-amber-500" />
          <div>
            <p className="text-xs font-bold text-zinc-400 uppercase tracking-wider">Attendance</p>
            <p className="text-lg font-black mt-0.5 text-zinc-100">{attendance}%</p>
          </div>
        </div>

        <div className="bg-zinc-900/50 backdrop-blur-md border border-zinc-800/60 p-4 rounded-xl flex items-center gap-4">
          <CircularProgress value={quizScore} size={48} strokeWidth={4} className="text-indigo-500" />
          <div>
            <p className="text-xs font-bold text-zinc-400 uppercase tracking-wider">Quiz Performance</p>
            <p className="text-lg font-black mt-0.5 text-zinc-100">{quizScore}%</p>
          </div>
        </div>
      </div>

      {/* AI Insight Section */}
      <div className="bg-zinc-900/40 backdrop-blur-md border border-zinc-800/50 p-4 rounded-xl mb-6 relative">
        <div className="flex items-center gap-2 mb-3">
          <span className="material-symbols-outlined text-amber-400 text-sm">auto_awesome</span>
          <p className="text-xs font-bold uppercase tracking-wider text-amber-400">AI Insight Section</p>
        </div>
        <p className="text-xs text-zinc-300 leading-relaxed bg-zinc-950/40 p-3.5 rounded-lg border border-zinc-800/30">
          {aiInsight || "Student is showing solid progress. Encourage regular review to reinforce concepts."}
        </p>
      </div>

      {/* Quest Map (Progress Timeline) */}
      <div className="bg-zinc-900/30 backdrop-blur-md border border-zinc-800/40 p-4 rounded-xl relative">
        <div className="flex justify-between items-center mb-3">
          <div className="flex items-center gap-2">
            <span className="text-base">🗺️</span>
            <p className="text-xs font-bold uppercase tracking-wider text-indigo-400">Quest Map Preview</p>
          </div>
          <p className="text-xs text-zinc-500 font-semibold">
            {completedChapters.length} / {totalChapters} chapters
          </p>
        </div>

        {/* Quest Map mini-nodes */}
        <div className="grid grid-cols-4 sm:grid-cols-6 gap-2.5 p-1 bg-zinc-950/40 rounded-lg border border-zinc-800/30">
          {Array.from({ length: totalChapters }).map((_, i) => {
            const isCompleted = i < completedChapters.length
            return (
              <div
                key={i}
                className={`flex flex-col items-center justify-center p-2 rounded-md border text-center transition-all duration-300 ${
                  isCompleted
                    ? 'bg-indigo-600/10 border-indigo-600/40 shadow-sm shadow-indigo-600/5 scale-100'
                    : 'bg-zinc-900 border-zinc-800 opacity-40 scale-95'
                }`}
              >
                <div className={`w-3 h-3 rounded-full mb-1 border-2 flex items-center justify-center text-[8px] font-black ${
                  isCompleted ? 'bg-indigo-600 border-indigo-200 text-white' : 'bg-zinc-800 border-zinc-600 text-zinc-500'
                }`}>
                  {isCompleted ? '✓' : ''}
                </div>
                <p className={`text-[9px] font-bold ${isCompleted ? 'text-indigo-400' : 'text-zinc-600'}`}>
                  LVL {i + 1}
                </p>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
