import React, { useEffect, useRef } from 'react';
import { useProcurement } from '../context/ProcurementContext';
import { Terminal, ShieldAlert } from 'lucide-react';

export const ExecutionTimeline: React.FC = () => {
  const { timeline } = useProcurement();
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom of timeline when new events arrive
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [timeline]);

  const severityColors = {
    info: 'text-indigo-400 border-indigo-500/10 bg-indigo-500/5',
    warning: 'text-amber-400 border-amber-500/10 bg-amber-500/5',
    success: 'text-emerald-400 border-emerald-500/10 bg-emerald-500/5',
    error: 'text-red-400 border-red-500/10 bg-red-500/5',
  };

  const agentBadges = {
    coordinator: 'text-blue-400 border-blue-500/20 bg-blue-500/10',
    supplier: 'text-purple-400 border-purple-500/20 bg-purple-500/10',
    finance: 'text-emerald-400 border-emerald-500/20 bg-emerald-500/10',
    warehouse: 'text-amber-400 border-amber-500/20 bg-amber-500/10',
    risk: 'text-red-400 border-red-500/20 bg-red-500/10',
    system: 'text-slate-400 border-slate-500/20 bg-slate-500/10',
  };

  return (
    <div className="glass-panel rounded-2xl p-6 shadow-xl border border-white/10 flex flex-col h-[280px]">
      <div className="flex items-center justify-between pb-3 mb-3 border-b border-white/5 flex-shrink-0">
        <div className="flex items-center space-x-2">
          <Terminal className="w-5 h-5 text-indigo-400" />
          <h2 className="text-sm font-bold tracking-wider uppercase text-white m-0">
            Agent Execution Timeline & Console
          </h2>
        </div>
        <div className="text-[10px] font-mono text-slate-500 uppercase tracking-widest font-bold">
          Live Feed
        </div>
      </div>

      {timeline.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center text-center text-slate-500 border border-dashed border-white/5 rounded-xl p-4">
          <Terminal className="w-8 h-8 text-slate-600 mb-2 animate-pulse" />
          <p className="text-xs font-mono">Telemetry feed offline. Execute procurement request to start.</p>
        </div>
      ) : (
        <div 
          ref={scrollRef}
          className="flex-1 overflow-y-auto space-y-2.5 pr-2 font-mono text-xs"
        >
          {timeline.map((event) => (
            <div 
              key={event.id}
              className={`flex items-start justify-between p-2.5 rounded-lg border ${severityColors[event.type]} transition-all hover:bg-white/[0.02]`}
            >
              <div className="flex items-start space-x-3">
                {/* Timestamp */}
                <span className="text-[10px] text-slate-500 font-bold select-none pt-0.5">
                  [{event.timestamp}]
                </span>

                {/* Event details */}
                <div className="space-y-1">
                  <span className={`inline-block px-1.5 py-0.5 text-[9px] uppercase font-bold rounded border ${agentBadges[event.agent]}`}>
                    {event.agent}
                  </span>
                  <p className="text-slate-200 text-xs leading-normal">
                    {event.message}
                  </p>
                </div>
              </div>

              {/* Icon Indicator for Errors / Warnings */}
              {(event.type === 'error' || event.type === 'warning') && (
                <ShieldAlert className="w-4 h-4 text-amber-500 mt-0.5 flex-shrink-0 animate-pulse" />
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
