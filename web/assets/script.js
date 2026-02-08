// Check user role and show/hide upload button
function checkUserRole() {
  const user = JSON.parse(localStorage.getItem('user') || '{}');
  if (user.role === 'admin') {
    document.getElementById('uploadBtn').style.display = 'block';
  } else {
    document.getElementById('uploadBtn').style.display = 'none';
  }
}

// Logout function
function logout() {
  localStorage.clear();
  window.location.href = 'login.html';
}

async function search(){
  const q = document.getElementById('q').value;
  const cat = document.getElementById('cat').value;

  const res = await eel.list_recipes(q, {category: cat}, 200)();

  if(res.ok){
    const grid = document.getElementById('grid');
    if(!res.recipes || res.recipes.length===0){
      document.getElementById('empty').style.display='block';
      grid.innerHTML='';
      return;
    }
    document.getElementById('empty').style.display='none';

    // Render cards without images first
    const cardsHtml = res.recipes.map(r=>`
      <div class="card" data-id="${r.id}">
        <div class="image-placeholder" style="height:160px;width:100%;background:#f3f4f6;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#9ca3af;">Loading...</div>
        <h3 class="font-semibold mt-2">${r.title}</h3>
        <div class="small">${r.short_description||''}</div>
        <div class="mt-2"><a class="btn" href="detail.html?id=${r.id}">Lihat</a></div>
      </div>
    `).join('');
    grid.innerHTML = cardsHtml;

    // Load images asynchronously
    for(const r of res.recipes){
      if(r.image_path){
        try{
          const imgres = await eel.get_image_data(r.image_path)();
          if(imgres.ok){
            const card = grid.querySelector(`[data-id="${r.id}"] .image-placeholder`);
            if(card){
              card.outerHTML = `<img src="${imgres.b64}" style="height:160px;width:100%;object-fit:cover;border-radius:8px">`;
            }
          }
        } catch(e){
          console.error('Error loading image for recipe', r.id, e);
        }
      } else {
        const card = grid.querySelector(`[data-id="${r.id}"] .image-placeholder`);
        if(card){
          card.style.display = 'none';
        }
      }
    }
  }
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', function() {
  checkUserRole();
  search(); // load awal
});

