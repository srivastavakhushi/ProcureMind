import { ProcurementProvider } from './context/ProcurementContext';
import { Navbar } from './components/Navbar';
import { PurchaseRequestForm } from './components/PurchaseRequestForm';
import { MissionCard } from './components/MissionCard';
import { AgentNetwork } from './components/AgentNetwork';
import { RecommendationCard } from './components/RecommendationCard';
import { ExecutionTimeline } from './components/ExecutionTimeline';
import { SupplierComparisonTable } from './components/SupplierComparisonTable';
import { SimulationButton } from './components/SimulationButton';
import { NotificationToast } from './components/NotificationToast';

function AppContent() {
  return (
    <div className="min-h-screen bg-[#030712] text-slate-100 flex flex-col">
      {/* Top Navigation */}
      <Navbar />

      {/* Main Container */}
      <main className="flex-1 max-w-7xl mx-auto w-full px-6 py-6 space-y-6">
        
        {/* Top Operations Panel Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
          
          {/* Left Panel: Purchase Request Form */}
          <div className="lg:col-span-3">
            <PurchaseRequestForm />
          </div>

          {/* Center Panel: Mission Info & Orchestration Network */}
          <div className="lg:col-span-6 flex flex-col space-y-6">
            <MissionCard />
            <div className="flex-1 flex flex-col">
              <AgentNetwork />
            </div>
          </div>

          {/* Right Panel: Final Recommendation Output */}
          <div className="lg:col-span-3">
            <RecommendationCard />
          </div>
          
        </div>

        {/* Bottom Section: Exceptions Simulation Console */}
        <div className="w-full">
          <SimulationButton />
        </div>

        {/* Bottom Section Tables & Consoles */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Execution Timeline (Left bottom) */}
          <div className="lg:col-span-5">
            <ExecutionTimeline />
          </div>

          {/* Supplier Comparison Table (Right bottom) */}
          <div className="lg:col-span-7">
            <SupplierComparisonTable />
          </div>
        </div>

      </main>

      {/* Notifications Portal */}
      <NotificationToast />

      {/* Footer Branding */}
      <footer className="border-t border-white/5 bg-black/20 py-4 text-center text-[10px] font-mono text-slate-500 uppercase tracking-widest">
        ProcureMind v1.0.0 • Powered by Google ADK Framework
      </footer>
    </div>
  );
}

function App() {
  return (
    <ProcurementProvider>
      <AppContent />
    </ProcurementProvider>
  );
}

export default App;
