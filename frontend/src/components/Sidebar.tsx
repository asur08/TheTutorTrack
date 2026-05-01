import Link from "next/link";
import { LayoutDashboard, Users, BookOpen, BarChart3, Settings, Library, ChevronDown } from "lucide-react";

export default function Sidebar() {
  return (
    <aside className="w-64 bg-white border-r border-gray-100 flex flex-col h-screen fixed left-0 top-0">
      {/* Brand */}
      <div className="p-6 flex items-center space-x-3">
        <div className="w-10 h-10 bg-teal-600 rounded-lg flex items-center justify-center text-white font-bold text-lg">
          T
        </div>
        <div>
          <h2 className="font-bold text-gray-900 leading-tight">TutorTrack AI</h2>
          <p className="text-xs text-gray-500">Teacher Portal</p>
        </div>
      </div>

      {/* Navigation */}
      <div className="px-4 py-2">
        <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-4 px-2">Navigation</p>
        <nav className="space-y-1">
          <Link href="/" className="flex items-center space-x-3 px-3 py-2.5 bg-teal-50 text-teal-700 rounded-lg font-medium transition-colors">
            <LayoutDashboard className="w-5 h-5" />
            <span>Dashboard</span>
          </Link>
          <Link href="#" className="flex items-center space-x-3 px-3 py-2.5 text-gray-600 hover:bg-gray-50 hover:text-gray-900 rounded-lg font-medium transition-colors">
            <Users className="w-5 h-5" />
            <span>My Batches</span>
          </Link>
          <Link href="#" className="flex items-center space-x-3 px-3 py-2.5 text-gray-600 hover:bg-gray-50 hover:text-gray-900 rounded-lg font-medium transition-colors">
            <Library className="w-5 h-5" />
            <span>Student Records</span>
          </Link>
          <Link href="#" className="flex items-center space-x-3 px-3 py-2.5 text-gray-600 hover:bg-gray-50 hover:text-gray-900 rounded-lg font-medium transition-colors">
            <BookOpen className="w-5 h-5" />
            <span>NCERT Roadmap</span>
          </Link>
          <Link href="#" className="flex items-center space-x-3 px-3 py-2.5 text-gray-600 hover:bg-gray-50 hover:text-gray-900 rounded-lg font-medium transition-colors">
            <BarChart3 className="w-5 h-5" />
            <span>Analytics</span>
          </Link>
          <Link href="#" className="flex items-center space-x-3 px-3 py-2.5 text-gray-600 hover:bg-gray-50 hover:text-gray-900 rounded-lg font-medium transition-colors">
            <Settings className="w-5 h-5" />
            <span>Settings</span>
          </Link>
        </nav>
      </div>

      {/* Bottom Profile */}
      <div className="mt-auto p-4 border-t border-gray-100">
        <button className="w-full flex items-center justify-between p-2 hover:bg-gray-50 rounded-lg transition-colors">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 bg-teal-100 text-teal-700 rounded-full flex items-center justify-center font-bold text-sm">
              MA
            </div>
            <div className="text-left">
              <p className="text-sm font-semibold text-gray-900 leading-none">Ms. Anjali</p>
              <p className="text-xs text-gray-500 mt-1">Teacher</p>
            </div>
          </div>
          <ChevronDown className="w-4 h-4 text-gray-400" />
        </button>
      </div>
    </aside>
  );
}
