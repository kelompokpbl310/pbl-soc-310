(() => {
  const modal = document.getElementById("goat-egg-modal");
  const voucher = document.getElementById("goat-egg-voucher");
  const copyBtn = document.getElementById("goat-egg-copy-btn");
  const goat = document.querySelector("[data-goat-easter-egg]");

  if (!modal || !goat) return;

  const userKey = modal.dataset.userKey || "guest";
  const storageKey = `goat_egg_claimed_${userKey}`;
  let isClosing = false;

  console.log(
    "%cCatering Batam × PBL-310 %c Ada rahasia di kambing putih halaman Produk...",
    "background:#7a1c1c;color:#f7f1dc;padding:4px 8px;border-radius:4px;font-weight:bold;",
    "color:#d4af37;font-weight:bold;"
  );

  function hasClaimed() {
    try {
      return localStorage.getItem(storageKey) === "1";
    } catch {
      return false;
    }
  }

  function markClaimed() {
    try {
      localStorage.setItem(storageKey, "1");
    } catch {
      // Abaikan jika browser memblokir localStorage
    }
  }

  function playFallbackBleat() {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;

    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const lfo = ctx.createOscillator();
    const lfoGain = ctx.createGain();
    const gain = ctx.createGain();

    osc.type = "sawtooth";
    osc.frequency.setValueAtTime(340, ctx.currentTime);
    osc.frequency.linearRampToValueAtTime(290, ctx.currentTime + 0.55);

    lfo.frequency.value = 18;
    lfoGain.gain.value = 28;
    lfo.connect(lfoGain);
    lfoGain.connect(osc.frequency);

    gain.gain.setValueAtTime(0.001, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.14, ctx.currentTime + 0.05);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6);

    osc.connect(gain);
    gain.connect(ctx.destination);

    osc.start();
    lfo.start();
    osc.stop(ctx.currentTime + 0.62);
    lfo.stop(ctx.currentTime + 0.62);
  }

  function playGoatSound() {
    const audioPath = goat.dataset.goatAudio;
    if (!audioPath) {
      playFallbackBleat();
      return;
    }

    const audio = new Audio(audioPath);
    audio.volume = 0.85;
    audio.play().catch(() => {
      playFallbackBleat();
    });
  }

  function findCartTarget() {
    // Cari ikon keranjang di navbar (desktop/mobile yang terlihat)
    const candidates = document.querySelectorAll(
      'a[href*="/cart"], a[href*="/keranjang"], [data-cart-target]'
    );
    for (const el of candidates) {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) return el;
    }
    return null;
  }

  function flyVoucherToCart() {
    if (!voucher) return;

    const startRect = voucher.getBoundingClientRect();
    if (startRect.width === 0 || startRect.height === 0) return;

    const targetEl = findCartTarget();
    const targetX = targetEl
      ? targetEl.getBoundingClientRect().left + targetEl.getBoundingClientRect().width / 2
      : window.innerWidth - 48;
    const targetY = targetEl
      ? targetEl.getBoundingClientRect().top + targetEl.getBoundingClientRect().height / 2
      : 32;

    const startX = startRect.left + startRect.width / 2;
    const startY = startRect.top + startRect.height / 2;

    const flyer = voucher.cloneNode(true);
    flyer.removeAttribute("id");
    flyer.style.position = "fixed";
    flyer.style.left = `${startRect.left}px`;
    flyer.style.top = `${startRect.top}px`;
    flyer.style.width = `${startRect.width}px`;
    flyer.style.height = `${startRect.height}px`;
    flyer.style.margin = "0";
    flyer.style.zIndex = "99999";
    flyer.style.pointerEvents = "none";
    flyer.style.background = "#fdf8e7";
    flyer.style.boxShadow = "0 14px 30px rgba(0, 0, 0, 0.25)";
    flyer.style.transformOrigin = "center center";
    flyer.style.transition = "transform 680ms cubic-bezier(0.22, 1, 0.36, 1), opacity 680ms ease";

    document.body.appendChild(flyer);

    requestAnimationFrame(() => {
      const dx = targetX - startX;
      const dy = targetY - startY;
      flyer.style.transform = `translate(${dx}px, ${dy}px) scale(0.14) rotate(-8deg)`;
      flyer.style.opacity = "0.2";
    });

    setTimeout(() => {
      flyer.remove();
      if (targetEl) {
        targetEl.animate(
          [
            { transform: "scale(1)" },
            { transform: "scale(1.25)" },
            { transform: "scale(1)" },
          ],
          { duration: 320, easing: "ease-out" }
        );
      }
    }, 700);
  }

  function handleGoatClick() {
    // Selalu goyang & bunyi setiap kali diklik
    goat.classList.remove("goat-bounce");
    void goat.offsetWidth;
    goat.classList.add("goat-bounce");
    playGoatSound();

    // Popup kupon hanya muncul 1 kali per akun
    if (hasClaimed()) return;

    markClaimed();
    modal.hidden = false;
    modal.setAttribute("aria-hidden", "false");
  }

  function closeModal() {
    if (modal.hidden || isClosing) return;
    isClosing = true;
    flyVoucherToCart();
    modal.hidden = true;
    modal.setAttribute("aria-hidden", "true");
    setTimeout(() => {
      isClosing = false;
    }, 720);
  }

  goat.addEventListener("click", handleGoatClick);
  goat.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      handleGoatClick();
    }
  });

  modal.addEventListener("click", (event) => {
    if (event.target === modal || event.target.closest("[data-goat-egg-close]")) {
      closeModal();
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !modal.hidden) {
      closeModal();
    }
  });

  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText("MBEEK-PBL310");
        copyBtn.textContent = "Tersalin!";
        setTimeout(() => {
          copyBtn.textContent = "Salin Kode";
        }, 1800);
      } catch {
        copyBtn.textContent = "Gagal salin";
      }
    });
  }
})();
