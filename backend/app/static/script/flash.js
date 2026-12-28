(() => {
  if (window.__flashInit) return;
  window.__flashInit = true;

  // Unified toast / flash notification system (top-right, palette-matched)
  const FLASH_CONTAINER_CLASS =
    'fixed top-24 right-4 sm:right-6 z-[60] w-[calc(100%-2rem)] max-w-sm pointer-events-none flex flex-col gap-2';
  const FLASH_STYLES = {
    success: { border: 'border-maroon', icon: 'fa-solid fa-circle-check text-maroon text-base' },
    error: { border: 'border-maroon', icon: 'fa-solid fa-circle-exclamation text-maroon text-base' },
    danger: { border: 'border-maroon', icon: 'fa-solid fa-circle-exclamation text-maroon text-base' },
    warning: { border: 'border-maroon', icon: 'fa-solid fa-triangle-exclamation text-amber-700 text-base' },
    info: { border: 'border-maroon', icon: 'fa-solid fa-circle-info text-maroon text-base' },
  };

  const getFlashContainer = () => {
    let container = document.querySelector('[data-flash-container]');
    if (!container) {
      container = document.createElement('section');
      container.className = FLASH_CONTAINER_CLASS;
      container.setAttribute('data-flash-container', '');
      document.body.appendChild(container);
    }
    return container;
  };

  const dismissFlashMessage = (el) => {
    if (!el || el.dataset.dismissing) return;
    el.dataset.dismissing = 'true';
    clearTimeout(el._timeout);
    el.style.transition = 'opacity 300ms ease, transform 300ms ease';
    el.style.opacity = '0';
    el.style.transform = 'translateY(-8px)';
    setTimeout(() => {
      const container = el.closest('[data-flash-container]');
      el.remove();
      if (container && !container.querySelector('[data-flash-message]')) {
        container.remove();
      }
    }, 300);
  };

  const bindFlashMessage = (el) => {
    if (!el || el.dataset.flashBound) return;
    el.dataset.flashBound = 'true';
    el._timeout = setTimeout(() => dismissFlashMessage(el), 5000);
  };

  const showToast = (message, isErrorOrCategory) => {
    const category =
      typeof isErrorOrCategory === 'string'
        ? isErrorOrCategory
        : isErrorOrCategory
          ? 'error'
          : 'success';
    const style = FLASH_STYLES[category] || FLASH_STYLES.info;
    const container = getFlashContainer();

    const toast = document.createElement('div');
    toast.className = `allow-bold pointer-events-auto rounded-xl bg-white border ${style.border} px-4 py-3 text-sm font-bold text-maroon flex items-center gap-3`;
    toast.setAttribute('role', 'status');
    toast.setAttribute('aria-live', 'polite');
    toast.setAttribute('data-flash-message', '');

    const icon = document.createElement('i');
    icon.className = style.icon;

    const text = document.createElement('span');
    text.className = 'flex-1';
    text.textContent = message;

    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.setAttribute('data-flash-close', '');
    closeBtn.setAttribute('aria-label', 'Tutup pesan');
    closeBtn.className =
      'ml-auto shrink-0 rounded-lg p-1 text-maroon/60 transition hover:bg-maroon/5 hover:text-maroon focus:outline-none focus:ring-2 focus:ring-maroon/20';
    const svgNS = 'http://www.w3.org/2000/svg';
    const closeIcon = document.createElementNS(svgNS, 'svg');
    closeIcon.setAttribute('class', 'h-4 w-4');
    closeIcon.setAttribute('viewBox', '0 0 24 24');
    closeIcon.setAttribute('fill', 'none');
    closeIcon.setAttribute('stroke', 'currentColor');
    closeIcon.setAttribute('stroke-width', '2.5');
    closeIcon.setAttribute('stroke-linecap', 'round');
    closeIcon.setAttribute('stroke-linejoin', 'round');
    closeIcon.setAttribute('aria-hidden', 'true');
    const closePath = document.createElementNS(svgNS, 'path');
    closePath.setAttribute('d', 'M18 6 6 18M6 6l12 12');
    closeIcon.appendChild(closePath);
    closeBtn.appendChild(closeIcon);

    toast.append(icon, text, closeBtn);
    container.appendChild(toast);
    bindFlashMessage(toast);
  };

  window.showToast = showToast;
  window.dismissFlashMessage = dismissFlashMessage;

  // Event delegation for close buttons (works for both server-rendered and JS toasts)
  document.addEventListener('click', (e) => {
    const closeBtn = e.target.closest('[data-flash-close]');
    if (!closeBtn) return;
    dismissFlashMessage(closeBtn.closest('[data-flash-message]'));
  });

  // Bind auto-dismiss on server-rendered flash messages
  const initServerFlashes = () => {
    document
      .querySelectorAll('[data-flash-container] [data-flash-message]')
      .forEach(bindFlashMessage);
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initServerFlashes);
  } else {
    initServerFlashes();
  }
})();
