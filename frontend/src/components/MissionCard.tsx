import React from 'react';
import { useProcurement } from '../context/ProcurementContext';
import { Target, DollarSign, Calendar, Package, Award } from 'lucide-react';

export const MissionCard: React.FC = () => {
  const { mission } = useProcurement();

  if (!mission) {
    return (
      <div className="glass-panel rounded-xl p-6 border border-dashed border-white/10 flex flex-col items-center justify-center text-center">
        <Target className="w-8 h-8 text-slate-500 mb-2 animate-pulse" />
        <h3 className="text-sm font-semibold text-slate-300">No Active Mission</h3>
        <p className="text-xs text-slate-500 max-w-xs mt-1">
          Configure a purchase request in the left panel and click 'Execute Procurement' to initiate the orchestration.
        </p>
      </div>
    );
  }

  const priorityColors = {
    low: 'text-blue-400 bg-blue-500/10 border-blue-500/20',
    medium: 'text-amber-400 bg-amber-500/10 border-amber-500/20',
    high: 'text-orange-400 bg-orange-500/10 border-orange-500/20',
    critical: 'text-red-400 bg-red-500/10 border-red-500/20',
  };

  return (
    <div className="glass-panel rounded-xl p-5 border border-white/10 shadow-lg shadow-black/30 relative overflow-hidden">
      {/* Background radial accent */}
      <div className="absolute top-0 right-0 w-32 h-32 bg-indigo-500/5 blur-3xl rounded-full" />
      
      <div className="flex items-center justify-between border-b border-white/5 pb-3 mb-4">
        <div className="flex items-center space-x-2">
          <div className="p-1.5 rounded-lg bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
            <Target className="w-4 h-4" />
          </div>
          <div>
            <span className="text-[10px] text-slate-500 uppercase tracking-widest font-semibold font-mono">
              Orchestration Target
            </span>
            <h2 className="text-sm font-bold text-white leading-none mt-0.5">
              Active Procurement Mission
            </h2>
          </div>
        </div>
        <div className={`px-2.5 py-1 text-[10px] uppercase font-mono font-bold tracking-wider rounded border ${priorityColors[mission.priority]}`}>
          {mission.priority} Priority
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {/* Category */}
        <div className="bg-white/[0.02] border border-white/5 rounded-lg p-2.5">
          <span className="text-[10px] text-slate-500 font-mono uppercase tracking-wider block">
            Category
          </span>
          <div className="flex items-center space-x-1.5 mt-1.5">
            <Package className="w-3.5 h-3.5 text-indigo-400" />
            <span className="text-xs font-bold text-slate-200 truncate">{mission.category}</span>
          </div>
        </div>

        {/* Department */}
        <div className="bg-white/[0.02] border border-white/5 rounded-lg p-2.5">
          <span className="text-[10px] text-slate-500 font-mono uppercase tracking-wider block">
            Department
          </span>
          <div className="flex items-center space-x-1.5 mt-1.5">
            <Award className="w-3.5 h-3.5 text-purple-400" />
            <span className="text-xs font-bold text-slate-200 truncate">{mission.department}</span>
          </div>
        </div>

        {/* Quantity */}
        <div className="bg-white/[0.02] border border-white/5 rounded-lg p-2.5">
          <span className="text-[10px] text-slate-500 font-mono uppercase tracking-wider block">
            Quantity
          </span>
          <div className="flex items-center space-x-1.5 mt-1.5 font-mono">
            <span className="text-xs font-bold text-slate-200">
              {mission.quantity.toLocaleString()} units
            </span>
          </div>
        </div>

        {/* Budget */}
        <div className="bg-white/[0.02] border border-white/5 rounded-lg p-2.5">
          <span className="text-[10px] text-slate-500 font-mono uppercase tracking-wider block">
            Allocated Budget
          </span>
          <div className="flex items-center space-x-1.5 mt-1.5 font-mono">
            <DollarSign className="w-3.5 h-3.5 text-emerald-400" />
            <span className="text-xs font-bold text-slate-200">
              {mission.budget.toLocaleString()} USD
            </span>
          </div>
        </div>

        {/* Deadline */}
        <div className="bg-white/[0.02] border border-white/5 rounded-lg p-2.5 col-span-2 md:col-span-1">
          <span className="text-[10px] text-slate-500 font-mono uppercase tracking-wider block">
            Required Deadline
          </span>
          <div className="flex items-center space-x-1.5 mt-1.5 font-mono">
            <Calendar className="w-3.5 h-3.5 text-slate-400" />
            <span className="text-xs font-bold text-slate-200">
              {mission.deadline}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
