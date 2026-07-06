import React from 'react';
import { useProcurement } from '../context/ProcurementContext';
import { AgentCard } from './AgentCard';
import { motion } from 'framer-motion';
import { CheckCircle, Shield } from 'lucide-react';

export const AgentNetwork: React.FC = () => {
  const { agents, activeConnections, recommendation } = useProcurement();

  // Helper to check if a connection is active
  const isConnectionActive = (id: string) => activeConnections.includes(id);

  // Connection stroke colors based on active state
  const getStrokeColor = (id: string) => {
    return isConnectionActive(id) 
      ? '#818cf8' // Indigo 400 active
      : 'rgba(255, 255, 255, 0.06)';
  };

  const getStrokeWidth = (id: string) => {
    return isConnectionActive(id) ? 3 : 1.5;
  };

  return (
    <div className="glass-panel rounded-2xl p-6 shadow-xl border border-white/10 relative overflow-hidden bg-dot-grid flex-1">
      <div className="flex items-center justify-between pb-4 mb-6 border-b border-white/5">
        <div className="flex items-center space-x-2">
          <Shield className="w-5 h-5 text-indigo-400" />
          <h2 className="text-sm font-bold tracking-wider uppercase text-white m-0">
            Interactive AI Operations Network
          </h2>
        </div>
        <div className="text-[10px] font-mono text-slate-500">
          Google ADK Orchestration Graph
        </div>
      </div>

      {/* SVG Network Connector Layer (behind the cards) */}
      <div className="absolute inset-0 pointer-events-none z-0">
        <svg className="w-full h-full" xmlns="http://www.w3.org/2000/svg">
          <defs>
            {/* Glowing filter for active paths */}
            <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="3" result="blur" />
              <feComposite in="SourceGraphic" in2="blur" operator="over" />
            </filter>
          </defs>

          {/* 1. Coordinator to Supplier */}
          <path
            d="M 50% 120 L 50% 200"
            stroke={getStrokeColor('coordinator-supplier')}
            strokeWidth={getStrokeWidth('coordinator-supplier')}
            fill="none"
            filter={isConnectionActive('coordinator-supplier') ? 'url(#glow)' : undefined}
          />
          {isConnectionActive('coordinator-supplier') && (
            <path
              d="M 50% 120 L 50% 200"
              stroke="#818cf8"
              strokeWidth="3"
              strokeDasharray="6, 6"
              fill="none"
              className="animate-flow-dash"
            />
          )}

          {/* 2. Supplier to Finance (Diagonal Left) */}
          <path
            d="M 50% 320 Q 50% 360, 20% 360 T 20% 410"
            stroke={getStrokeColor('supplier-finance') || getStrokeColor('coordinator-finance')}
            strokeWidth={getStrokeWidth('supplier-finance') || getStrokeWidth('coordinator-finance') ? 2 : 1.5}
            fill="none"
            filter={isConnectionActive('coordinator-finance') ? 'url(#glow)' : undefined}
          />
          {isConnectionActive('coordinator-finance') && (
            <path
              d="M 50% 320 Q 50% 360, 20% 360 T 20% 410"
              stroke="#10b981"
              strokeWidth="2.5"
              strokeDasharray="6, 6"
              fill="none"
              className="animate-flow-dash"
            />
          )}

          {/* 3. Supplier to Warehouse (Straight Down) */}
          <path
            d="M 50% 320 L 50% 410"
            stroke={getStrokeColor('supplier-warehouse') || getStrokeColor('coordinator-warehouse')}
            strokeWidth={getStrokeWidth('supplier-warehouse') || getStrokeWidth('coordinator-warehouse') ? 2 : 1.5}
            fill="none"
            filter={isConnectionActive('coordinator-warehouse') ? 'url(#glow)' : undefined}
          />
          {isConnectionActive('coordinator-warehouse') && (
            <path
              d="M 50% 320 L 50% 410"
              stroke="#f59e0b"
              strokeWidth="2.5"
              strokeDasharray="6, 6"
              fill="none"
              className="animate-flow-dash"
            />
          )}

          {/* 4. Supplier to Risk / Supplier to Risk in delay */}
          <path
            d="M 50% 320 Q 50% 360, 80% 360 T 80% 410"
            stroke={getStrokeColor('supplier-risk') || getStrokeColor('coordinator-risk') || getStrokeColor('risk-coordinator')}
            strokeWidth={getStrokeWidth('supplier-risk') || getStrokeWidth('coordinator-risk') || getStrokeWidth('risk-coordinator') ? 2 : 1.5}
            fill="none"
            filter={(isConnectionActive('supplier-risk') || isConnectionActive('coordinator-risk') || isConnectionActive('risk-coordinator')) ? 'url(#glow)' : undefined}
          />
          {(isConnectionActive('supplier-risk') || isConnectionActive('coordinator-risk') || isConnectionActive('risk-coordinator')) && (
            <path
              d="M 50% 320 Q 50% 360, 80% 360 T 80% 410"
              stroke={isConnectionActive('supplier-risk') ? '#ef4444' : '#ef4444'}
              strokeWidth="2.5"
              strokeDasharray="6, 6"
              fill="none"
              className="animate-flow-dash"
            />
          )}

          {/* 5. Finance to Final Decision */}
          <path
            d="M 20% 530 Q 20% 580, 50% 580"
            stroke={getStrokeColor('finance-decision')}
            strokeWidth={getStrokeWidth('finance-decision')}
            fill="none"
          />
          {isConnectionActive('finance-decision') && (
            <path
              d="M 20% 530 Q 20% 580, 50% 580"
              stroke="#10b981"
              strokeWidth="2.5"
              strokeDasharray="6, 6"
              fill="none"
              className="animate-flow-dash"
            />
          )}

          {/* 6. Warehouse to Final Decision */}
          <path
            d="M 50% 530 L 50% 580"
            stroke={getStrokeColor('warehouse-decision')}
            strokeWidth={getStrokeWidth('warehouse-decision')}
            fill="none"
          />
          {isConnectionActive('warehouse-decision') && (
            <path
              d="M 50% 530 L 50% 580"
              stroke="#f59e0b"
              strokeWidth="2.5"
              strokeDasharray="6, 6"
              fill="none"
              className="animate-flow-dash"
            />
          )}

          {/* 7. Risk to Final Decision */}
          <path
            d="M 80% 530 Q 80% 580, 50% 580"
            stroke={getStrokeColor('risk-decision')}
            strokeWidth={getStrokeWidth('risk-decision')}
            fill="none"
          />
          {isConnectionActive('risk-decision') && (
            <path
              d="M 80% 530 Q 80% 580, 50% 580"
              stroke="#ef4444"
              strokeWidth="2.5"
              strokeDasharray="6, 6"
              fill="none"
              className="animate-flow-dash"
            />
          )}
        </svg>
      </div>

      {/* Nodes Container */}
      <div className="relative z-10 space-y-8">
        
        {/* Row 1: Coordinator */}
        <div className="flex justify-center">
          <div className="w-[300px]">
            <AgentCard agent={agents.coordinator} />
          </div>
        </div>

        {/* Row 2: Supplier */}
        <div className="flex justify-center">
          <div className="w-[300px]">
            <AgentCard agent={agents.supplier} />
          </div>
        </div>

        {/* Row 3: Parallel Validation (Finance, Warehouse, Risk) */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <AgentCard agent={agents.finance} />
          <AgentCard agent={agents.warehouse} />
          <AgentCard agent={agents.risk} />
        </div>

        {/* Row 4: Final Decision Node Indicator */}
        <div className="flex justify-center pt-2">
          <motion.div 
            className={`flex items-center space-x-2 px-4 py-2.5 rounded-full border bg-slate-950 font-mono text-xs ${
              recommendation.supplierName !== 'None' 
                ? 'border-emerald-500/30 text-emerald-400 glow-green' 
                : 'border-white/5 text-slate-500'
            }`}
            animate={{
              scale: recommendation.supplierName !== 'None' ? [1, 1.05, 1] : 1,
            }}
            transition={{ repeat: Infinity, duration: 3, ease: "easeInOut" }}
          >
            <CheckCircle className={`w-4 h-4 ${recommendation.supplierName !== 'None' ? 'text-emerald-400' : 'text-slate-600'}`} />
            <span className="font-bold uppercase tracking-wider">
              {recommendation.supplierName !== 'None' ? 'Decision Generated' : 'Final Decision Node'}
            </span>
          </motion.div>
        </div>

      </div>
    </div>
  );
};
