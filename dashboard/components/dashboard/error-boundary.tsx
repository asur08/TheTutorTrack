"use client"

import React, { Component, ErrorInfo, ReactNode } from "react"
import { AlertTriangle } from "lucide-react"
import { Button } from "@/components/ui/button"

interface Props {
  children?: ReactNode
}

interface State {
  hasError: boolean
  error: Error | null
}

export class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null
  }

  public static getDerivedStateFromError(error: Error): State {
    // Update state so the next render will show the fallback UI.
    return { hasError: true, error }
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("Uncaught error inside ErrorBoundary:", error, errorInfo)
  }

  public render() {
    if (this.state.hasError) {
      return (
        <div className="p-6 rounded-[2rem] bg-rose-50/50 border border-rose-100/50 text-center space-y-4 max-w-xl mx-auto my-12 animate-in fade-in zoom-in-95 duration-200">
          <div className="size-12 rounded-2xl bg-rose-100 flex items-center justify-center mx-auto text-rose-600">
            <AlertTriangle className="size-6" />
          </div>
          <div className="space-y-2">
            <h3 className="text-xl font-bold text-slate-900">Dashboard View Error</h3>
            <p className="text-sm text-muted-foreground max-w-md mx-auto leading-relaxed">
              A rendering mismatch occurred in this layout section. The rest of the workspace remains fully interactive and stable.
            </p>
            {this.state.error && (
              <pre className="text-left bg-slate-950 text-slate-400 p-4 rounded-xl text-xs font-mono max-h-48 overflow-auto whitespace-pre-wrap">
                {this.state.error.message}
              </pre>
            )}
          </div>
          <Button 
            variant="outline" 
            className="border-rose-200 hover:bg-rose-50/50 text-rose-700 font-bold rounded-xl"
            onClick={() => this.setState({ hasError: false, error: null })}
          >
            Reset Section
          </Button>
        </div>
      )
    }

    return this.props.children
  }
}
