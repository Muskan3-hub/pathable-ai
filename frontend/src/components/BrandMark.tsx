export function BrandMark() {
  return (
    <div className="flex items-center gap-3">
      <svg viewBox="0 0 32 32" className="h-9 w-9 shrink-0" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill="#1e293b" />
        <path
          d="M8 23c4-1 4-6 8-6s4-5 8-7"
          fill="none"
          stroke="#38bdf8"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeDasharray="1 5"
        />
        <circle cx="8" cy="23" r="3" fill="#38bdf8" />
        <circle cx="24" cy="10" r="3.5" fill="#f8fafc" />
      </svg>
      <div className="min-w-0">
        <p className="truncate text-base font-semibold tracking-tight text-white">PathAble AI</p>
        <p className="truncate text-xs text-slate-400">Accessible mobility planner</p>
      </div>
    </div>
  );
}
