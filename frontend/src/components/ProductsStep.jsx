import { useState, useMemo } from 'react'
import { ChevronLeft, Loader2, AlertCircle, Star, Truck, Store, ExternalLink, CreditCard } from 'lucide-react'
import { checkout } from '../utils/api'

export default function ProductsStep({ order, shoppingList, foundProducts, priorTotal, onComplete, onBack }) {
  // Group the flat product list (Card 4) by the shopping-list item it's for.
  const groups = useMemo(() => groupByItem(foundProducts.products), [foundProducts])

  // How many of each item to buy, from the Shopping List (Card 3). Defaults to 1.
  const quantityFor = useMemo(() => {
    const byItem = {}
    for (const entry of shoppingList?.items ?? []) byItem[entry.item] = entry.quantity
    return (item) => byItem[item] ?? 1
  }, [shoppingList])

  // Pre-select the first (best-ranked) option for each item.
  const [chosen, setChosen] = useState(() => {
    const initial = {}
    for (const [item, options] of Object.entries(groups)) initial[item] = 0
    return initial
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  // Grand total = chosen unit price × quantity, summed across every item.
  const chosenTotal = Object.entries(groups).reduce(
    (sum, [item, options]) => sum + (options[chosen[item]]?.price || 0) * quantityFor(item),
    0
  )

  async function handleCheckout() {
    setLoading(true)
    setError(null)
    try {
      const receipt = await checkout(priorTotal)
      onComplete(receipt)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Payment failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-1">
          <h2 className="text-lg font-bold text-gray-900">Found Products</h2>
          <span className="text-xs text-gray-400 capitalize">leaning toward {order.priority}</span>
        </div>
        <p className="text-sm text-gray-500 mb-4">Pick one option for each item on your shopping list.</p>

        <div className="space-y-6">
          {Object.entries(groups).map(([item, options]) => {
            const qty = quantityFor(item)
            return (
            <div key={item}>
              <h3 className="font-semibold text-gray-800 mb-2">
                {prettyName(item)} <span className="text-gray-400 font-normal">× {qty}</span>
              </h3>
              <div className="grid gap-2">
                {options.map((opt, idx) => (
                  <label
                    key={idx}
                    className={`flex items-start gap-3 border rounded-xl p-3 cursor-pointer transition-colors
                      ${chosen[item] === idx ? 'border-brand-500 bg-brand-50' : 'border-gray-200 hover:bg-gray-50'}`}
                  >
                    <input
                      type="radio"
                      name={item}
                      checked={chosen[item] === idx}
                      onChange={() => setChosen({ ...chosen, [item]: idx })}
                      className="mt-1"
                    />
                    <div className="flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-gray-900">{opt.name}</span>
                        <div className="text-right">
                          <div className="font-bold text-gray-900">${(opt.price * qty).toLocaleString()}</div>
                          {qty > 1 && (
                            <div className="text-xs text-gray-400">${opt.price.toLocaleString()} × {qty}</div>
                          )}
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-3 text-xs text-gray-500 mt-1">
                        <span className="flex items-center gap-1"><Store size={13} /> {opt.store}</span>
                        {opt.rating != null && (
                          <span className="flex items-center gap-1"><Star size={13} className="text-yellow-500" /> {opt.rating}</span>
                        )}
                        {opt.ships_in_days != null && (
                          <span className="flex items-center gap-1"><Truck size={13} /> ships in {opt.ships_in_days} days</span>
                        )}
                        {opt.link && (
                          <a
                            href={opt.link} target="_blank" rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="flex items-center gap-1 text-brand-600 hover:underline"
                          >
                            <ExternalLink size={13} /> view
                          </a>
                        )}
                      </div>
                    </div>
                  </label>
                ))}
              </div>
            </div>
            )
          })}
        </div>

        <div className="flex justify-between items-center mt-6 pt-4 border-t border-gray-100">
          <span className="text-gray-500">Estimated furniture total</span>
          <span className="text-xl font-bold text-gray-900">${chosenTotal.toLocaleString()}</span>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 text-red-600 bg-red-50 border border-red-200 rounded-lg p-3">
          <AlertCircle size={18} className="mt-0.5 flex-shrink-0" />
          <p className="text-sm">{error}</p>
        </div>
      )}

      <div className="flex justify-between">
        <button
          onClick={onBack}
          className="flex items-center gap-2 px-6 py-3 rounded-xl border border-gray-300 text-gray-700 hover:bg-gray-50 font-medium transition-colors"
        >
          <ChevronLeft size={18} /> Back
        </button>
        <button
          onClick={handleCheckout}
          disabled={loading}
          className="flex items-center gap-2 px-6 py-3 rounded-xl bg-green-600 hover:bg-green-700 disabled:bg-gray-300 text-white font-semibold transition-colors"
        >
          {loading ? (
            <>
              <Loader2 size={18} className="animate-spin" /> Charging…
            </>
          ) : (
            <>
              <CreditCard size={18} /> Pay for plan
            </>
          )}
        </button>
      </div>
    </div>
  )
}

function groupByItem(products) {
  const groups = {}
  for (const p of products) {
    if (!groups[p.item]) groups[p.item] = []
    groups[p.item].push(p)
  }
  return groups
}

function prettyName(item) {
  return item.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}
