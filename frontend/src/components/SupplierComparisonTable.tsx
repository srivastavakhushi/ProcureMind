import React from 'react';
import { useProcurement } from '../context/ProcurementContext';
import { Star, Truck, ShieldCheck } from 'lucide-react';

export const SupplierComparisonTable: React.FC = () => {
  const { suppliers } = useProcurement();

  return (
    <div className="glass-panel rounded-2xl p-6 shadow-xl border border-white/10 relative overflow-hidden">
      <div className="flex items-center justify-between pb-4 mb-4 border-b border-white/5">
        <div className="flex items-center space-x-2">
          <ShieldCheck className="w-5 h-5 text-indigo-400" />
          <h2 className="text-sm font-bold tracking-wider uppercase text-white m-0">
            Supplier Multi-Factor Evaluation Matrix
          </h2>
        </div>
        <div className="text-[10px] font-mono text-slate-500 uppercase">
          Ad-hoc Market Analysis
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left font-mono text-xs border-collapse">
          <thead>
            <tr className="border-b border-white/10 text-slate-400 uppercase tracking-wider text-[10px] font-bold">
              <th className="py-3.5 px-4">Supplier</th>
              <th className="py-3.5 px-4 text-right">Unit Price</th>
              <th className="py-3.5 px-4">Lead Time</th>
              <th className="py-3.5 px-4 text-right">Reliability Rating</th>
              <th className="py-3.5 px-4 text-right">Quality Score</th>
              <th className="py-3.5 px-4 text-right">Overall ADK Index</th>
              <th className="py-3.5 px-4 text-center">Status Recommendation</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {suppliers.map((supplier) => {
              const isRec = supplier.recommended;
              return (
                <tr 
                  key={supplier.name}
                  className={`transition-all duration-300 ${
                    isRec 
                      ? 'bg-emerald-500/10 border-y border-emerald-500/30 text-slate-100 glow-green' 
                      : 'hover:bg-white/[0.02] text-slate-300'
                  }`}
                >
                  {/* Name */}
                  <td className="py-4 px-4 font-bold">
                    <span className="flex items-center space-x-2">
                      {isRec && <Star className="w-3.5 h-3.5 text-emerald-400 fill-emerald-400 animate-spin-slow" />}
                      <span>{supplier.name}</span>
                    </span>
                  </td>

                  {/* Price */}
                  <td className="py-4 px-4 text-right font-bold text-slate-100">
                    ${supplier.price.toLocaleString()}
                  </td>

                  {/* Lead Time */}
                  <td className="py-4 px-4">
                    <span className="flex items-center space-x-1.5">
                      <Truck className="w-3.5 h-3.5 text-slate-500" />
                      <span>{supplier.leadTime}</span>
                    </span>
                  </td>

                  {/* Reliability */}
                  <td className="py-4 px-4 text-right">
                    <div className="inline-flex items-center space-x-1">
                      <div className="w-12 bg-slate-900 h-1 rounded overflow-hidden">
                        <div 
                          className="bg-purple-500 h-1 rounded" 
                          style={{ width: `${supplier.reliability}%` }}
                        />
                      </div>
                      <span className="font-bold text-purple-400">{supplier.reliability}%</span>
                    </div>
                  </td>

                  {/* Quality */}
                  <td className="py-4 px-4 text-right">
                    <div className="inline-flex items-center space-x-1">
                      <div className="w-12 bg-slate-900 h-1 rounded overflow-hidden">
                        <div 
                          className="bg-indigo-500 h-1 rounded" 
                          style={{ width: `${supplier.quality}%` }}
                        />
                      </div>
                      <span className="font-bold text-indigo-400">{supplier.quality}%</span>
                    </div>
                  </td>

                  {/* Overall Score */}
                  <td className="py-4 px-4 text-right">
                    <span className={`font-extrabold text-sm ${isRec ? 'text-emerald-400' : 'text-slate-400'}`}>
                      {supplier.score}/100
                    </span>
                  </td>

                  {/* Recommendation status */}
                  <td className="py-4 px-4 text-center">
                    {isRec ? (
                      <span className="inline-block px-3 py-1 text-[9px] uppercase tracking-wider bg-emerald-500 text-slate-950 font-extrabold rounded-full font-sans shadow-lg shadow-emerald-500/20">
                        Primary Recommend
                      </span>
                    ) : (
                      <span className="inline-block px-2.5 py-1 text-[9px] uppercase tracking-wider bg-slate-900 border border-slate-800 text-slate-500 font-bold rounded-full">
                        Alternative
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
