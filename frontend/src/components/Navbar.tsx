import React from 'react';
import { useProcurement } from '../context/ProcurementContext';
import { Cpu, RefreshCw, Radio } from 'lucide-react';

export const Navbar: React.FC = () => {
  const { isRunning, isSimulatingDelay, resetAll } = useProcurement();

  return (
    <header className="border-b border-white/5 bg-brand-dark/80 backdrop-blur-md sticky top-0 z-50 px-6 py-4">
      <div className="max-w-7xl mx-auto flex items-center justify-between">
        {/* Left: Logo & Brand */}
        <div className="flex items-center space-x-3">
          <div className="relative flex items-center justify-center w-10 h-10 rounded-lg bg-gradient-to-br from-indigo-500 via-purple-500 to-pink-500 shadow-lg shadow-indigo-500/20">
            <Cpu className="w-5 h-5 text-white animate-pulse" />
            <div className="absolute inset-0 rounded-lg bg-gradient-to-br from-indigo-500 via-purple-500 to-pink-500 blur-sm opacity-50 -z-10" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white m-0 leading-none">
              Procure<span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-400 to-purple-400">Mind</span>
            </h1>
            <p className="text-[10px] text-slate-400 mt-1 uppercase tracking-widest font-semibold">
              Multi-Agent AI Control Center
            </p>
          </div>
        </div>

        {/* Center: System Status */}
        <div className="hidden md:flex items-center space-x-2 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs">
          <span className="relative flex h-2 w-2">
            <span className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${isRunning ? 'bg-indigo-400' : 'bg-emerald-400'}`}></span>
            <span className={`relative inline-flex rounded-full h-2 w-2 ${isRunning ? 'bg-indigo-500' : 'bg-emerald-500'}`}></span>
          </span>
          <span className="text-slate-300 font-medium font-mono uppercase">
            {isRunning 
              ? isSimulatingDelay ? 'Autonomous Replanning Engaged' : 'Workflow Execution Active' 
              : 'AI Network Idle - Awaiting Task'}
          </span>
        </div>

        {/* Right: Actions */}
        <div className="flex items-center space-x-4">
          <div className="flex items-center space-x-1.5 bg-slate-900 border border-slate-800 px-3 py-1.5 rounded-md">
            <Radio className="w-3.5 h-3.5 text-emerald-400 animate-pulse" />
            <span className="text-[10px] font-mono text-emerald-400 uppercase tracking-wider font-bold">
              ADK Core Connected
            </span>
          </div>

          <button
            onClick={resetAll}
            className="flex items-center space-x-1.5 px-3 py-1.5 text-xs text-slate-400 hover:text-white border border-white/5 hover:border-white/15 bg-white/5 rounded-md transition-all font-medium active:scale-95"
            title="Reset Control Center"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Reset</span>
          </button>
        </div>
      </div>
    </header>
  );
};
