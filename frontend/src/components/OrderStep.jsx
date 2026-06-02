import { useState, useRef } from 'react'
import { Upload, Image, Loader2, AlertCircle } from 'lucide-react'
import { uploadBlueprint, buildPlan } from '../utils/api'

const PRIORITIES = [
  { value: 'price', label: 'Price', hint: 'cheapest options' },
  { value: 'speed', label: 'Speed', hint: 'fastest to arrive' },
  { value: 'quality', label: 'Quality', hint: 'highest rated' },
]

export default function OrderStep({ onComplete }) {
  // Card 1 — The Order
  const [roomWidth, setRoomWidth] = useState('')
  const [roomLength, setRoomLength] = useState('')
  const [blueprintImage, setBlueprintImage] = useState('') // link, or empty
  const [blueprintName, setBlueprintName] = useState('')
  const [peopleCount, setPeopleCount] = useState('')
  const [wishes, setWishes] = useState('')
  const [budget, setBudget] = useState('')
  const [priority, setPriority] = useState('quality')

  const [uploading, setUploading] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const blueprintRef = useRef()

  async function handleBlueprint(file) {
    if (!file) return
    setUploading(true)
    setError(null)
    try {
      const link = await uploadBlueprint(file)
      setBlueprintImage(link)
      setBlueprintName(file.name)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!roomWidth || !roomLength || !peopleCount) return
    setLoading(true)
    setError(null)

    const order = {
      room_width: parseFloat(roomWidth),
      room_length: parseFloat(roomLength),
      blueprint_image: blueprintImage || null,
      people_count: parseInt(peopleCount, 10),
      wishes,
      budget: budget ? parseFloat(budget) : null,
      priority,
    }

    try {
      const plan = await buildPlan(order)
      onComplete({ order, plan })
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Planning failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="max-w-2xl mx-auto">
      <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-8">
        <div className="mb-6">
          <h2 className="text-2xl font-bold text-gray-900">Tell us about your office</h2>
          <p className="text-gray-500 mt-1">
            Enter the room size and what you want — the brain will arrange the furniture and draw a plan.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Room size */}
          <div className="grid grid-cols-2 gap-4">
            <Field label="Room width (feet)" required>
              <input
                type="number" min="1" step="0.5" value={roomWidth}
                onChange={(e) => setRoomWidth(e.target.value)} placeholder="e.g. 30"
                className="input"
              />
            </Field>
            <Field label="Room length (feet)" required>
              <input
                type="number" min="1" step="0.5" value={roomLength}
                onChange={(e) => setRoomLength(e.target.value)} placeholder="e.g. 40"
                className="input"
              />
            </Field>
          </div>

          {/* Blueprint (optional) */}
          <Field label="Blueprint" optional>
            <div
              className={`border-2 border-dashed rounded-xl p-5 text-center cursor-pointer transition-colors
                ${blueprintImage ? 'border-brand-500 bg-brand-50' : 'border-gray-300 hover:border-brand-400 hover:bg-gray-50'}`}
              onClick={() => blueprintRef.current?.click()}
            >
              {uploading ? (
                <div className="flex items-center justify-center gap-2 text-gray-500">
                  <Loader2 size={18} className="animate-spin" /> Uploading…
                </div>
              ) : blueprintImage ? (
                <div className="flex items-center justify-center gap-3 text-brand-700">
                  <Image size={20} />
                  <span className="font-medium">{blueprintName}</span>
                  <button
                    type="button" className="text-red-400 hover:text-red-600 text-xs underline"
                    onClick={(e) => { e.stopPropagation(); setBlueprintImage(''); setBlueprintName('') }}
                  >
                    Remove
                  </button>
                </div>
              ) : (
                <>
                  <Upload size={28} className="mx-auto text-gray-400 mb-1" />
                  <p className="text-gray-600 text-sm">Click to upload a blueprint (or skip and just type the size)</p>
                </>
              )}
            </div>
            <input
              ref={blueprintRef} type="file" accept="image/*,.pdf" className="hidden"
              onChange={(e) => handleBlueprint(e.target.files[0])}
            />
          </Field>

          {/* People */}
          <Field label="How many people will work there?" required>
            <input
              type="number" min="1" step="1" value={peopleCount}
              onChange={(e) => setPeopleCount(e.target.value)} placeholder="e.g. 12"
              className="input"
            />
          </Field>

          {/* Wishes */}
          <Field label="What do you want?">
            <textarea
              rows={2} value={wishes} onChange={(e) => setWishes(e.target.value)}
              placeholder="e.g. open layout, two meeting areas, a coffee corner"
              className="input resize-none"
            />
          </Field>

          {/* Budget */}
          <Field label="Budget (USD)" optional>
            <input
              type="number" min="0" step="100" value={budget}
              onChange={(e) => setBudget(e.target.value)} placeholder="e.g. 20000"
              className="input"
            />
          </Field>

          {/* Priority */}
          <Field label="What matters most?">
            <div className="grid grid-cols-3 gap-3">
              {PRIORITIES.map((p) => (
                <button
                  key={p.value} type="button" onClick={() => setPriority(p.value)}
                  className={`rounded-xl border px-3 py-3 text-center transition-colors
                    ${priority === p.value
                      ? 'border-brand-600 bg-brand-50 text-brand-700'
                      : 'border-gray-300 text-gray-600 hover:bg-gray-50'}`}
                >
                  <div className="font-semibold capitalize">{p.label}</div>
                  <div className="text-xs text-gray-400">{p.hint}</div>
                </button>
              ))}
            </div>
          </Field>

          {error && (
            <div className="flex items-start gap-2 text-red-600 bg-red-50 border border-red-200 rounded-lg p-3">
              <AlertCircle size={18} className="mt-0.5 flex-shrink-0" />
              <p className="text-sm">{error}</p>
            </div>
          )}

          <button
            type="submit"
            disabled={!roomWidth || !roomLength || !peopleCount || loading}
            className="w-full bg-brand-600 hover:bg-brand-700 disabled:bg-gray-300 disabled:cursor-not-allowed
              text-white font-semibold py-3 px-6 rounded-xl transition-colors flex items-center justify-center gap-2"
          >
            {loading ? (
              <>
                <Loader2 size={20} className="animate-spin" />
                Building your plan…
              </>
            ) : (
              'Build my plan'
            )}
          </button>
        </form>
      </div>
    </div>
  )
}

function Field({ label, required, optional, children }) {
  return (
    <div>
      <label className="block text-sm font-semibold text-gray-700 mb-2">
        {label}
        {required && <span className="text-red-500"> *</span>}
        {optional && <span className="text-gray-400 text-xs font-normal"> (optional)</span>}
      </label>
      {children}
    </div>
  )
}
