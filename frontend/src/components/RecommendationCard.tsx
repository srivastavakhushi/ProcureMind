import React, { useState } from 'react';
import { useProcurement } from '../context/ProcurementContext';
import { motion, AnimatePresence } from 'framer-motion';
import { Check, X, Award, Compass, ChevronDown, ChevronUp } from 'lucide-react';

export const RecommendationCard: React.FC = () => {
  const { recommendation, setRecommendationDecision, isRunning } = useProcurement();
  const [isReasoningExpanded, setIsReasoningExpanded] = useState<boolean>(true);

  if (recommendation.supplierName === 'None') {
    return (
      <div className="glass-panel rounded-2xl p-6 shadow-xl border border-white/5 h-full flex flex-col items-center justify-center text-center text-slate-500">
        <Compass className="w-12 h-12 text-slate-600 mb-3 animate-pulse" />
        <h3 className="text-sm font-semibold text-slate-400">Recommendation Engine Offline</h3>
        <p className="text-xs text-slate-500 max-w-xs mt-1">
          Execute a procurement workflow in the left panel. The ADK system will orchestrate consensus and display decision outputs here.
        </p>
      </div>
    );
  }

  const {
    supplierName,
    decision,
    confidenceScore,
    factors,
    reasoning,
    budgetApproved,
    warehouseReserved,
    riskStatus,
  } = recommendation;

  const decisionStyles = {
    none: 'border-slate-800 text-slate-400 bg-slate-900/50',
    pending: 'border-amber-500/30 text-amber-400 bg-amber-500/10 glow-orange',
    approved: 'border-emerald-500/30 text-emerald-400 bg-emerald-500/10 glow-green',
    rejected: 'border-red-500/30 text-red-400 bg-red-500/10 glow-red',
  }[decision];

  const getRiskColor = (status: typeof riskStatus) => {
    if (status === 'low') return 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20';
    if (status === 'medium') return 'text-amber-400 bg-amber-500/10 border-amber-500/20';
    return 'text-red-400 bg-red-500/10 border-red-500/20';
  };

  return (
    <div className="glass-panel rounded-2xl p-6 shadow-xl border border-white/10 relative overflow-hidden h-full flex flex-col justify-between">
      {/* Background decoration */}
      <div className="absolute -bottom-10 -right-10 w-40 h-40 bg-emerald-500/5 blur-3xl rounded-full -z-10" />

      <div className="space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-white/5">
          <div className="flex items-center space-x-2">
            <Award className="w-5 h-5 text-emerald-400" />
            <h2 className="text-lg font-bold text-white m-0">Final Recommendation</h2>
          </div>
          <div className={`px-2.5 py-1 text-[10px] uppercase font-mono font-bold tracking-wider rounded border ${decisionStyles}`}>
            {decision}
          </div>
        </div>

        {/* Primary recommendation card details */}
        <div className="bg-white/[0.02] border border-white/5 rounded-xl p-4">
          <span className="text-[10px] font-mono text-slate-500 uppercase tracking-wider block">
            Recommended Supplier
          </span>
          <div className="text-xl font-bold text-slate-100 mt-1">
            {supplierName}
          </div>

          {/* Key metrics grid */}
          <div className="grid grid-cols-2 gap-3 mt-3.5 pt-3 border-t border-white/5">
            <div>
              <span className="text-[9px] font-mono text-slate-500 uppercase tracking-wider block">
                Confidence Score
              </span>
              <div className="flex items-center space-x-1.5 mt-1">
                {/* Micro progress bar */}
                <div className="w-full bg-slate-900 rounded-full h-1.5 overflow-hidden">
                  <div 
                    className="bg-emerald-500 h-1.5 rounded-full transition-all duration-500" 
                    style={{ width: `${confidenceScore}%` }}
                  />
                </div>
                <span className="text-xs font-bold text-emerald-400 font-mono">{confidenceScore}%</span>
              </div>
            </div>

            <div>
              <span className="text-[9px] font-mono text-slate-500 uppercase tracking-wider block">
                Consensus Level
              </span>
              <span className="text-xs font-bold text-slate-200 block mt-1 font-mono">
                {confidenceScore > 90 ? 'Consensus Approved' : 'Consensus Re-routed'}
              </span>
            </div>
          </div>
        </div>

        {/* Validation indicators */}
        <div className="grid grid-cols-3 gap-2">
          {/* Budget */}
          <div className="bg-white/[0.01] border border-white/5 rounded-lg p-2 text-center">
            <span className="text-[8px] font-mono text-slate-500 uppercase tracking-wider block">
              Budget Approved
            </span>
            <span className={`text-[10px] font-bold block mt-1 ${budgetApproved ? 'text-emerald-400' : 'text-slate-500'}`}>
              {budgetApproved ? '✔ YES' : 'Pending'}
            </span>
          </div>

          {/* Warehouse */}
          <div className="bg-white/[0.01] border border-white/5 rounded-lg p-2 text-center">
            <span className="text-[8px] font-mono text-slate-500 uppercase tracking-wider block">
              Warehouse Space
            </span>
            <span className={`text-[10px] font-bold block mt-1 ${warehouseReserved ? 'text-emerald-400' : 'text-slate-500'}`}>
              {warehouseReserved ? '✔ RESERVED' : 'Pending'}
            </span>
          </div>

          {/* Risk */}
          <div className="bg-white/[0.01] border border-white/5 rounded-lg p-2 text-center">
            <span className="text-[8px] font-mono text-slate-500 uppercase tracking-wider block">
              Risk Level
            </span>
            <span className={`text-[9px] font-bold block mt-1 px-1 py-0.5 rounded border capitalize ${getRiskColor(riskStatus)}`}>
              {riskStatus} Risk
            </span>
          </div>
        </div>

        {/* Decision Factors */}
        <div>
          <span className="text-[10px] font-mono text-slate-500 uppercase tracking-wider block mb-2 font-bold">
            Decision Factors
          </span>
          <div className="space-y-1.5 bg-black/45 border border-white/5 p-3 rounded-xl">
            {factors.map((factor, idx) => (
              <div key={idx} className="flex items-center space-x-2 text-xs">
                {factor.positive ? (
                  <Check className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />
                ) : (
                  <X className="w-3.5 h-3.5 text-red-400 flex-shrink-0" />
                )}
                <span className={factor.positive ? 'text-slate-300' : 'text-slate-400'}>
                  {factor.text}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Expandable AI Reasoning Section */}
        <div className="border border-white/5 rounded-xl overflow-hidden bg-white/[0.01]">
          <button
            onClick={() => setIsReasoningExpanded(!isReasoningExpanded)}
            className="w-full flex items-center justify-between p-3 bg-white/[0.02] text-xs font-mono text-slate-300 font-bold hover:bg-white/[0.04] transition-colors"
          >
            <span>AI Reasoning & consensus log</span>
            {isReasoningExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>

          <AnimatePresence initial={false}>
            {isReasoningExpanded && (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.2 }}
                className="overflow-hidden"
              >
                <div className="p-3 border-t border-white/5 text-[11px] font-mono leading-relaxed text-slate-400 whitespace-pre-line max-h-[160px] overflow-y-auto">
                  {reasoning}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>

      {/* Action Buttons: Approve / Reject */}
      <div className="pt-4 border-t border-white/5 flex gap-3 mt-4">
        <button
          onClick={() => setRecommendationDecision('approved')}
          disabled={isRunning || decision === 'approved'}
          className={`flex-1 flex items-center justify-center space-x-1.5 py-2.5 rounded-lg text-xs font-bold font-mono transition-all uppercase ${
            decision === 'approved'
              ? 'bg-emerald-500/25 border border-emerald-500/35 text-emerald-400 cursor-not-allowed'
              : 'bg-emerald-500 hover:bg-emerald-400 text-slate-950 border border-emerald-600 hover:shadow-lg hover:shadow-emerald-500/10 active:scale-95'
          } disabled:opacity-50`}
        >
          <Check className="w-4 h-4" />
          <span>Approve Recommendation</span>
        </button>

        <button
          onClick={() => setRecommendationDecision('rejected')}
          disabled={isRunning || decision === 'rejected'}
          className={`flex-1 flex items-center justify-center space-x-1.5 py-2.5 rounded-lg text-xs font-bold font-mono transition-all uppercase ${
            decision === 'rejected'
              ? 'bg-red-500/25 border border-red-500/35 text-red-400 cursor-not-allowed'
              : 'bg-transparent border border-red-500/40 text-red-400 hover:bg-red-500/10 hover:border-red-500 hover:shadow-lg hover:shadow-red-500/10 active:scale-95'
          } disabled:opacity-50`}
        >
          <X className="w-4 h-4" />
          <span>Reject</span>
        </button>
      </div>
    </div>
  );
};
