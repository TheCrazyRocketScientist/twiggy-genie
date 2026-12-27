import { useState } from 'react'
import type { Meta } from '../lib/types'
import { inputClass, Label } from './ui'

// Diet, allergens, city and budget: shared by quick demo, sign-up and the profile panel. Plain named inputs,
// read with FormData by profileFrom() below.
export function ProfileFields({ meta, city = true, locality = false, budget = true, defaults }: {
  meta: Meta; city?: boolean; locality?: boolean; budget?: boolean
  defaults?: { diet?: string; allergens?: string[]; budget?: number | null }
}) {
  const [chosenCity, setCity] = useState(Object.keys(meta.cities)[0])
  return (
    <>
      <Label>Diet</Label>
      <select name="diet" defaultValue={defaults?.diet} className={inputClass}>
        {meta.diets.map((d) => <option key={d}>{d}</option>)}
      </select>
      <Label>Allergens</Label>
      <div className="flex flex-wrap gap-1.5">
        {meta.allergens.map((a) => (
          <label key={a} className="cursor-pointer">
            <input type="checkbox" name="allergens" value={a} defaultChecked={defaults?.allergens?.includes(a)} className="peer sr-only" />
            <span className="inline-block rounded-full border border-stone-200 px-2.5 py-1 text-xs text-stone-600 transition
              peer-checked:border-red-300 peer-checked:bg-red-50 peer-checked:text-red-700 peer-focus-visible:ring-2 peer-focus-visible:ring-brand-500/30">
              {a.replace('_', ' ')}
            </span>
          </label>
        ))}
      </div>
      {city && (
        <>
          <Label>City</Label>
          <select name="city" value={chosenCity} onChange={(e) => setCity(e.target.value)} className={inputClass}>
            {Object.keys(meta.cities).map((c) => <option key={c}>{c}</option>)}
          </select>
        </>
      )}
      {locality && (
        <>
          <Label>Locality</Label>
          <select name="locality" className={inputClass}>
            {meta.cities[chosenCity].map((l) => <option key={l}>{l}</option>)}
          </select>
        </>
      )}
      {budget && (
        <>
          <Label>Budget per order (₹, optional)</Label>
          <input name="budget" type="number" min={0} placeholder="e.g. 500" defaultValue={defaults?.budget ?? ''} className={inputClass} />
        </>
      )}
    </>
  )
}

export function profileFrom(form: HTMLFormElement) {
  const fd = new FormData(form)
  const budget = fd.get('budget')
  return {
    diet: fd.get('diet') as string,
    allergens: fd.getAll('allergens') as string[],
    ...(fd.get('city') ? { city: fd.get('city') as string } : {}),
    ...(budget ? { budget: Number(budget) } : {}),
  }
}
