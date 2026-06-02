import { useState } from 'react'
import { ChevronLeft, ChevronRight, Loader2, AlertCircle, Map, ListChecks } from 'lucide-react'
import { findProducts } from '../utils/api'

// A small palette so each kind of item draws in a consistent colour.
const ITEM_COLORS = {
  desk: '#bfdbfe',
  office_chair: '#ddd6fe',
  monitor: '#bbf7d0',
  meeting_table: '#fecaca',
  whiteboard: '#fef08a',
  coffee_machine: '#fed7aa',
  storage_cabinet: '#c7d2fe',
  reception_desk: '#f5d0fe',
  lounge_sofa: '#fda4af',
  plant: '#86efac',
}

export default function PlanStep({ order, plan, onComplete, onBack }) {
  const { room_map, shopping_list } = plan
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function handleFindProducts() {
    setLoading(true)
    setError(null)
    try {
      const products = await findProducts(shopping_list, order.priority, order.budget)
      onComplete(products)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Finding products failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Card 2 — The Room Map */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6">
        <div className="flex items-center gap-2 mb-4">
          <Map size={20} className="text-brand-600" />
          <h2 className="text-lg font-bold text-gray-900">Room Map</h2>
          <span className="text-sm text-gray-400">
            {room_map.room_width} ft × {room_map.room_length} ft
          </span>
        </div>
        <RoomMapDrawing roomMap={room_map} />
        <Legend placedItems={room_map.placed_items} />
      </div>

      {/* Card 3 — The Shopping List */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6">
        <div className="flex items-center gap-2 mb-4">
          <ListChecks size={20} className="text-brand-600" />
          <h2 className="text-lg font-bold text-gray-900">Shopping List</h2>
        </div>
        <div className="divide-y divide-gray-100">
          {shopping_list.items.map((entry) => (
            <div key={entry.item} className="flex items-center justify-between py-2">
              <span className="font-medium text-gray-800">{prettyName(entry.item)}</span>
              <span className="text-gray-500">× {entry.quantity}</span>
            </div>
          ))}
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 text-red-600 bg-red-50 border border-red-200 rounded-lg p-3">
          <AlertCircle size={18} className="mt-0.5 flex-shrink-0" />
          <p className="text-sm">{error}</p>
        </div>
      )}

      {/* Navigation */}
      <div className="flex justify-between">
        <button
          onClick={onBack}
          className="flex items-center gap-2 px-6 py-3 rounded-xl border border-gray-300 text-gray-700 hover:bg-gray-50 font-medium transition-colors"
        >
          <ChevronLeft size={18} /> Back
        </button>
        <button
          onClick={handleFindProducts}
          disabled={loading}
          className="flex items-center gap-2 px-6 py-3 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:bg-gray-300 text-white font-semibold transition-colors"
        >
          {loading ? (
            <>
              <Loader2 size={18} className="animate-spin" /> Finding products…
            </>
          ) : (
            <>
              Find products <ChevronRight size={18} />
            </>
          )}
        </button>
      </div>
    </div>
  )
}

function RoomMapDrawing({ roomMap }) {
  const { room_width, room_length, placed_items } = roomMap
  // Scale feet → pixels so the longer side fits a comfortable canvas.
  const maxPx = 520
  const scale = maxPx / Math.max(room_width, room_length)
  const w = room_width * scale
  const h = room_length * scale

  return (
    <div className="overflow-auto">
      <svg width={w} height={h} className="border border-gray-300 rounded-lg bg-slate-50 mx-auto block">
        {placed_items.map((p, i) => (
          <g key={i}>
            <rect
              x={p.x * scale}
              y={p.y * scale}
              width={p.width * scale}
              height={p.depth * scale}
              fill={ITEM_COLORS[p.item] || '#e5e7eb'}
              stroke="#475569"
              strokeWidth="1"
              rx="2"
            />
            {p.width * scale > 34 && p.depth * scale > 12 && (
              <text
                x={(p.x + p.width / 2) * scale}
                y={(p.y + p.depth / 2) * scale}
                textAnchor="middle"
                dominantBaseline="middle"
                fontSize="9"
                fill="#334155"
              >
                {p.item.replace('_', ' ')}
              </text>
            )}
          </g>
        ))}
      </svg>
    </div>
  )
}

function Legend({ placedItems }) {
  const kinds = [...new Set(placedItems.map((p) => p.item))]
  return (
    <div className="flex flex-wrap gap-3 mt-4">
      {kinds.map((k) => (
        <div key={k} className="flex items-center gap-1.5 text-xs text-gray-600">
          <span
            className="inline-block w-3 h-3 rounded-sm border border-gray-400"
            style={{ backgroundColor: ITEM_COLORS[k] || '#e5e7eb' }}
          />
          {prettyName(k)}
        </div>
      ))}
    </div>
  )
}

function prettyName(item) {
  return item.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}
