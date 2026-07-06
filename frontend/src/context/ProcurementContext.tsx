import React, { createContext, useContext, useState, useCallback, useRef } from 'react';
import type { AgentState, AgentName, TimelineEvent, Mission, Supplier, Recommendation } from '../types';

interface ToastMessage {
  id: string;
  message: string;
  type: 'info' | 'success' | 'warning' | 'error';
}

interface ProcurementContextType {
  mission: Mission | null;
  agents: Record<AgentName, AgentState>;
  timeline: TimelineEvent[];
  suppliers: Supplier[];
  recommendation: Recommendation;
  isRunning: boolean;
  isSimulatingDelay: boolean;
  activeConnections: string[];
  toasts: ToastMessage[];
  addToast: (message: string, type: ToastMessage['type']) => void;
  removeToast: (id: string) => void;
  executeProcurement: (missionData: Mission) => void;
  simulateSupplierDelay: () => void;
  setRecommendationDecision: (decision: 'approved' | 'rejected') => void;
  resetAll: () => void;
}

const defaultAgents: Record<AgentName, AgentState> = {
  coordinator: {
    name: 'coordinator',
    label: 'Coordinator Agent',
    status: 'waiting',
    mcpCalls: [],
    reasoning: 'Awaiting purchase request execution.',
    timestamp: '--:--:--',
  },
  supplier: {
    name: 'supplier',
    label: 'Supplier Agent',
    status: 'waiting',
    mcpCalls: [],
    reasoning: 'Ready to query vendor databases.',
    timestamp: '--:--:--',
  },
  finance: {
    name: 'finance',
    label: 'Finance Agent',
    status: 'waiting',
    mcpCalls: [],
    reasoning: 'Ready for budget validation.',
    timestamp: '--:--:--',
  },
  warehouse: {
    name: 'warehouse',
    label: 'Warehouse Agent',
    status: 'waiting',
    mcpCalls: [],
    reasoning: 'Ready for space allocation checks.',
    timestamp: '--:--:--',
  },
  risk: {
    name: 'risk',
    label: 'Risk Agent',
    status: 'waiting',
    mcpCalls: [],
    reasoning: 'Ready for compliance and delay modeling.',
    timestamp: '--:--:--',
  },
};

const initialSuppliers: Supplier[] = [
  {
    name: 'Quantum Dynamics',
    price: 248000,
    leadTime: '5 days',
    reliability: 98,
    quality: 96,
    score: 95,
    recommended: false,
  },
  {
    name: 'Apex Logistics',
    price: 242000,
    leadTime: '3 days',
    reliability: 95,
    quality: 91,
    score: 92,
    recommended: false,
  },
  {
    name: 'Titan Global Industries',
    price: 265000,
    leadTime: '7 days',
    reliability: 92,
    quality: 95,
    score: 88,
    recommended: false,
  },
];

const initialRecommendation: Recommendation = {
  supplierName: 'None',
  decision: 'none',
  confidenceScore: 0,
  factors: [],
  reasoning: 'No procurement cycle executed yet.',
  budgetApproved: false,
  warehouseReserved: false,
  riskStatus: 'low',
};

const ProcurementContext = createContext<ProcurementContextType | undefined>(undefined);

export const ProcurementProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [mission, setMission] = useState<Mission | null>(null);
  const [agents, setAgents] = useState<Record<AgentName, AgentState>>(defaultAgents);
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>(initialSuppliers);
  const [recommendation, setRecommendation] = useState<Recommendation>(initialRecommendation);
  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [isSimulatingDelay, setIsSimulatingDelay] = useState<boolean>(false);
  const [activeConnections, setActiveConnections] = useState<string[]>([]);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  // Keep track of timeout IDs to cancel if resetting or re-running
  const timeoutsRef = useRef<number[]>([]);

  const clearAllTimeouts = () => {
    timeoutsRef.current.forEach(id => window.clearTimeout(id));
    timeoutsRef.current = [];
  };

  const addToast = useCallback((message: string, type: ToastMessage['type']) => {
    const id = Math.random().toString(36).substring(2, 9);
    setToasts(prev => [...prev, { id, message, type }]);
    
    const timeoutId = window.setTimeout(() => {
      removeToast(id);
    }, 5000);
    timeoutsRef.current.push(timeoutId);
  }, []);

  const removeToast = useCallback((id: string) => {
    setToasts(prev => prev.filter(t => t.id !== id));
  }, []);

  const getTimestamp = () => {
    const now = new Date();
    return now.toTimeString().split(' ')[0];
  };

  const pushTimelineEvent = (agent: AgentName | 'system', message: string, type: TimelineEvent['type']) => {
    setTimeline(prev => [
      ...prev,
      {
        id: Math.random().toString(36).substring(2, 9),
        timestamp: getTimestamp(),
        agent,
        message,
        type,
      },
    ]);
  };

  const updateAgentState = (name: AgentName, updates: Partial<AgentState>) => {
    setAgents(prev => ({
      ...prev,
      [name]: {
        ...prev[name],
        ...updates,
        timestamp: getTimestamp(),
      },
    }));
  };

  const resetAll = useCallback(() => {
    clearAllTimeouts();
    setMission(null);
    setAgents(defaultAgents);
    setTimeline([]);
    setSuppliers(initialSuppliers);
    setRecommendation(initialRecommendation);
    setIsRunning(false);
    setIsSimulatingDelay(false);
    setActiveConnections([]);
    setToasts([]);
    addToast('System reset. Awaiting instructions.', 'info');
  }, [addToast]);

  const executeProcurement = useCallback((missionData: Mission) => {
    clearAllTimeouts();
    setIsRunning(true);
    setIsSimulatingDelay(false);
    setMission(missionData);
    setSuppliers(initialSuppliers.map(s => ({ ...s, recommended: false })));
    setRecommendation(initialRecommendation);
    setTimeline([]);
    setActiveConnections([]);
    
    // Set all agents to waiting
    setAgents(defaultAgents);

    const scheduleStep = (fn: () => void, delay: number) => {
      const id = window.setTimeout(fn, delay);
      timeoutsRef.current.push(id);
    };

    // Step 1: Coordinator Starts
    scheduleStep(() => {
      updateAgentState('coordinator', {
        status: 'thinking',
        reasoning: `Parsing purchase request requirements: ${missionData.category} (Qty: ${missionData.quantity}). Resolving delegation constraints.`,
        mcpCalls: [],
      });
      pushTimelineEvent('coordinator', 'Coordinator Started: Initializing multi-agent discovery workflow', 'info');
      addToast('Coordinator Agent initialized', 'info');
    }, 500);

    // Step 2: Coordinator -> Supplier Line Active & Supplier Starts Thinking
    scheduleStep(() => {
      setActiveConnections(['coordinator-supplier']);
      updateAgentState('supplier', {
        status: 'thinking',
        reasoning: 'Scanning procurement databases & searching active supplier registers.',
        mcpCalls: [],
      });
      pushTimelineEvent('supplier', 'Supplier Agent triggered: Running market scanner', 'info');
    }, 1800);

    // Step 3: Supplier calls MCP tools
    scheduleStep(() => {
      updateAgentState('supplier', {
        status: 'mcp',
        mcpCalls: ['google-developer-knowledge/search_documents', 'list_suppliers()'],
        reasoning: 'Querying historical suppliers list for electronics and laboratory systems.',
      });
      pushTimelineEvent('supplier', 'Supplier Agent called list_suppliers()', 'info');
    }, 3200);

    scheduleStep(() => {
      updateAgentState('supplier', {
        mcpCalls: ['get_supplier_pricing()', 'get_supplier_history()'],
        reasoning: 'Fetching price proposals and reliability ratings for Quantum Dynamics, Apex Logistics, and Titan Global.',
      });
      pushTimelineEvent('supplier', 'Supplier Agent called get_supplier_pricing() & get_supplier_history()', 'info');
    }, 4800);

    // Step 4: Supplier Evaluates & Selects Primary Candidate (Quantum Dynamics)
    scheduleStep(() => {
      updateAgentState('supplier', {
        status: 'completed',
        mcpCalls: [],
        reasoning: 'Identified Quantum Dynamics as primary vendor based on perfect overall score (95) and optimal pricing.',
      });
      setSuppliers(prev => prev.map(s => s.name === 'Quantum Dynamics' ? { ...s, recommended: true } : s));
      pushTimelineEvent('supplier', 'Supplier Selected: Quantum Dynamics ($248,000, 5-day lead time)', 'success');
      addToast('Supplier selection complete: Quantum Dynamics chosen', 'success');
      setActiveConnections([]);
    }, 6500);

    // Step 5: Coordinator delegates to Finance, Warehouse, and Risk in parallel
    scheduleStep(() => {
      updateAgentState('coordinator', {
        status: 'thinking',
        reasoning: 'Supplier chosen. Dispatching checks parallelly to Finance (budget), Warehouse (space), and Risk (logistics).',
      });
      setActiveConnections(['coordinator-finance', 'coordinator-warehouse', 'coordinator-risk']);
      
      // Initialize parallel agents in Thinking
      updateAgentState('finance', {
        status: 'thinking',
        reasoning: `Verifying budget constraints. Total requested: $248,000. Department budget cap: $${missionData.budget}.`,
      });
      updateAgentState('warehouse', {
        status: 'thinking',
        reasoning: `Scanning warehouse storage charts. Checking slot availability for Qty: ${missionData.quantity}.`,
      });
      updateAgentState('risk', {
        status: 'thinking',
        reasoning: 'Scanning global transit paths, shipping indices, and supplier delay warnings.',
      });

      pushTimelineEvent('coordinator', 'Delegating validation sub-routines in parallel', 'info');
    }, 7800);

    // Step 6: Finance validation
    scheduleStep(() => {
      updateAgentState('finance', {
        status: 'mcp',
        mcpCalls: ['get_budget_balance()'],
        reasoning: 'Requesting current departmental budget ledger balance for R&D operations.',
      });
      pushTimelineEvent('finance', 'Finance Agent called get_budget_balance()', 'info');
    }, 9000);

    scheduleStep(() => {
      updateAgentState('finance', {
        status: 'completed',
        mcpCalls: [],
        reasoning: `Validated budget. Total purchase: $248,000. Ledger balance remaining: $${missionData.budget - 248000}. Approved.`,
      });
      pushTimelineEvent('finance', 'Finance Approved: Transaction fits allocated funds', 'success');
    }, 10500);

    // Step 7: Warehouse validation
    scheduleStep(() => {
      updateAgentState('warehouse', {
        status: 'mcp',
        mcpCalls: ['get_capacity()', 'reserve_slot()'],
        reasoning: 'Checking physical capacity and locking down import bay slot for date: ' + missionData.deadline,
      });
      pushTimelineEvent('warehouse', 'Warehouse Agent called reserve_slot()', 'info');
    }, 9500);

    scheduleStep(() => {
      updateAgentState('warehouse', {
        status: 'completed',
        mcpCalls: [],
        reasoning: `Confirmed space. Reserved Slot #14B in Sector A for cargo arrival. Capacity check passed.`,
      });
      pushTimelineEvent('warehouse', 'Warehouse Reserved: Slot #14B designated for cargo delivery', 'success');
    }, 11200);

    // Step 8: Risk validation
    scheduleStep(() => {
      updateAgentState('risk', {
        status: 'mcp',
        mcpCalls: ['get_delay_signals()'],
        reasoning: 'Modeling transit paths for Quantum Dynamics shipping routes. Checking weather and labor reports.',
      });
      pushTimelineEvent('risk', 'Risk Agent called get_delay_signals()', 'info');
    }, 10000);

    scheduleStep(() => {
      updateAgentState('risk', {
        status: 'completed',
        mcpCalls: [],
        reasoning: 'Risk profile is clear. Shipping lane labor dispute index at 0.04. Risk rating: Low.',
      });
      pushTimelineEvent('risk', 'Risk Evaluated: Low Risk Score (Model value: 92/100)', 'success');
    }, 11800);

    // Step 9: Coordinator compiles results and issues final decision
    scheduleStep(() => {
      setActiveConnections(['finance-decision', 'warehouse-decision', 'risk-decision']);
      updateAgentState('coordinator', {
        status: 'completed',
        reasoning: 'All validations completed. Finance, Warehouse, and Risk criteria met. Recommending Quantum Dynamics.',
      });
      
      const rec: Recommendation = {
        supplierName: 'Quantum Dynamics',
        decision: 'pending',
        confidenceScore: 97,
        factors: [
          { text: 'Lowest Cost Primary Bidder', positive: true },
          { text: 'Budget Constraints Confirmed ($248,000)', positive: true },
          { text: 'Slot #14B Reserved in Sector A', positive: true },
          { text: 'Compliance & Geopolitical Risk Low', positive: true },
          { text: 'Meets Requested Timeline (5 Days vs Req Date)', positive: true }
        ],
        reasoning: 'Quantum Dynamics matches all operational constraints. The price of $248,000 is within the budget bounds, the warehouse has approved delivery logistics, and risk factors are negligible. The team recommends executing the order immediately.',
        budgetApproved: true,
        warehouseReserved: true,
        riskStatus: 'low',
      };
      
      setRecommendation(rec);
      pushTimelineEvent('system', 'Final Recommendation Generated: Quantum Dynamics selected', 'success');
      addToast('Procurement analysis completed successfully!', 'success');
      setIsRunning(false);
      setActiveConnections([]);
    }, 13000);

  }, [addToast]);

  const simulateSupplierDelay = useCallback(() => {
    if (!mission) {
      addToast('Please execute an initial procurement request before running a delay simulation.', 'warning');
      return;
    }

    clearAllTimeouts();
    setIsRunning(true);
    setIsSimulatingDelay(true);
    setActiveConnections([]);

    const scheduleStep = (fn: () => void, delay: number) => {
      const id = window.setTimeout(fn, delay);
      timeoutsRef.current.push(id);
    };

    pushTimelineEvent('system', 'Simulation Initiated: Injecting Supplier Port Strike Exception', 'warning');
    addToast('Simulating: Supplier Delay Warning Triggered', 'warning');

    // Step 1: Supplier agent transitions to Failed / thinking due to delay detection
    scheduleStep(() => {
      updateAgentState('supplier', {
        status: 'failed',
        mcpCalls: ['get_delay_signals()'],
        reasoning: 'Logistics exception detected: Port strike at San Pedro harbor affects Quantum Dynamics deliveries. Projected delay: +15 days.',
      });
      pushTimelineEvent('supplier', 'Supplier Agent: Delay Detected (Port strike at Quantum shipping harbor)', 'error');
    }, 800);

    // Step 2: Supplier notifies Risk Agent -> Path pulses Supplier -> Risk
    scheduleStep(() => {
      setActiveConnections(['supplier-risk']);
      updateAgentState('risk', {
        status: 'thinking',
        reasoning: 'Re-evaluating shipping delay probabilities and impact scores for Quantum Dynamics.',
        mcpCalls: [],
      });
      pushTimelineEvent('risk', 'Risk Agent: Assessing logistics exception threat matrix', 'info');
    }, 2200);

    // Step 3: Risk Agent updates risk score to High and recommends alternative supplier
    scheduleStep(() => {
      updateAgentState('risk', {
        status: 'completed', // Completed analyzing
        mcpCalls: ['recommend_alternative_supplier()'],
        reasoning: 'Quantum Dynamics risk factor escalated to HIGH. Recommending immediate replanning. Primary alternative recommended: Apex Logistics.',
      });
      
      setRecommendation(prev => ({
        ...prev,
        riskStatus: 'high',
        confidenceScore: 42,
        reasoning: 'Quantum Dynamics risk level critical. Port strike delay (+15 days) violates target deadline.',
      }));

      pushTimelineEvent('risk', 'Risk Score Updated: Quantum Dynamics = HIGH. Recommending Apex Logistics.', 'warning');
      addToast('Risk Alert: Alternative Supplier Needed', 'warning');
    }, 3800);

    // Step 4: Risk reports back to Coordinator -> Path pulses Risk -> Coordinator
    scheduleStep(() => {
      setActiveConnections(['risk-coordinator']);
      updateAgentState('coordinator', {
        status: 'thinking',
        reasoning: 'Risk exception received. Triggering autonomous replanning. Querying Supplier Agent for secondary vendor details.',
      });
      pushTimelineEvent('coordinator', 'Coordinator Agent: Replanning active. Requesting Apex Logistics evaluation.', 'info');
    }, 5200);

    // Step 5: Coordinator queries Supplier Agent -> Path pulses Coordinator -> Supplier
    scheduleStep(() => {
      setActiveConnections(['coordinator-supplier']);
      updateAgentState('supplier', {
        status: 'thinking',
        reasoning: 'Re-assessing vendor pool. Analyzing Apex Logistics profile.',
        mcpCalls: [],
      });
      pushTimelineEvent('supplier', 'Supplier Agent: Re-scanning markets for secondary bidder.', 'info');
    }, 6600);

    // Step 6: Supplier Selects Alternative Supplier (Apex Logistics)
    scheduleStep(() => {
      updateAgentState('supplier', {
        status: 'completed',
        mcpCalls: ['get_supplier_pricing()'],
        reasoning: 'Apex Logistics matches priority criteria: $242,000 price, 3-day lead time (avoiding port strike routes). Selection approved.',
      });
      setSuppliers(prev => prev.map(s => {
        if (s.name === 'Apex Logistics') return { ...s, recommended: true };
        return { ...s, recommended: false };
      }));
      pushTimelineEvent('supplier', 'Supplier Agent: Alternative Supplier Selected: Apex Logistics ($242,000, 3-day lead time)', 'success');
      addToast('Supplier Switch: Apex Logistics selected', 'info');
      setActiveConnections([]);
    }, 8200);

    // Step 7: Coordinator triggers Finance and Warehouse to validate new candidate
    scheduleStep(() => {
      setActiveConnections(['coordinator-finance', 'coordinator-warehouse']);
      
      updateAgentState('finance', {
        status: 'thinking',
        reasoning: 'Recalculating budget for Apex Logistics quote: $242,000.',
      });
      updateAgentState('warehouse', {
        status: 'thinking',
        reasoning: 'Adjusting bay reservation schedule to accommodate 3-day lead time (New delivery date).',
      });
      
      pushTimelineEvent('coordinator', 'Coordinator: Dispatching parallel adjustments for Apex Logistics', 'info');
    }, 9500);

    // Step 8: Finance approves
    scheduleStep(() => {
      updateAgentState('finance', {
        status: 'completed',
        mcpCalls: ['approve_purchase()'],
        reasoning: 'Budget approved. Cost of $242,000 is under limit and saves $6,000 relative to original bid.',
      });
      pushTimelineEvent('finance', 'Finance Agent: Budget Recalculated & Approved ($242,000)', 'success');
    }, 10800);

    // Step 9: Warehouse updates
    scheduleStep(() => {
      updateAgentState('warehouse', {
        status: 'completed',
        mcpCalls: ['reserve_slot()'],
        reasoning: 'Reservation modified. Released Slot #14B, reserved Slot #22A for Apex Logistics.',
      });
      pushTimelineEvent('warehouse', 'Warehouse Agent: Receiving Slot Updated (Reserved Slot #22A)', 'success');
    }, 11400);

    // Step 10: Coordinator generates new recommendation
    scheduleStep(() => {
      setActiveConnections(['finance-decision', 'warehouse-decision', 'risk-decision']);
      updateAgentState('coordinator', {
        status: 'completed',
        reasoning: 'Autonomous replanning loop completed successfully. Apex Logistics confirmed as primary vendor.',
      });

      const rec: Recommendation = {
        supplierName: 'Apex Logistics',
        decision: 'pending',
        confidenceScore: 92,
        factors: [
          { text: 'Lowest Cost Bidder ($242,000)', positive: true },
          { text: 'Bypasses Port Strike Route', positive: true },
          { text: 'Budget Recalculated and Approved', positive: true },
          { text: 'Warehouse Slot #22A Reserved', positive: true },
          { text: 'Low-Medium Risk (Re-routed)', positive: true }
        ],
        reasoning: 'Following a shipping corridor exception for Quantum Dynamics, the platform autonomously executed a replanning loop. Apex Logistics was selected as the alternative vendor. It offers a lower price ($242,000) and faster delivery (3 days), avoiding the harbor strike. Verified and validated by Finance and Warehouse agents.',
        budgetApproved: true,
        warehouseReserved: true,
        riskStatus: 'medium',
      };

      setRecommendation(rec);
      pushTimelineEvent('system', 'Final Recommendation Updated: Apex Logistics recommended', 'success');
      addToast('Replanning complete: Apex Logistics recommended!', 'success');
      setIsRunning(false);
      setActiveConnections([]);
    }, 13000);

  }, [mission, addToast]);

  const setRecommendationDecision = useCallback((decision: 'approved' | 'rejected') => {
    setRecommendation(prev => ({ ...prev, decision }));
    pushTimelineEvent('system', `Procurement request ${decision.toUpperCase()} by Administrator`, decision === 'approved' ? 'success' : 'error');
    addToast(`Request ${decision}`, decision === 'approved' ? 'success' : 'error');
  }, [addToast]);

  return (
    <ProcurementContext.Provider value={{
      mission,
      agents,
      timeline,
      suppliers,
      recommendation,
      isRunning,
      isSimulatingDelay,
      activeConnections,
      toasts,
      addToast,
      removeToast,
      executeProcurement,
      simulateSupplierDelay,
      setRecommendationDecision,
      resetAll,
    }}>
      {children}
    </ProcurementContext.Provider>
  );
};

export const useProcurement = () => {
  const context = useContext(ProcurementContext);
  if (context === undefined) {
    throw new Error('useProcurement must be used within a ProcurementProvider');
  }
  return context;
};
