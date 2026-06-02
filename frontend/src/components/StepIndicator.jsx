export default function StepIndicator({ steps, current }) {
  return (
    <div className="flex items-center gap-0">
      {steps.map((label, i) => (
        <div key={i} className="flex items-center flex-1 last:flex-none">
          <div className="flex flex-col items-center">
            <div
              className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-semibold border-2 transition-all
                ${i < current ? 'bg-brand-600 border-brand-600 text-white' : ''}
                ${i === current ? 'bg-white border-brand-600 text-brand-600' : ''}
                ${i > current ? 'bg-white border-gray-300 text-gray-400' : ''}
              `}
            >
              {i < current ? '✓' : i + 1}
            </div>
            <span
              className={`mt-1 text-xs font-medium whitespace-nowrap
                ${i === current ? 'text-brand-600' : i < current ? 'text-brand-600' : 'text-gray-400'}
              `}
            >
              {label}
            </span>
          </div>
          {i < steps.length - 1 && (
            <div
              className={`flex-1 h-0.5 mx-2 mb-5 transition-all
                ${i < current ? 'bg-brand-600' : 'bg-gray-200'}
              `}
            />
          )}
        </div>
      ))}
    </div>
  )
}
