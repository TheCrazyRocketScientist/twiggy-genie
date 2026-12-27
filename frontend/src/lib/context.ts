import { useEffect, useState } from 'react'

// Time of day and weather (from GET /api/context) -> greeting, icon, colours and suggestions for the page.
// Genie's prompt gets the same facts, so the suggestions here match what Genie would recommend.

export interface Context {
  city: string
  part_of_day: 'morning' | 'afternoon' | 'evening' | 'late night'
  weather: { feel: 'hot' | 'warm' | 'mild' | 'cold'; sky: 'raining' | 'cloudy' | 'clear'; temp_c: number } | null
}

const GREETING = { morning: 'Good morning', afternoon: 'Good afternoon', evening: 'Good evening', 'late night': 'Up late?' }

export function greeting(c: Context) {
  return GREETING[c.part_of_day]
}

export function icon(c: Context) {
  const night = c.part_of_day === 'late night' || c.part_of_day === 'evening'
  if (c.weather?.sky === 'raining') return '🌧️'
  if (c.weather?.sky === 'cloudy') return night ? '☁️' : '⛅'
  return night ? '🌙' : c.part_of_day === 'morning' ? '🌅' : '☀️'
}

export function weatherText(c: Context) {
  return c.weather ? `${c.weather.temp_c}°C, ${c.weather.feel} and ${c.weather.sky} in ${c.city}` : c.city
}

// Banner colours: rain is blue-grey, night is indigo, heat is amber, otherwise the brand's warm orange.
export function theme(c: Context) {
  if (c.weather?.sky === 'raining') return 'from-slate-600 to-sky-700 text-white'
  if (c.part_of_day === 'late night') return 'from-indigo-900 to-slate-800 text-white'
  if (c.part_of_day === 'evening') return 'from-orange-500 to-rose-600 text-white'
  if (c.weather?.feel === 'hot') return 'from-amber-400 to-orange-500 text-white'
  return 'from-brand-500 to-amber-500 text-white'
}

const BY_TIME: Record<Context['part_of_day'], [string, string][]> = {
  morning: [['🍳', 'A quick breakfast: dosa, idli or poha'], ['☕', 'Something light with chai under ₹150']],
  afternoon: [['🥗', "What's good for a light lunch?"], ['🍛', 'A filling thali under ₹300']],
  evening: [['🥟', 'Evening snacks under ₹150'], ['🌶️', 'Something spicy under ₹300 that arrives in 30 minutes']],
  'late night': [['🌙', 'Late-night food that arrives fast'], ['🍜', 'Something warm and filling under ₹250']],
}
const BY_WEATHER: Record<string, [string, string]> = {
  raining: ['🌧️', "It's raining: something hot, like soup or pakoras"],
  hot: ['🧊', "It's hot: something light and cooling"],
  cold: ['🍲', "It's chilly: a hot soup or curry"],
}

// Four suggestions: weather first (if notable), then time of day, then the two everyday ones.
export function suggestions(c: Context | null): [string, string][] {
  const out: [string, string][] = []
  const w = c?.weather && (BY_WEATHER[c.weather.sky] || BY_WEATHER[c.weather.feel])
  if (w) out.push(w)
  out.push(...(c ? BY_TIME[c.part_of_day] : [['🌶️', 'Something spicy under ₹300 that arrives in 30 minutes'], ['🥗', "What's good for a light lunch?"]] as [string, string][]))
  out.push(['📦', 'Track my order'], ['🛒', 'Show my cart'])
  return out.slice(0, 4)
}

// The current time in India (all cities in the catalogue are on IST), refreshed every 30 s.

const fmt = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit', hour12: true })
const day = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'long', day: 'numeric', month: 'short' })

export function useIndiaTime() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 30000); return () => clearInterval(t) }, [])
  return { time: fmt.format(now).toUpperCase(), date: day.format(now) }
}
