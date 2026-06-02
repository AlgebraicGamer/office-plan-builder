import { useState } from 'react'
import OrderStep from './components/OrderStep'
import PlanStep from './components/PlanStep'
import ProductsStep from './components/ProductsStep'
import ReceiptStep from './components/ReceiptStep'
import StepIndicator from './components/StepIndicator'

const STEPS = ['Order', 'Plan', 'Products', 'Receipt']

export default function App() {
  const [step, setStep] = useState(0)
  const [order, setOrder] = useState(null) // Card 1
  const [plan, setPlan] = useState(null) // { room_map (Card 2), shopping_list (Card 3) }
  const [foundProducts, setFoundProducts] = useState(null) // Card 4
  const [receipt, setReceipt] = useState(null) // Card 5
  const [totalSpent, setTotalSpent] = useState(0) // running total this user has spent

  function reset() {
    setStep(0)
    setOrder(null)
    setPlan(null)
    setFoundProducts(null)
    setReceipt(null)
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 to-blue-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 shadow-sm">
        <div className="max-w-5xl mx-auto px-6 py-4 flex items-center gap-3">
          <span className="text-3xl">🪑</span>
          <div>
            <h1 className="text-xl font-bold text-gray-900">Office Plan Builder</h1>
            <p className="text-sm text-gray-500">Type your office size, get a plan, products, and a receipt.</p>
          </div>
        </div>
      </header>

      {/* Step indicator */}
      <div className="max-w-5xl mx-auto px-6 pt-8 pb-2">
        <StepIndicator steps={STEPS} current={step} />
      </div>

      {/* Step content */}
      <main className="max-w-5xl mx-auto px-6 py-6">
        {step === 0 && (
          <OrderStep
            onComplete={({ order, plan }) => {
              setOrder(order)
              setPlan(plan)
              setStep(1)
            }}
          />
        )}
        {step === 1 && plan && (
          <PlanStep
            order={order}
            plan={plan}
            onComplete={(products) => {
              setFoundProducts(products)
              setStep(2)
            }}
            onBack={() => setStep(0)}
          />
        )}
        {step === 2 && foundProducts && (
          <ProductsStep
            order={order}
            shoppingList={plan.shopping_list}
            foundProducts={foundProducts}
            priorTotal={totalSpent}
            onComplete={(rcpt) => {
              setReceipt(rcpt)
              setTotalSpent(rcpt.total_spent)
              setStep(3)
            }}
            onBack={() => setStep(1)}
          />
        )}
        {step === 3 && receipt && <ReceiptStep receipt={receipt} onReset={reset} />}
      </main>
    </div>
  )
}
