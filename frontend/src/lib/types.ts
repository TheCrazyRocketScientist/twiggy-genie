// Shapes of the API responses (mirrors app/commerce_types.py, app/schemas.py and groups.view).

export interface Meta {
  diets: string[]
  allergens: string[]
  cities: Record<string, string[]>
}

export interface Me {
  id: string
  email: string | null
  name: string | null
  diet: string
  allergens: string[]
  city: string
  budget: number | null
}

export interface Dish {
  id: string
  name: string
  veg_type: string
  spice_level: number
  allergens: string[]
  price: number
  rating: number
  eta_minutes: number
  available: boolean
  blocked_reason?: string | null
}

export interface RestaurantMatch {
  id: string
  name: string
  cuisine: string
  rating: number
  distance_km: number
  fastest_eta_minutes: number
  top_dishes: Dish[]
}

export interface CartLine {
  dish_id: string
  name: string
  unit_price: number
  quantity: number
  line_total: number
  veg_type: string
}

export interface Address {
  label: string
  address_text: string
}

export interface Cart {
  restaurant_name: string | null
  items: CartLine[]
  total: number
  eta_minutes: number | null
  delivery_address: Address
  warnings: string[]
}

export interface Preview {
  confirmation_id: string
  restaurant_name: string
  items: CartLine[]
  total: number
  eta_minutes: number
  delivery_address: string
  requires_high_value_ack: boolean
  warnings: string[]
}

export interface Order {
  order_id: string
  status: string
  restaurant_name: string
  items: CartLine[]
  total: number
  eta_minutes: number
  delivery_address: string
  cancellable: boolean
}

export interface GroupItem {
  member: string
  mine: boolean
  dish_id: string
  name: string
  quantity: number
  line_total: number
}

export interface Group {
  code: string
  status: string
  order_id: string | null
  is_host: boolean
  host: string
  restaurant: { id: string; name: string }
  items: GroupItem[]
  menu: { dish_id: string; name: string; price: number; veg_type: string; blocked: string | null }[]
  split: { name: string; amount: number; mine: boolean; host: boolean }[]
  order: Order | null
}

// One chat message as the UI draws it: text and tool calls in the order they happened.
export type ToolPart = {
  kind: 'tool'
  id: string
  name: string
  args: string
  status: 'run' | 'ok' | 'bad'
  result?: any // eslint-disable-line @typescript-eslint/no-explicit-any
}
export type Part = { kind: 'text'; text: string } | ToolPart

export interface Msg {
  id: string
  role: 'user' | 'assistant'
  parts: Part[]
  meta?: string
}
