import React from 'react';
import { useProcurement } from '../context/ProcurementContext';
import { motion, AnimatePresence } from 'framer-motion';
import { X, CheckCircle, AlertTriangle, Info, AlertCircle } from 'lucide-react';

export const NotificationToast: React.FC = () => {
  const { toasts, removeToast } = useProcurement();

  const icons = {
    info: <Info className="w-4 h-4 text-indigo-400" />,
    success: <CheckCircle className="w-4 h-4 text-emerald-400" />,
    warning: <AlertTriangle className="w-4 h-4 text-amber-400" />,
    error: <AlertCircle className="w-4 h-4 text-red-400" />,
  };

  const borderColors = {
    info: 'border-indigo-500/20 bg-indigo-950/80',
    success: 'border-emerald-500/20 bg-emerald-950/80',
    warning: 'border-amber-500/20 bg-amber-950/80',
    error: 'border-red-500/20 bg-red-950/80',
  };

  return (
    <div className="fixed bottom-6 right-6 z-[100] flex flex-col space-y-2 max-w-sm w-full pointer-events-none">
      <AnimatePresence>
        {toasts.map((toast) => (
          <motion.div
            key={toast.id}
            layout
            initial={{ opacity: 0, y: 50, scale: 0.9 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, scale: 0.8, transition: { duration: 0.15 } }}
            className={`pointer-events-auto flex items-center justify-between p-3.5 rounded-xl border backdrop-blur-md shadow-2xl ${borderColors[toast.type]} relative overflow-hidden`}
          >
            <div className="flex items-center space-x-3">
              {icons[toast.type]}
              <span className="text-xs font-mono text-slate-100 font-bold">
                {toast.message}
              </span>
            </div>
            <button
              onClick={() => removeToast(toast.id)}
              className="p-1 rounded-md text-slate-500 hover:text-white transition-colors"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
};
