import React, { useState } from 'react';
import { useProcurement } from '../context/ProcurementContext';
import type { Mission } from '../types';
import { Play, Sparkles, AlertCircle } from 'lucide-react';

const CATEGORIES = [
  'Enterprise Server Racks',
  'Lab Centrifuges',
  'Autonomous Delivery Drones',
  'Cleanroom Air Filtration',
  'Tactical Robotics Systems'
];

const DEPARTMENTS = [
  'R&D Operations',
  'Global Logistics',
  'IT Infrastructure',
  'Facilities & Estates',
  'Security & Intelligence'
];

export const PurchaseRequestForm: React.FC = () => {
  const { executeProcurement, isRunning } = useProcurement();

  // Get date 10 days from now as default
  const getDefaultDate = () => {
    const d = new Date();
    d.setDate(d.getDate() + 10);
    return d.toISOString().split('T')[0];
  };

  const [category, setCategory] = useState(CATEGORIES[0]);
  const [department, setDepartment] = useState(DEPARTMENTS[0]);
  const [quantity, setQuantity] = useState(150);
  const [budget, setBudget] = useState(250000);
  const [priority, setPriority] = useState<Mission['priority']>('high');
  const [deadline, setDeadline] = useState(getDefaultDate());

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isRunning) return;

    executeProcurement({
      category,
      department,
      quantity: Number(quantity),
      budget: Number(budget),
      priority,
      deadline,
    });
  };

  return (
    <div className="glass-panel rounded-2xl p-6 shadow-xl border border-white/10 relative overflow-hidden h-full flex flex-col justify-between">
      {/* Background decoration */}
      <div className="absolute -top-10 -left-10 w-40 h-40 bg-indigo-500/5 blur-3xl rounded-full -z-10" />

      <form onSubmit={handleSubmit} className="space-y-4 flex-1 flex flex-col justify-between">
        <div>
          <div className="flex items-center space-x-2 pb-4 mb-4 border-b border-white/5">
            <Sparkles className="w-5 h-5 text-indigo-400" />
            <h2 className="text-lg font-bold text-white m-0">Purchase Request</h2>
          </div>

          <div className="space-y-4">
            {/* Category */}
            <div>
              <label className="block text-xs font-mono font-bold text-slate-400 uppercase tracking-wider mb-1.5">
                Category / Product
              </label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                disabled={isRunning}
                className="w-full bg-slate-900/80 border border-white/10 rounded-lg px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 transition-colors disabled:opacity-50"
              >
                {CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            {/* Department */}
            <div>
              <label className="block text-xs font-mono font-bold text-slate-400 uppercase tracking-wider mb-1.5">
                Requesting Department
              </label>
              <select
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                disabled={isRunning}
                className="w-full bg-slate-900/80 border border-white/10 rounded-lg px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 transition-colors disabled:opacity-50"
              >
                {DEPARTMENTS.map((dept) => (
                  <option key={dept} value={dept}>
                    {dept}
                  </option>
                ))}
              </select>
            </div>

            {/* Grid for Quantity & Budget */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-mono font-bold text-slate-400 uppercase tracking-wider mb-1.5">
                  Quantity (Units)
                </label>
                <input
                  type="number"
                  min="1"
                  value={quantity}
                  onChange={(e) => setQuantity(Number(e.target.value))}
                  disabled={isRunning}
                  className="w-full bg-slate-900/80 border border-white/10 rounded-lg px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 transition-colors font-mono disabled:opacity-50"
                />
              </div>

              <div>
                <label className="block text-xs font-mono font-bold text-slate-400 uppercase tracking-wider mb-1.5">
                  Allocated Budget ($)
                </label>
                <input
                  type="number"
                  min="1000"
                  step="1000"
                  value={budget}
                  onChange={(e) => setBudget(Number(e.target.value))}
                  disabled={isRunning}
                  className="w-full bg-slate-900/80 border border-white/10 rounded-lg px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 transition-colors font-mono disabled:opacity-50"
                />
              </div>
            </div>

            {/* Grid for Priority & Deadline */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-mono font-bold text-slate-400 uppercase tracking-wider mb-1.5">
                  Priority Status
                </label>
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value as Mission['priority'])}
                  disabled={isRunning}
                  className="w-full bg-slate-900/80 border border-white/10 rounded-lg px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 transition-colors disabled:opacity-50"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-mono font-bold text-slate-400 uppercase tracking-wider mb-1.5">
                  Delivery Deadline
                </label>
                <input
                  type="date"
                  value={deadline}
                  onChange={(e) => setDeadline(e.target.value)}
                  disabled={isRunning}
                  className="w-full bg-slate-900/80 border border-white/10 rounded-lg px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 transition-colors font-mono disabled:opacity-50"
                />
              </div>
            </div>
          </div>
        </div>

        <div className="pt-6">
          <button
            type="submit"
            disabled={isRunning}
            className={`w-full flex items-center justify-center space-x-2 py-3 px-4 rounded-xl text-sm font-bold uppercase tracking-wider transition-all duration-300 font-mono active:scale-95 ${
              isRunning
                ? 'bg-slate-800 border border-slate-700 text-slate-500 cursor-not-allowed'
                : 'bg-gradient-to-r from-indigo-500 via-purple-500 to-pink-500 text-white shadow-lg shadow-indigo-500/20 hover:shadow-indigo-500/40 border border-white/10 hover:border-white/20'
            }`}
          >
            <Play className={`w-4 h-4 ${isRunning ? '' : 'fill-white'}`} />
            <span>{isRunning ? 'Orchestration Running...' : 'Execute Procurement'}</span>
          </button>

          {isRunning && (
            <div className="flex items-start space-x-2 mt-3 p-3 bg-indigo-500/5 border border-indigo-500/10 rounded-lg">
              <AlertCircle className="w-4 h-4 text-indigo-400 mt-0.5 flex-shrink-0" />
              <p className="text-[11px] text-slate-400 leading-normal">
                Google ADK Multi-Agent workflow in progress. WebSocket feed active. Check the central operation board for real-time telemetry.
              </p>
            </div>
          )}
        </div>
      </form>
    </div>
  );
};
