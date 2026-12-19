import { Sparkles } from "lucide-react";
import { Link } from "react-router-dom";

export function Footer() {
  return (
    <footer className="border-t border-zinc-200 bg-white">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <div className="h-7 w-7 rounded-lg bg-brand-600 flex items-center justify-center">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <span className="font-semibold text-zinc-900">BlogCraft AI</span>
          <span className="text-zinc-400 text-sm">— Multi-agent writing powered by Groq</span>
        </div>
        <div className="flex items-center gap-6 text-sm text-zinc-500">
          <Link to="/register" className="hover:text-zinc-900 transition-colors">
            Start Writing
          </Link>
          <Link to="/login" className="hover:text-zinc-900 transition-colors">
            Sign In
          </Link>
          <span>© {new Date().getFullYear()} BlogCraft AI</span>
        </div>
      </div>
    </footer>
  );
}
