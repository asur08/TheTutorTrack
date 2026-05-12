"use client"

import * as React from "react"
import { usePathname } from "next/navigation"
import {
  Home,
  Calendar,
  MessageSquare,
  Wallet,
  Users,
  GraduationCap,
  ChevronDown,
  Zap,
  LogOut,
} from "lucide-react"
import { globalLogout } from "@/lib/auth-utils"

import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarFooter,
  SidebarRail,
} from "@/components/ui/sidebar"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { Progress } from "@/components/ui/progress"

const navItems = [
  {
    title: "Dashboard",
    icon: Home,
    href: "/dashboard",
  },
  {
    title: "My Classes",
    icon: GraduationCap,
    href: "/classes",
  },
  {
    title: "Ledger",
    icon: Wallet,
    href: "/ledger",
  },
  {
    title: "Syllabus",
    icon: GraduationCap, // Use a generic icon if syllabus icon is missing, or Calendar
    href: "/syllabus",
  },
  {
    title: "Moderation",
    icon: Users,
    href: "/moderation",
  },
  {
    title: "Support Center",
    icon: MessageSquare,
    href: "/support",
  },
]

export function AppSidebar() {
  const pathname = usePathname()

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="border-none shadow-none bg-transparent pl-10 py-8">
        <div className="flex items-center gap-3">
          <img 
            src="/logo_v8.png" 
            alt="TutorTrack Logo" 
            className="h-24 w-auto [filter:drop-shadow(0px_2px_4px_rgba(0,0,0,0.1))] [image-rendering:-webkit-optimize-contrast]" 
          />
          <div className="flex flex-col group-data-[collapsible=icon]:hidden">
            <span className="text-xs text-muted-foreground font-medium">Teacher Portal</span>
          </div>
        </div>
      </SidebarHeader>
      
      <SidebarContent>
        <SidebarGroup className="-mt-6">
          <SidebarGroupLabel>Global Navigation</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {navItems.map((item) => {
                const isActive = pathname === item.href || (item.href === "/dashboard" && pathname === "/")
                return (
                  <SidebarMenuItem key={item.title}>
                    <SidebarMenuButton 
                      asChild 
                      isActive={isActive}
                      tooltip={item.title}
                      className={isActive ? "text-primary font-medium" : ""}
                    >
                      <a href={item.href}>
                        <item.icon className="size-4" />
                        <span>{item.title}</span>
                      </a>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )
              })}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      
      <SidebarFooter className="border-t border-sidebar-border p-4 gap-4">
        {/* AI Energy Tracker */}
        <div className="flex flex-col gap-2 group-data-[collapsible=icon]:hidden">
          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center gap-1.5 text-muted-foreground font-medium">
              <Zap className="size-3 text-amber-500 fill-amber-500" />
              <span>AI Energy</span>
            </div>
            <span className="text-primary font-bold">85%</span>
          </div>
          <Progress value={85} className="h-1.5 bg-secondary" />
          <p className="text-[10px] text-muted-foreground leading-tight">
            Approx. 12 generations remaining
          </p>
        </div>

        <SidebarMenu>
          <SidebarMenuItem>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <SidebarMenuButton
                  size="lg"
                  className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
                >
                  <Avatar className="size-8 border border-primary/20">
                    <AvatarImage src="/avatars/teacher.jpg" alt="Ms. Anjali" />
                    <AvatarFallback className="bg-primary/10 text-primary text-xs font-medium">
                      MA
                    </AvatarFallback>
                  </Avatar>
                  <div className="flex flex-col gap-0.5 leading-none group-data-[collapsible=icon]:hidden">
                    <span className="text-sm font-medium">Ms. Anjali</span>
                    <span className="text-[10px] font-bold text-primary/80 tracking-wider">TCH-1001</span>
                  </div>
                  <ChevronDown className="ml-auto size-4 group-data-[collapsible=icon]:hidden text-muted-foreground" />
                </SidebarMenuButton>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                side="top"
                className="w-[--radix-dropdown-menu-trigger-width]"
                align="start"
              >
                <DropdownMenuItem className="cursor-pointer">Profile</DropdownMenuItem>
                <DropdownMenuItem className="cursor-pointer">Account Settings</DropdownMenuItem>
                <DropdownMenuItem 
                  className="cursor-pointer text-destructive focus:text-destructive"
                  onClick={globalLogout}
                >
                  <LogOut className="mr-2 size-4" />
                  Log out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </SidebarMenuItem>
          
          <SidebarMenuItem className="group-data-[collapsible=icon]:hidden mt-2">
            <SidebarMenuButton 
              className="text-muted-foreground hover:text-destructive transition-colors"
              onClick={globalLogout}
            >
              <LogOut className="size-4" />
              <span>Logout</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
      
      <SidebarRail />
    </Sidebar>
  )
}
