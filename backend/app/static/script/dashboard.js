document.addEventListener("DOMContentLoaded", () => {
  const sidebar = document.querySelector("[data-dash-sidebar]");
  const overlay = document.querySelector("[data-dash-overlay]");
  const open = () => {
    sidebar?.classList.remove("-translate-x-full");
    overlay?.classList.remove("hidden");
  };
  const close = () => {
    if (window.innerWidth >= 1024) return;
    sidebar?.classList.add("-translate-x-full");
    overlay?.classList.add("hidden");
  };
  document.querySelector("[data-dash-open]")?.addEventListener("click", open);
  document.querySelector("[data-dash-close]")?.addEventListener("click", close);
  overlay?.addEventListener("click", close);

  // Filter status pesanan (frontend only)
  const btns = [...document.querySelectorAll("[data-status-filter] [data-filter]")];
  const rows = [...document.querySelectorAll("[data-order-rows] tr")];
  const empty = document.querySelector("[data-empty]");
  btns.forEach((b) =>
    b.addEventListener("click", () => {
      btns.forEach((x) => {
        const on = x === b;
        x.classList.toggle("bg-maroon", on);
        x.classList.toggle("text-white", on);
        x.classList.toggle("bg-white", !on);
        x.classList.toggle("text-maroon", !on);
      });
      const f = b.dataset.filter;
      let n = 0;
      rows.forEach((r) => {
        const show = f === "Semua" || r.dataset.status === f;
        r.classList.toggle("hidden", !show);
        if (show) n++;
      });
      empty?.classList.toggle("hidden", n > 0);
    }),
  );

  // Product view toggle (grid/list)
  const gridBtn = document.getElementById('view-grid');
  const listBtn = document.getElementById('view-list');
  const gridView = document.getElementById('grid-view');
  const listView = document.getElementById('list-view');

  if (gridBtn && listBtn && gridView && listView) {
    const setView = (view) => {
      const isGrid = view === 'grid';
      gridView.classList.toggle('hidden', !isGrid);
      listView.classList.toggle('hidden', isGrid);
      gridBtn.classList.toggle('bg-maroon', isGrid);
      gridBtn.classList.toggle('text-white', isGrid);
      gridBtn.classList.toggle('bg-white', !isGrid);
      gridBtn.classList.toggle('text-maroon', !isGrid);
      gridBtn.classList.toggle('hover:bg-cream/60', !isGrid);
      listBtn.classList.toggle('bg-maroon', !isGrid);
      listBtn.classList.toggle('text-white', !isGrid);
      listBtn.classList.toggle('bg-white', isGrid);
      listBtn.classList.toggle('text-maroon', isGrid);
      listBtn.classList.toggle('hover:bg-cream/60', isGrid);
      gridBtn.setAttribute('aria-pressed', isGrid ? 'true' : 'false');
      listBtn.setAttribute('aria-pressed', isGrid ? 'false' : 'true');
    };

    let savedView = 'grid';
    try {
      savedView = localStorage.getItem('admin_product_view') || 'grid';
    } catch (e) {
      savedView = 'grid';
    }
    if (savedView !== 'grid' && savedView !== 'list') savedView = 'grid';
    setView(savedView);

    gridBtn.addEventListener('click', () => {
      setView('grid');
      try { localStorage.setItem('admin_product_view', 'grid'); } catch (e) {}
    });
    listBtn.addEventListener('click', () => {
      setView('list');
      try { localStorage.setItem('admin_product_view', 'list'); } catch (e) {}
    });
  }

  // Penjualan 7 hari chart hover/focus tooltip
  const salesTooltip = document.getElementById('sales-tooltip');
  const salesTipDate = document.getElementById('sales-tip-date');
  const salesTipValue = document.getElementById('sales-tip-value');
  const salesTipCount = document.getElementById('sales-tip-count');
  const salesBars = document.querySelectorAll('[data-sales-bar]');

  if (salesTooltip && salesTipDate && salesTipValue && salesTipCount && salesBars.length) {
    const positionTooltip = (x, y) => {
      const margin = 12;
      const rect = salesTooltip.getBoundingClientRect();
      let left = x + margin;
      let top = y - rect.height - margin;
      if (left + rect.width > window.innerWidth - margin) {
        left = x - rect.width - margin;
      }
      if (left < margin) {
        left = margin;
      }
      if (top < margin) {
        top = y + margin;
      }
      if (top + rect.height > window.innerHeight - margin) {
        top = window.innerHeight - rect.height - margin;
      }
      salesTooltip.style.left = `${left}px`;
      salesTooltip.style.top = `${top}px`;
    };

    const showSalesTooltip = (bar, x, y) => {
      const count = bar.dataset.count || '0';
      salesTipDate.textContent = bar.dataset.date || '';
      salesTipValue.textContent = bar.dataset.value || 'Rp 0';
      salesTipCount.textContent = `${count} pesanan`;
      salesTooltip.classList.remove('opacity-0');
      salesTooltip.classList.add('opacity-100');
      positionTooltip(x, y);
    };

    const hideSalesTooltip = () => {
      salesTooltip.classList.remove('opacity-100');
      salesTooltip.classList.add('opacity-0');
    };

    salesBars.forEach((bar) => {
      bar.addEventListener('mouseenter', (e) => showSalesTooltip(bar, e.clientX, e.clientY));
      bar.addEventListener('mousemove', (e) => positionTooltip(e.clientX, e.clientY));
      bar.addEventListener('mouseleave', hideSalesTooltip);
      bar.addEventListener('focus', () => {
        const rect = bar.getBoundingClientRect();
        showSalesTooltip(bar, rect.left + rect.width / 2, rect.top);
      });
      bar.addEventListener('blur', hideSalesTooltip);
    });
  }

  // Reusable drag-and-drop image upload zones
  const DROPZONE_ALLOWED_TYPES = ['image/png', 'image/jpeg', 'image/webp'];
  const DROPZONE_MAX_BYTES = 20 * 1024 * 1024;

  document.querySelectorAll('[data-dropzone]').forEach((zone) => {
    const area = zone.querySelector('[data-dropzone-area]');
    const input = zone.querySelector('[data-dropzone-input]');
    const preview = zone.querySelector('[data-dropzone-preview]');
    const filenameEl = zone.querySelector('[data-dropzone-filename]');
    if (!area || !input) return;

    const setFilename = (text, colorClass) => {
      if (!filenameEl) return;
      filenameEl.textContent = text;
      filenameEl.classList.remove('text-ink/60', 'text-maroon', 'text-red-600');
      filenameEl.classList.add(colorClass);
    };

    const validateFile = (file) => {
      if (!DROPZONE_ALLOWED_TYPES.includes(file.type)) {
        return 'Format file harus PNG, JPG, atau WebP.';
      }
      if (file.size > DROPZONE_MAX_BYTES) {
        return 'Ukuran file maksimal 20MB.';
      }
      return null;
    };

    const updatePreview = (file) => {
      setFilename(file.name, 'text-maroon');
      if (!preview) return;
      const reader = new FileReader();
      reader.onload = (ev) => {
        const img = document.createElement('img');
        img.src = ev.target.result;
        img.alt = file.name;
        img.className = 'h-full w-full object-cover';
        preview.replaceChildren(img);
      };
      reader.readAsDataURL(file);
    };

    const setDragActive = (active) => {
      area.classList.toggle('border-maroon', active);
      area.classList.toggle('bg-cream/40', active);
      area.classList.toggle('border-stone-300', !active);
      area.classList.toggle('bg-white', !active);
    };

    input.addEventListener('change', () => {
      const file = input.files && input.files[0];
      if (!file) return;
      const err = validateFile(file);
      if (err) {
        input.value = '';
        setFilename(err, 'text-red-600');
        return;
      }
      updatePreview(file);
    });

    ['dragenter', 'dragover'].forEach((evt) => {
      area.addEventListener(evt, (e) => {
        e.preventDefault();
        setDragActive(true);
      });
    });

    area.addEventListener('dragleave', (e) => {
      if (!area.contains(e.relatedTarget)) {
        setDragActive(false);
      }
    });

    area.addEventListener('dragend', () => setDragActive(false));

    area.addEventListener('drop', (e) => {
      e.preventDefault();
      setDragActive(false);
      const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (!file) return;
      const err = validateFile(file);
      if (err) {
        setFilename(err, 'text-red-600');
        return;
      }
      const dt = new DataTransfer();
      dt.items.add(file);
      input.files = dt.files;
      updatePreview(file);
    });
  });
});
