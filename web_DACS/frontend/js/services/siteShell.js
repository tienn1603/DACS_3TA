// ============================================================
//  3TA RESTAURANT — siteShell.js
//  Navbar đa trang + Footer + Giỏ món trượt + AI Chatbot dùng chung
//  (Giữ nguyên bố cục gốc + Tông màu TableOn / TableNow)
// ============================================================

import { Auth } from './authService.js';
import { Cart } from './cartService.js';
import { MonAnApi, Toast, formatPrice, getImageUrl } from '../apiClient.js';

const SHELL_STYLES = `
  .user-chip {
    display: flex; align-items: center; gap: var(--space-2);
    padding: var(--space-2) var(--space-4); border-radius: var(--radius-full);
    border: 1px solid var(--border-subtle); font-size: var(--text-sm);
    color: var(--text-secondary); background: var(--bg-surface);
  }
  .user-chip__avatar {
    width: 24px; height: 24px; border-radius: 50%;
    background: linear-gradient(135deg, var(--color-teal), var(--color-wave));
    display: flex; align-items: center; justify-content: center;
    font-size: 11px; font-weight: 700; color: #ffffff;
  }
  .nav-cart-btn {
    position: relative; display: inline-flex; align-items: center; gap: 6px;
    padding: 7px 14px; border-radius: var(--radius-full);
    border: 1px solid var(--border-active); background: rgba(255, 61, 0, 0.08);
    color: var(--accent-primary); font-size: var(--text-sm); font-weight: 500; cursor: pointer;
    transition: all var(--transition-fast);
  }
  .nav-cart-btn:hover { background: rgba(255, 61, 0, 0.16); color: var(--color-ocean); }
  .nav-cart-badge {
    min-width: 19px; height: 19px; padding: 0 5px; border-radius: 999px;
    background: var(--accent-primary); color: #ffffff;
    font-size: 11px; font-weight: 700; display: inline-flex; align-items: center; justify-content: center;
  }

  /* Cart FAB & Drawer */
  .cart-fab {
    position: fixed; bottom: 28px; right: 28px; z-index: 95;
    width: 56px; height: 56px; border-radius: 50%;
    background: linear-gradient(135deg, var(--color-teal), var(--color-wave));
    color: #ffffff; border: none; cursor: pointer;
    box-shadow: 0 10px 28px rgba(229, 57, 42, 0.36);
    display: flex; align-items: center; justify-content: center;
    transition: transform 0.2s ease, box-shadow 0.2s ease;
  }
  .cart-fab:hover { transform: translateY(-2px) scale(1.05); }
  .cart-fab__badge {
    position: absolute; top: -4px; right: -4px;
    min-width: 22px; height: 22px; padding: 0 6px; border-radius: 999px;
    background: #1f2937; color: #fff; font-size: 11px; font-weight: 700;
    display: none; align-items: center; justify-content: center; border: 2px solid #ffffff;
  }
  .cart-drawer__overlay {
    position: fixed; inset: 0; background: rgba(15, 23, 42, 0.48); backdrop-filter: blur(4px);
    z-index: 110; opacity: 0; pointer-events: none; transition: opacity 0.25s ease;
  }
  .cart-drawer__overlay.show { opacity: 1; pointer-events: auto; }
  .cart-drawer {
    position: fixed; top: 0; right: 0; bottom: 0; width: min(400px, 100vw);
    background: var(--bg-card); border-left: 1px solid var(--border-subtle);
    z-index: 111; display: flex; flex-direction: column;
    transform: translateX(100%); transition: transform 0.3s cubic-bezier(0.22,1,0.36,1);
    box-shadow: -16px 0 48px rgba(15, 23, 42, 0.16);
  }
  .cart-drawer.open { transform: translateX(0); }
  .cart-drawer__header {
    padding: var(--space-5) var(--space-6); border-bottom: 1px solid var(--border-subtle);
    display: flex; align-items: center; justify-content: space-between;
  }
  .cart-drawer__title { font-family: var(--font-display); font-size: var(--text-xl); font-weight: 600; }
  .cart-drawer__body { flex: 1; overflow-y: auto; padding: var(--space-4) var(--space-6); display: flex; flex-direction: column; gap: var(--space-3); }
  .cart-drawer__footer { padding: var(--space-5) var(--space-6); border-top: 1px solid var(--border-subtle); background: var(--bg-surface); }
  .cart-item {
    display: flex; align-items: center; gap: var(--space-3);
    padding: var(--space-3); background: var(--bg-surface);
    border: 1px solid var(--border-subtle); border-radius: var(--radius-lg);
  }
  .cart-item__img { width: 54px; height: 54px; border-radius: var(--radius-md); overflow: hidden; flex-shrink: 0; background: var(--bg-primary); }
  .cart-item__info { flex: 1; min-width: 0; }
  .cart-item__name { font-size: var(--text-sm); font-weight: 500; color: var(--text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .cart-item__price { font-family: var(--font-mono); font-size: var(--text-xs); color: var(--accent-primary); font-weight: 500; margin-top: 2px; }
  .cart-qty { display: flex; align-items: center; gap: 6px; }
  .cart-qty__btn {
    width: 26px; height: 26px; border-radius: 6px; border: 1px solid var(--border-subtle);
    background: var(--bg-card); color: var(--text-primary); cursor: pointer;
    display: flex; align-items: center; justify-content: center; font-weight: 600;
  }
  .cart-qty__btn:hover { border-color: var(--accent-primary); color: var(--accent-primary); }
  .cart-qty__num { font-family: var(--font-mono); font-size: var(--text-sm); min-width: 18px; text-align: center; }
  .cart-total { display: flex; justify-content: space-between; align-items: center; margin-bottom: var(--space-4); }
  .cart-total__label { font-size: var(--text-sm); color: var(--text-muted); }
  .cart-total__amount { font-family: var(--font-mono); font-size: var(--text-md); color: var(--accent-primary); font-weight: 600; }

  /* AI Chatbot */
  .ai-chat-fab {
    position: fixed; bottom: 28px; left: 28px; z-index: 95;
    width: 54px; height: 54px; border-radius: 50%;
    background: linear-gradient(135deg, var(--color-teal), var(--color-wave));
    color: #fff; border: 1px solid rgba(255, 61, 0, 0.35);
    box-shadow: 0 10px 28px rgba(229, 57, 42, 0.36);
    cursor: pointer; display: flex; align-items: center; justify-content: center;
    font-size: 1.4rem; transition: transform 0.2s ease, box-shadow 0.2s ease;
  }
  .ai-chat-fab:hover { transform: translateY(-2px) scale(1.05); }
  .ai-chat-box {
    position: fixed; bottom: 94px; left: 28px; z-index: 96;
    width: min(410px, calc(100vw - 32px)); max-height: 580px;
    background: #ffffff;
    border: 1px solid var(--border-active); border-radius: var(--radius-xl);
    box-shadow: 0 20px 50px rgba(15, 23, 42, 0.2);
    display: none; flex-direction: column; overflow: hidden;
  }
  .ai-chat-box.open { display: flex; animation: slideUp 0.22s ease; }
  .ai-chat-head {
    display: flex; align-items: center; justify-content: space-between;
    padding: 12px 16px; border-bottom: 1px solid var(--border-subtle);
    background: var(--color-sand);
  }
  .ai-chat-body { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; background: var(--bg-primary); }
  .ai-msg { max-width: 92%; padding: 9px 12px; border-radius: 12px; font-size: var(--text-sm); line-height: 1.45; }
  .ai-msg--bot { align-self: flex-start; background: #ffffff; color: var(--text-primary); border: 1px solid var(--border-subtle); }
  .ai-msg--user { align-self: flex-end; background: linear-gradient(135deg, var(--color-teal), var(--color-wave)); color: #fff; }
  .ai-chat-chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 8px 14px; background: #ffffff; }
  .ai-chip {
    font-size: 11px; padding: 4px 10px; border-radius: 999px; cursor: pointer;
    background: rgba(255, 61, 0, 0.08); color: var(--accent-primary);
    border: 1px solid rgba(255, 61, 0, 0.26); transition: background 0.15s;
  }
  .ai-chip:hover { background: rgba(255, 61, 0, 0.16); }
  .ai-chat-foot { display: flex; gap: 8px; padding: 10px 12px; border-top: 1px solid var(--border-subtle); background: #ffffff; }
  .ai-rec-mini {
    display: flex; align-items: center; gap: 10px; padding: 8px; margin-top: 6px;
    background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 10px;
  }
  .ai-rec-mini img { width: 44px; height: 44px; border-radius: 8px; object-fit: cover; flex-shrink: 0; }
  .ai-rec-summary {
    margin-top: 8px; padding: 8px 10px; border-radius: 10px;
    background: rgba(255, 61, 0, 0.08); border: 1px solid rgba(255, 61, 0, 0.28);
    display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
  }

  /* Footer */
  .site-footer {
    border-top: 1px solid var(--border-subtle);
    background: #ffffff;
    padding: var(--space-16) 0 var(--space-8);
    margin-top: var(--space-16);
  }
  .site-footer__grid {
    display: grid; grid-template-columns: 1.5fr 1fr 1fr 1.2fr; gap: var(--space-8);
    margin-bottom: var(--space-10);
  }
  .site-footer__title {
    font-size: var(--text-xs); text-transform: uppercase; letter-spacing: 0.16em;
    color: var(--accent-primary); margin-bottom: var(--space-4); font-weight: 600;
  }
  .site-footer__links { list-style: none; display: flex; flex-direction: column; gap: var(--space-2); font-size: var(--text-sm); }
  .site-footer__links a { color: var(--text-muted); }
  .site-footer__links a:hover { color: var(--accent-primary); }
  .site-footer__bottom {
    padding-top: var(--space-6); border-top: 1px solid var(--border-subtle);
    display: flex; justify-content: space-between; flex-wrap: wrap; gap: var(--space-4);
    font-size: var(--text-xs); color: var(--text-muted);
  }
  @media (max-width: 860px) {
    .site-footer__grid { grid-template-columns: 1fr 1fr; }
    .navbar { padding: 0 var(--space-4); }
  }
  @media (max-width: 560px) {
    .site-footer__grid { grid-template-columns: 1fr; }
    .navbar__nav { gap: var(--space-3); font-size: var(--text-xs); }
  }
`;

export function getImageSourceNote(hinhAnh) {
  if (!hinhAnh) return '';
  const clean = hinhAnh.toLowerCase();
  const original13 = [
    'tomphomai.jpg','cua.jpg','coca.jpg','baongu.jpg','hau.jpg','lau.jpg',
    'muc.jpg','oc.jpg','sashimi.jpg','aquafina.jpg','nuoccam.jpg','ken.jpg','tiger.jpg'
  ];
  if (original13.some(n => clean.endsWith(n))) return 'Ảnh minh họa thực đơn 3TA';
  if (clean.endsWith('traicay.jpg')) return 'Ảnh: Unsplash (Free License)';
  return 'Ảnh tham khảo ẩm thực Việt';
}

export function initSiteShell({ activePage = 'home', hideCartFab = false } = {}) {
  if (!document.getElementById('tta-shell-styles')) {
    const st = document.createElement('style');
    st.id = 'tta-shell-styles';
    st.textContent = SHELL_STYLES;
    document.head.appendChild(st);
  }

  // Render Navbar (Giữ nguyên bố cục gốc)
  const navHost = document.getElementById('site-navbar');
  if (navHost) {
    const loggedIn = Auth.isLoggedIn();
    const initial = loggedIn ? (Auth.getUsername() || 'U').charAt(0).toUpperCase() : '';
    navHost.innerHTML = `
      <nav class="navbar">
        <a href="index.html" class="navbar__brand" style="text-decoration:none">
          <span style="font-size:1.4rem">🌊</span>
          3<span class="accent">T</span>A
        </a>
        <ul class="navbar__nav">
          <li><a href="index.html" class="${activePage === 'home' ? 'active' : ''}">Trang chủ</a></li>
          <li><a href="menu.html" class="${activePage === 'menu' ? 'active' : ''}">Thực đơn</a></li>
          <li><a href="dat-ban.html" class="${activePage === 'booking' ? 'active' : ''}">Đặt bàn</a></li>
          ${loggedIn ? `<li><a href="lich-su.html" class="${activePage === 'history' ? 'active' : ''}">Lịch sử</a></li>` : ''}
        </ul>
        <div class="navbar__actions">
          <button class="nav-cart-btn" id="nav-open-cart" type="button" title="Xem giỏ món đã chọn">
            🛒 <span>Giỏ món</span>
            <span class="nav-cart-badge" id="nav-cart-count">0</span>
          </button>
          ${loggedIn ? `
            <div class="user-chip">
              <div class="user-chip__avatar">${initial}</div>
              <span>${Auth.getUsername()}</span>
            </div>
            ${Auth.isAdmin() ? `<a href="admin.html" class="btn btn-ghost btn-sm">Admin ↗</a>` : ''}
            <button class="btn btn-ghost btn-sm" id="btn-shell-logout" type="button">Đăng xuất</button>
          ` : `
            <a href="login.html" class="btn btn-primary btn-sm">Đăng nhập</a>
          `}
        </div>
      </nav>
    `;

    document.getElementById('btn-shell-logout')?.addEventListener('click', () => {
      Auth.clear();
      window.location.href = 'index.html';
    });
  }

  // Render Footer (Giữ nguyên bố cục gốc)
  const footerHost = document.getElementById('site-footer');
  if (footerHost) {
    footerHost.innerHTML = `
      <footer class="site-footer">
        <div class="container">
          <div class="site-footer__grid">
            <div>
              <div class="navbar__brand" style="margin-bottom:var(--space-3)">
                <span style="font-size:1.4rem">🌊</span> 3<span class="accent">T</span>A
              </div>
              <p style="font-size:var(--text-sm);color:var(--text-muted);max-width:340px">
                Nhà hàng hải sản tươi sống 3TA — tuyển chọn hải sản đánh bắt trong ngày từ Phan Thiết, Nha Trang &amp; Phú Quốc, chế biến theo phong vị Việt tinh tế.
              </p>
            </div>
            <div>
              <div class="site-footer__title">Khám phá</div>
              <ul class="site-footer__links">
                <li><a href="index.html">Trang chủ &amp; Giới thiệu</a></li>
                <li><a href="menu.html">Thực đơn 33 món</a></li>
                <li><a href="dat-ban.html">Đặt bàn trực tuyến</a></li>
                <li><a href="lich-su.html">Tra cứu lịch sử đặt bàn</a></li>
              </ul>
            </div>
            <div>
              <div class="site-footer__title">Giờ phục vụ</div>
              <ul class="site-footer__links" style="color:var(--text-muted)">
                <li>Thứ 2 – Thứ 6: 10:00 – 22:00</li>
                <li>Thứ 7 – Chủ nhật: 09:00 – 23:00</li>
                <li>Nhận đặt tiệc VIP &amp; Sinh nhật</li>
              </ul>
            </div>
            <div>
              <div class="site-footer__title">Liên hệ</div>
              <ul class="site-footer__links" style="color:var(--text-muted)">
                <li>📍 HUTECH Khu E, Khu Công Nghệ Cao, TP. Thủ Đức, TP.HCM</li>
                <li>📞 2380600695 · 2380602234 · 2380602547</li>
              </ul>
            </div>
          </div>
          <div class="site-footer__bottom">
            <span>© 2026 Nhà hàng Hải sản 3TA — Đồ án Quản lý &amp; Đặt bàn trực tuyến.</span>
            <span>Ảnh món ăn dùng cho mục đích minh họa học tập.</span>
          </div>
        </div>
      </footer>
    `;
  }

  // Inject Cart Drawer + Chatbot + Toast Container (Giữ nguyên bố cục gốc)
  if (!document.getElementById('shell-widgets-root')) {
    const wrap = document.createElement('div');
    wrap.id = 'shell-widgets-root';
    wrap.innerHTML = `
      ${hideCartFab ? '' : `
        <button class="cart-fab" id="cart-fab" title="Giỏ món ăn" type="button">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4z" />
            <line x1="3" y1="6" x2="21" y2="6" />
            <path d="M16 10a4 4 0 01-8 0" />
          </svg>
          <span class="cart-fab__badge" id="cart-count">0</span>
        </button>
      `}

      <div class="cart-drawer__overlay" id="cart-overlay"></div>
      <div class="cart-drawer" id="cart-drawer">
        <div class="cart-drawer__header">
          <h3 class="cart-drawer__title">Giỏ món đã chọn</h3>
          <button class="modal__close" id="cart-close" type="button">✕</button>
        </div>
        <div class="cart-drawer__body" id="cart-body"></div>
        <div class="cart-drawer__footer">
          <div class="cart-total">
            <span class="cart-total__label">Tạm tính món ăn</span>
            <span class="cart-total__amount" id="cart-total">0 ₫</span>
          </div>
          <div style="display:flex;gap:var(--space-2)">
            <button class="btn btn-ghost btn-sm" id="btn-clear-cart" type="button" style="flex-shrink:0">Xóa giỏ</button>
            <button class="btn btn-primary" style="flex:1;justify-content:center" id="btn-go-booking" type="button">
              ${activePage === 'booking' ? 'Áp dụng vào đơn ✓' : 'Qua trang Đặt bàn →'}
            </button>
          </div>
        </div>
      </div>

      <button class="ai-chat-fab" id="ai-chat-toggle" title="Trợ lý gợi ý món ăn AI" type="button">💬</button>
      <div class="ai-chat-box" id="ai-chat-box">
        <div class="ai-chat-head">
          <div>
            <div style="font-weight:600;font-size:var(--text-sm);color:var(--text-primary)">🤖 Trợ lý Thực đơn 3TA</div>
            <div style="font-size:11px;color:var(--text-muted)">Gợi ý món theo khẩu vị &amp; dữ liệu quán</div>
          </div>
          <div style="display:flex;align-items:center;gap:6px">
            <button class="btn btn-ghost btn-sm" id="ai-chat-reset" type="button" title="Làm mới đoạn hội thoại" style="padding:3px 8px;font-size:11px">↻ Mới</button>
            <button class="modal__close" id="ai-chat-close" type="button">✕</button>
          </div>
        </div>
        <div class="ai-chat-body" id="ai-chat-messages">
          <div class="ai-msg ai-msg--bot">
            Xin chào! Bạn muốn tìm món gì hôm nay? Hãy nhắn khẩu vị (ví dụ: <em>"bàn 6 người đủ món, nước, tráng miệng tầm 3000k"</em>, <em>"dưới 200k"</em>) để mình tư vấn nhé!
          </div>
        </div>
        <div class="ai-chat-chips" id="ai-chat-chips">
          <button class="ai-chip" type="button" data-q="Đề xuất bàn ăn 6 người đầy đủ món ăn, đồ uống, tráng miệng tầm 3000k">🍽️ Bàn 6 người ~3tr</button>
          <button class="ai-chip" type="button" data-q="Món nướng cay và bia cho nhóm bạn">🔥 Nhậu &amp; Bia</button>
          <button class="ai-chip" type="button" data-q="Gợi ý món ngon dưới 200k">💸 Dưới 200k</button>
          <button class="ai-chip" type="button" data-q="Gợi ý món tráng miệng thanh mát">🍮 Tráng miệng</button>
        </div>
        <div class="ai-chat-foot">
          <input class="form-input" id="ai-chat-input" type="text" placeholder="Nhắn nhu cầu của bạn…" style="padding:8px 12px;font-size:var(--text-sm)" />
          <button class="btn btn-primary btn-sm" id="ai-chat-send" type="button">Gửi</button>
        </div>
      </div>
      <div class="toast-container"></div>
    `;
    document.body.appendChild(wrap);
  }

  // Cart Drawer Logic
  const drawer = document.getElementById('cart-drawer');
  const overlay = document.getElementById('cart-overlay');
  const openCart = () => { drawer?.classList.add('open'); overlay?.classList.add('show'); };
  const closeCart = () => { drawer?.classList.remove('open'); overlay?.classList.remove('show'); };

  document.getElementById('cart-fab')?.addEventListener('click', openCart);
  document.getElementById('nav-open-cart')?.addEventListener('click', openCart);
  document.getElementById('cart-close')?.addEventListener('click', closeCart);
  overlay?.addEventListener('click', closeCart);

  document.getElementById('btn-clear-cart')?.addEventListener('click', () => {
    if (Cart.getCount() === 0) return;
    Cart.clear();
    Toast.info('Đã xóa toàn bộ món trong giỏ');
  });

  document.getElementById('btn-go-booking')?.addEventListener('click', () => {
    closeCart();
    if (activePage !== 'booking') {
      window.location.href = Cart.getCount() > 0 ? 'dat-ban.html?mode=dishes' : 'dat-ban.html';
    }
  });

  function renderCartDrawer() {
    const count = Cart.getCount();
    const total = Cart.getTotal();
    const entries = Cart.getEntries();

    const fabBadge = document.getElementById('cart-count');
    if (fabBadge) {
      fabBadge.textContent = count;
      fabBadge.style.display = count > 0 ? 'flex' : 'none';
    }
    const navBadge = document.getElementById('nav-cart-count');
    if (navBadge) navBadge.textContent = count;

    const totalEl = document.getElementById('cart-total');
    if (totalEl) totalEl.textContent = formatPrice(total);

    const body = document.getElementById('cart-body');
    if (!body) return;

    if (entries.length === 0) {
      body.innerHTML = `
        <div class="empty-state" style="padding:var(--space-10) var(--space-4)">
          <div class="empty-state__icon">🛒</div>
          <p>Giỏ món đang trống</p>
          <p style="font-size:var(--text-xs);color:var(--text-muted);margin-top:4px">
            Bạn có thể chọn món ở trang <a href="menu.html">Thực đơn</a> hoặc đặt bàn giữ chỗ không cần chọn món.
          </p>
        </div>`;
      return;
    }

    body.innerHTML = entries.map(({ item, qty }) => `
      <div class="cart-item" data-id="${item.id}">
        <div class="cart-item__img">
          ${item.hinhAnh
            ? `<img src="${getImageUrl(item.hinhAnh)}" alt="${item.tenMonAn}" style="width:100%;height:100%;object-fit:cover" />`
            : `<div style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;font-size:1.4rem">🍜</div>`}
        </div>
        <div class="cart-item__info">
          <div class="cart-item__name" title="${item.tenMonAn}">${item.tenMonAn}</div>
          <div class="cart-item__price">${formatPrice(item.gia)}</div>
        </div>
        <div class="cart-qty">
          <button class="cart-qty__btn" type="button" data-cact="dec" data-id="${item.id}">−</button>
          <span class="cart-qty__num">${qty}</span>
          <button class="cart-qty__btn" type="button" data-cact="inc" data-id="${item.id}">+</button>
        </div>
      </div>
    `).join('');

    body.querySelectorAll('[data-cact]').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = Number(btn.dataset.id);
        Cart.changeQty(id, btn.dataset.cact === 'inc' ? 1 : -1);
      });
    });
  }

  Cart.subscribe(renderCartDrawer);
  renderCartDrawer();

  // AI Chatbot Logic (Multi-turn context + Quantity & Combo Cart support)
  const CHAT_HISTORY_KEY = 'tta_chat_history_v2';
  const chatBox = document.getElementById('ai-chat-box');
  const chatToggle = document.getElementById('ai-chat-toggle');
  const chatClose = document.getElementById('ai-chat-close');
  const chatReset = document.getElementById('ai-chat-reset');
  const chatMsgs = document.getElementById('ai-chat-messages');
  const chatInput = document.getElementById('ai-chat-input');
  const chatSend = document.getElementById('ai-chat-send');

  function loadChatHistory() {
    try {
      const raw = sessionStorage.getItem(CHAT_HISTORY_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function saveChatHistory(turns) {
    try {
      sessionStorage.setItem(CHAT_HISTORY_KEY, JSON.stringify(turns.slice(-8)));
    } catch { /* ignore */ }
  }

  let chatTurns = loadChatHistory();

  chatToggle?.addEventListener('click', () => {
    chatBox.classList.toggle('open');
    if (chatBox.classList.contains('open')) chatInput?.focus();
  });
  chatClose?.addEventListener('click', () => chatBox?.classList.remove('open'));
  chatReset?.addEventListener('click', () => {
    chatTurns = [];
    saveChatHistory([]);
    if (chatMsgs) {
      chatMsgs.innerHTML = `
        <div class="ai-msg ai-msg--bot">
          Đã làm mới hội thoại! Hãy nhắn khẩu vị, số người hoặc ngân sách để mình tư vấn thực đơn mới cho bạn nhé.
        </div>`;
    }
  });

  function appendChatBubble(html, isUser = false) {
    const div = document.createElement('div');
    div.className = `ai-msg ${isUser ? 'ai-msg--user' : 'ai-msg--bot'}`;
    div.innerHTML = html;
    chatMsgs.appendChild(div);
    chatMsgs.scrollTop = chatMsgs.scrollHeight;
    return div;
  }

  function buildBotCardsHtml(replyText, items, tongTien) {
    const safeReply = (replyText || 'Mình gợi ý cho bạn:').replace(/\n/g, '<br/>');
    if (!Array.isArray(items) || items.length === 0) {
      return `<div>${safeReply}</div>`;
    }

    let computedTotal = 0;
    const cardsHtml = items.map(it => {
      const id = it.id ?? it.Id;
      const ten = it.tenMon ?? it.TenMon ?? '';
      const gia = Number(it.gia ?? it.Gia ?? 0);
      const qty = Math.max(1, Number(it.soLuong ?? it.SoLuong ?? 1));
      const lineTotal = gia * qty;
      computedTotal += lineTotal;
      const anh = it.hinhAnh ?? it.HinhAnh ?? '';
      const lyDo = it.lyDo ?? it.LyDo ?? '';
      const loai = it.loai ?? it.Loai ?? 'Food';
      const icon = loai === 'Drink' ? '🥤' : '🍜';
      const priceLabel = qty > 1
        ? `${formatPrice(gia)} × <strong>${qty}</strong> = <strong>${formatPrice(lineTotal)}</strong>`
        : `${formatPrice(gia)}`;
      const btnLabel = qty > 1 ? `+ Thêm ×${qty}` : '+ Thêm';
      return `
        <div class="ai-rec-mini">
          ${anh
            ? `<img src="${getImageUrl(anh)}" alt="${ten}" onerror="this.style.display='none'" />`
            : `<div style="width:44px;height:44px;border-radius:8px;background:rgba(255,61,0,0.1);display:flex;align-items:center;justify-content:center;flex-shrink:0">${icon}</div>`
          }
          <div style="flex:1;min-width:0">
            <div style="font-weight:600;font-size:12px;color:var(--text-primary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${ten}</div>
            <div style="font-size:11px;color:var(--accent-primary)">${priceLabel}</div>
            <div style="font-size:10px;color:var(--text-muted);line-height:1.35">✨ ${lyDo}</div>
          </div>
          <button class="btn btn-primary btn-sm" type="button" style="padding:4px 8px;font-size:11px;flex-shrink:0" data-chat-add="${id}">${btnLabel}</button>
        </div>`;
    }).join('');

    const finalTotal = Number(tongTien) > 0 ? Number(tongTien) : computedTotal;
    const summaryHtml = items.length >= 2 ? `
      <div class="ai-rec-summary">
        <div style="font-size:11px;color:var(--text-secondary)">
          Tổng (${items.length} món): <strong style="color:var(--accent-primary);font-family:var(--font-mono)">${formatPrice(finalTotal)}</strong>
        </div>
        <button class="btn btn-primary btn-sm" type="button" style="padding:4px 10px;font-size:11px" data-chat-add-all="1">+ Thêm tất cả</button>
      </div>` : '';

    return `<div>${safeReply}</div>${cardsHtml}${summaryHtml}`;
  }

  function wireBotCardEvents(bubbleEl, items) {
    if (!bubbleEl || !Array.isArray(items) || items.length === 0) return;

    bubbleEl.querySelectorAll('[data-chat-add]').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = Number(btn.dataset.chatAdd);
        const found = items.find(x => Number(x.id ?? x.Id) === id);
        if (!found) return;
        const qty = Math.max(1, Number(found.soLuong ?? found.SoLuong ?? 1));
        Cart.add({
          id,
          tenMonAn: found.tenMon ?? found.TenMon ?? '',
          gia: found.gia ?? found.Gia ?? 0,
          hinhAnh: found.hinhAnh ?? found.HinhAnh ?? '',
          loai: found.loai ?? found.Loai ?? 'Food',
        }, qty);
        Toast.success(`Đã thêm ${qty > 1 ? qty + ' phần ' : ''}${found.tenMon ?? found.TenMon} vào giỏ`);
      });
    });

    bubbleEl.querySelector('[data-chat-add-all]')?.addEventListener('click', () => {
      let totalPortions = 0;
      items.forEach(found => {
        const id = Number(found.id ?? found.Id);
        if (!id) return;
        const qty = Math.max(1, Number(found.soLuong ?? found.SoLuong ?? 1));
        totalPortions += qty;
        Cart.add({
          id,
          tenMonAn: found.tenMon ?? found.TenMon ?? '',
          gia: found.gia ?? found.Gia ?? 0,
          hinhAnh: found.hinhAnh ?? found.HinhAnh ?? '',
          loai: found.loai ?? found.Loai ?? 'Food',
        }, qty);
      });
      Toast.success(`Đã thêm trọn bộ ${items.length} món (${totalPortions} phần) vào giỏ!`);
    });
  }

  if (chatTurns.length > 0) {
    chatTurns.forEach(t => {
      if (t.role === 'user') {
        appendChatBubble(String(t.content || '').replace(/</g, '&lt;'), true);
      } else {
        const b = appendChatBubble(buildBotCardsHtml(t.content, t.itemsSnapshot || [], t.tongTien || 0), false);
        wireBotCardEvents(b, t.itemsSnapshot || []);
      }
    });
  }

  async function sendChatQuery(text) {
    const msg = (text ?? chatInput.value).trim();
    if (!msg) return;
    chatInput.value = '';
    appendChatBubble(msg.replace(/</g, '&lt;'), true);

    const loadingBubble = appendChatBubble('<em>Đang phân tích khẩu vị &amp; lên thực đơn…</em>', false);
    chatSend.disabled = true;

    try {
      const apiHistory = chatTurns.slice(-6).map(t => ({
        role: t.role,
        content: t.content,
        monAnIds: t.monAnIds || [],
      }));
      const res = await MonAnApi.chatRecommend(msg, Cart.getIds(), 8, apiHistory);
      const items = res?.items ?? [];
      const replyText = res?.reply || 'Mình gợi ý cho bạn:';
      const tongTien = res?.tongTien ?? 0;

      loadingBubble.innerHTML = buildBotCardsHtml(replyText, items, tongTien);
      wireBotCardEvents(loadingBubble, items);

      chatTurns.push({ role: 'user', content: msg, monAnIds: [] });
      chatTurns.push({
        role: 'assistant',
        content: replyText,
        monAnIds: items.map(x => Number(x.id ?? x.Id)).filter(Boolean),
        itemsSnapshot: items,
        tongTien,
      });
      saveChatHistory(chatTurns);
    } catch {
      loadingBubble.innerHTML = `<span style="color:var(--status-occupied)">Không thể kết nối trợ lý lúc này. Bạn thử lại sau nhé!</span>`;
    } finally {
      chatSend.disabled = false;
      chatMsgs.scrollTop = chatMsgs.scrollHeight;
    }
  }

  chatSend?.addEventListener('click', () => sendChatQuery());
  chatInput?.addEventListener('keydown', (e) => { if (e.key === 'Enter') sendChatQuery(); });
  document.querySelectorAll('#ai-chat-chips .ai-chip').forEach(chip => {
    chip.addEventListener('click', () => sendChatQuery(chip.dataset.q));
  });

  return { openCart, closeCart };
}
