import type { AgentState } from '../types';
import { motion } from 'framer-motion';
import { Cpu, Terminal, CheckCircle2, AlertTriangle, Loader2 } from 'lucide-react';

interface AgentCardProps {
  agent: AgentState;
}

export const AgentCard: React.FC<AgentCardProps> = ({ agent }) => {
  const { name, label, status, mcpCalls, reasoning, timestamp } = agent;

  // Configuration for Agent styling & identity
  const config = {
    coordinator: {
      color: 'border-blue-500/30',
      glow: 'glow-blue shadow-blue-500/10',
      iconBg: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
      badge: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
    },
    supplier: {
      color: 'border-purple-500/30',
      glow: 'glow-purple shadow-purple-500/10',
      iconBg: 'bg-purple-500/10 text-purple-400 border-purple-500/20',
      badge: 'bg-purple-500/10 text-purple-400 border-purple-500/20',
    },
    finance: {
      color: 'border-emerald-500/30',
      glow: 'glow-green shadow-emerald-500/10',
      iconBg: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
      badge: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
    },
    warehouse: {
      color: 'border-amber-500/30',
      glow: 'glow-orange shadow-amber-500/10',
      iconBg: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
      badge: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
    },
    risk: {
      color: 'border-red-500/30',
      glow: 'glow-red shadow-red-500/10',
      iconBg: 'bg-red-500/10 text-red-400 border-red-500/20',
      badge: 'bg-red-500/10 text-red-400 border-red-500/20',
    },
  }[name];

  const statusLabels = {
    waiting: { text: 'Waiting', style: 'text-slate-500 border-white/5 bg-white/[0.02]' },
    thinking: { text: 'Thinking', style: 'text-blue-400 border-blue-500/20 bg-blue-500/5 animate-pulse' },
    mcp: { text: 'Calling MCP', style: 'text-purple-400 border-purple-500/20 bg-purple-500/5 animate-pulse' },
    completed: { text: 'Completed', style: 'text-emerald-400 border-emerald-500/20 bg-emerald-500/5' },
    failed: { text: 'Failed', style: 'text-red-400 border-red-500/20 bg-red-500/5 animate-bounce' },
  }[status];

  // Set card classes dynamically based on state
  const isActive = status === 'thinking' || status === 'mcp';
  const isCompleted = status === 'completed';
  const isFailed = status === 'failed';

  let borderStyle = 'border-white/5';
  let glowStyle = '';

  if (isActive) {
    borderStyle = config.color;
    glowStyle = config.glow;
  } else if (isCompleted) {
    borderStyle = 'border-emerald-500/30';
    glowStyle = 'shadow-emerald-500/5';
  } else if (isFailed) {
    borderStyle = 'border-red-500/30';
    glowStyle = 'shadow-red-500/5';
  }

  return (
    <motion.div
      layout
      className={`glass-panel rounded-xl p-4 border transition-all duration-300 relative ${borderStyle} ${glowStyle}`}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -10 }}
    >
      {/* Header Info */}
      <div className="flex items-start justify-between border-b border-white/5 pb-2.5 mb-2.5">
        <div className="flex items-center space-x-2.5">
          <div className={`p-1.5 rounded-lg border ${config.iconBg}`}>
            <Cpu className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-xs font-bold text-slate-200">{label}</h3>
            <span className="text-[9px] font-mono text-slate-500 block">
              Timestamp: {timestamp}
            </span>
          </div>
        </div>

        <div className={`px-2 py-0.5 text-[9px] font-mono uppercase tracking-wider rounded border font-bold ${statusLabels.style}`}>
          {statusLabels.text}
        </div>
      </div>

      {/* MCP Tool Calls Feed */}
      <div className="mb-2.5 bg-black/40 rounded-lg p-2 border border-white/5 min-h-[50px] flex flex-col justify-center">
        <div className="flex items-center justify-between border-b border-white/5 pb-1 mb-1">
          <span className="text-[9px] font-mono text-slate-500 uppercase font-bold flex items-center">
            <Terminal className="w-3 h-3 mr-1 text-slate-500" />
            MCP Channel
          </span>
          {status === 'mcp' && (
            <span className="text-[8px] text-purple-400 font-mono animate-pulse uppercase font-semibold">
              Live Querying
            </span>
          )}
        </div>
        
        {mcpCalls.length > 0 ? (
          <div className="space-y-1">
            {mcpCalls.map((call, idx) => (
              <div key={idx} className="flex items-center text-[10px] font-mono text-slate-300 bg-white/[0.02] border border-white/5 px-1.5 py-0.5 rounded">
                <Loader2 className="w-2.5 h-2.5 text-purple-400 animate-spin mr-1.5 flex-shrink-0" />
                <span className="truncate">{call}</span>
              </div>
            ))}
          </div>
        ) : (
          <span className="text-[10px] font-mono text-slate-500 text-center block">
            {status === 'waiting' ? 'No active stream' : 'No active MCP operations'}
          </span>
        )}
      </div>

      {/* Agent Reasoning */}
      <div className="text-[11px] leading-relaxed text-slate-400 bg-white/[0.01] rounded-lg p-2.5 border border-white/5 relative">
        <span className="text-[8px] font-mono text-slate-600 uppercase font-bold block mb-1">
          Thought Log
        </span>
        <p className="line-clamp-3 font-mono" title={reasoning}>
          {reasoning}
        </p>

        {/* Visual status indicators inside cards */}
        <div className="absolute right-2 bottom-2">
          {isCompleted && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />}
          {isFailed && <AlertTriangle className="w-3.5 h-3.5 text-red-400 animate-bounce" />}
          {isActive && <Loader2 className="w-3.5 h-3.5 text-indigo-400 animate-spin" />}
        </div>
      </div>
    </motion.div>
  );
};
