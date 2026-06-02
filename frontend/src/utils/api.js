import axios from 'axios'

const api = axios.create({ baseURL: '/api' })

// Upload a blueprint picture, get back its link for Card 1's blueprint_image.
export async function uploadBlueprint(file) {
  const formData = new FormData()
  formData.append('blueprint', file)
  const { data } = await api.post('/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data.blueprint_image
}

// The brain: send Card 1 (The Order), receive Card 2 (Room Map) + Card 3 (Shopping List).
export async function buildPlan(order) {
  const { data } = await api.post('/plan', order)
  return data // { room_map, shopping_list }
}

// Tavily: send Card 3 (Shopping List), receive Card 4 (Found Products).
export async function findProducts(shoppingList, priority, budget) {
  const { data } = await api.post('/products', {
    shopping_list: shoppingList,
    priority,
    budget,
  })
  return data // { products }
}

// x402: charge for the plan, receive Card 5 (The Receipt).
export async function checkout(priorTotal) {
  const { data } = await api.post('/checkout', { prior_total: priorTotal })
  return data // { fee_charged, confirmation_code, total_spent }
}
