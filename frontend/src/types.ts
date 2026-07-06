export type AgentName = 'coordinator' | 'supplier' | 'finance' | 'warehouse' | 'risk';

export type AgentStatus = 'waiting' | 'thinking' | 'mcp' | 'completed' | 'failed';

export interface AgentState {
  name: AgentName;
  label: string;
  status: AgentStatus;
  mcpCalls: string[];
  reasoning: string;
  timestamp: string;
}

export interface TimelineEvent {
  id: string;
  timestamp: string;
  agent: AgentName | 'system';
  message: string;
  type: 'info' | 'warning' | 'success' | 'error';
}

export interface Mission {
  category: string;
  department: string;
  quantity: number;
  budget: number;
  priority: 'low' | 'medium' | 'high' | 'critical';
  deadline: string;
}

export interface Supplier {
  name: string;
  price: number;
  leadTime: string;
  reliability: number; // e.g. 98%
  quality: number; // e.g. 95%
  score: number; // e.g. 94/100
  recommended: boolean;
}

export interface Recommendation {
  supplierName: string;
  decision: 'approved' | 'rejected' | 'pending' | 'none';
  confidenceScore: number;
  factors: { text: string; positive: boolean }[];
  reasoning: string;
  budgetApproved: boolean;
  warehouseReserved: boolean;
  riskStatus: 'low' | 'medium' | 'high';
}
