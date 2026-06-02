import { CheckCircle, RefreshCw } from 'lucide-react'

export default function ReceiptStep({ receipt, onReset }) {
  // Card 5 — The Receipt
  return (
    <div className="max-w-xl mx-auto">
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-8 text-center">
        <div className="flex justify-center mb-4">
          <div className="bg-green-100 rounded-full p-4">
            <CheckCircle size={48} className="text-green-600" />
          </div>
        </div>

        <h2 className="text-2xl font-bold text-gray-900 mb-2">Payment Confirmed</h2>
        <p className="text-gray-500 mb-6">Your plan is ready. Here's your receipt.</p>

        <div className="bg-gray-50 rounded-xl p-4 mb-6 text-left space-y-2">
          <div className="flex justify-between text-sm">
            <span className="text-gray-500">Fee charged</span>
            <span className="font-bold text-gray-900">${receipt.fee_charged.toLocaleString()}</span>
          </div>
          <div className="flex justify-between text-sm">
            <span className="text-gray-500">Confirmation code</span>
            <span className="font-mono font-bold text-gray-900">{receipt.confirmation_code}</span>
          </div>
          <div className="flex justify-between text-sm">
            <span className="text-gray-500">Total spent</span>
            <span className="font-bold text-gray-900">${receipt.total_spent.toLocaleString()}</span>
          </div>
        </div>

        <button
          onClick={onReset}
          className="flex items-center gap-2 mx-auto px-6 py-3 rounded-xl border border-gray-300 text-gray-700 hover:bg-gray-50 font-medium transition-colors"
        >
          <RefreshCw size={16} />
          Start a new plan
        </button>
      </div>
    </div>
  )
}
