const list = document.querySelector('#products');
const message = document.querySelector('#message');

async function loadProducts() {
  list.innerHTML = '<p class="muted">Cargando catálogo…</p>';
  try {
    const response = await fetch('/api/products');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const products = await response.json();
    list.replaceChildren();
    if (!products.length) {
      list.innerHTML = '<p class="muted">Aún no hay productos. Agrega el primero.</p>';
      return;
    }
    for (const product of products) {
      const card = document.createElement('article');
      card.className = 'product';
      const title = document.createElement('h3'); title.textContent = product.name;
      const detail = document.createElement('p'); detail.className = 'muted'; detail.textContent = product.description || 'Producto Andes Market';
      const price = document.createElement('p'); price.className = 'price'; price.textContent = `S/ ${Number(product.price).toFixed(2)}`;
      card.append(title, detail, price); list.append(card);
    }
  } catch (error) {
    list.innerHTML = '<p class="error">No se pudo cargar el catálogo. Intenta actualizar.</p>';
  }
}

document.querySelector('#refresh').addEventListener('click', loadProducts);
document.querySelector('#product-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  message.textContent = 'Guardando…'; message.className = '';
  const form = new FormData(event.currentTarget);
  try {
    const response = await fetch('/api/products', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: form.get('name'), description: form.get('description'), price: Number(form.get('price')) })
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    event.currentTarget.reset(); message.textContent = 'Producto guardado.'; await loadProducts();
  } catch (error) { message.textContent = 'No se pudo guardar. Verifica la conexión e inténtalo otra vez.'; message.className = 'error'; }
});

loadProducts();
