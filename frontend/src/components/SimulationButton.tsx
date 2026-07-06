import React from 'react';
import { useProcurement } from '../context/ProcurementContext';
import { ShieldAlert, RefreshCcw } from 'lucide-react';

export const SimulationButton: React.FC = () => {
  const { simulateSupplierDelay, isRunning, mission, isSimulatingDelay } = useProcurement();

  // Disabled cases:
  // 1. Workflow is currently running the standard simulation
  // 2. No request has been submitted yet (mission is null)
  const isButtonDisabled = isRunning || !mission;

  return (
    <div className="glass-panel rounded-xl p-4 border border-white/10 flex items-center justify-between">
      <div className="flex items-center space-x-3 pr-4">
        <div className="p-2 rounded-lg bg-red-500/10 text-red-400 border border-red-500/20">
          <ShieldAlert className="w-5 h-5 animate-pulse" />
        </div>
        <div>
          <h4 className="text-xs font-bold text-white font-mono uppercase tracking-wider">
            Autonomous Exceptions Training
          </h4>
          <p className="text-[11px] text-slate-400 leading-normal max-w-md mt-0.5 font-sans">
            Inject a simulated shipping port strike to force the Supplier, Risk, and Coordinator agents into an autonomous replanning loop.
          </p>
        </div>
      </div>

      <button
        onClick={simulateSupplierDelay}
        disabled={isButtonDisabled}
        className={`flex items-center space-x-1.5 py-3 px-5 rounded-lg text-xs font-bold font-mono tracking-wider uppercase transition-all duration-300 ${
          isButtonDisabled
            ? 'bg-slate-800 border border-slate-700 text-slate-500 cursor-not-allowed'
            : 'bg-gradient-to-r from-red-500 via-orange-500 to-amber-500 text-white shadow-lg shadow-red-500/20 hover:shadow-red-500/40 border border-white/10 hover:border-white/20 active:scale-95'
        }`}
      >
        <RefreshCcw className={`w-4 h-4 ${isRunning && isSimulatingDelay ? 'animate-spin' : ''}`} />
        <span>Simulate Supplier Delay</span>
      </button>
    </div>
  );
};
