// ============================================================
//  3TA RESTAURANT — ReservationDetailComponent.js
//  Chi tiết đặt bàn: header, timeline, dishes, actions
//  Depends on: ../js/apiClient.js, shared.css
// ============================================================

import { Auth as AuthService } from '../js/services/authService.js';
import { DatBanApi, MonAnApi, formatDate, formatPrice, getImageUrl, Toast, VIETQR_CONFIG, buildVietQrUrl } from '../js/apiClient.js';

export default class ReservationDetailComponent {
  /**
   * @param {string|HTMLElement} container — selector or element
   * @param {{ id?: number }} options
   */
  constructor(container, options = {}) {
    this.root     = typeof container === 'string'
      ? document.querySelector(container)
      : container;
    this.id       = options.id ?? parseInt(new URLSearchParams(location.search).get('id'), 10);
    this.res      = null;       // normalized reservation data
    this.isAdmin  = AuthService.isAdmin();
    this.loading  = true;
    this.error    = null;
  }

  // ── Public API ──────────────────────────────────────────────
  async init() {
    this._showSkeleton();
    try {
      const raw = await this._fetch();
      this.res = this._normalize(raw);
      this._render();
    } catch (err) {
      this._showError(err.status || 500, err.message || 'Lỗi khi tải dữ liệu');
    } finally {
      this.loading = false;
    }
  }

  // ── Data fetch ─────────────────────────────────────────────
  async _fetch() {
    if (this.isAdmin) {
      const all = await DatBanApi.getAll();
      const found = all.find(r => (r.id ?? r.Id) === this.id);
      if (!found) throw Object.assign(new Error(`Không tìm thấy đơn đặt bàn #${this.id}`), { status: 404 });
      return found;
    } else {
      const history = await DatBanApi.getMyHistory();
      const found = history.find(r => (r.id ?? r.Id) === this.id);
      if (!found) throw Object.assign(new Error(`Không tìm thấy đơn đặt bàn #${this.id}`), { status: 404 });
      return found;
    }
  }

  // ── Normalize raw API data → consistent camelCase ───────────
  _normalize(r) {
    const dishes = (r.chiTietDatMons ?? r.ChiTietDatMons ?? []).map(ct => ({
      id:       ct.id ?? ct.Id ?? 0,
      monAnId:  ct.monAnId ?? ct.MonAnId ?? 0,
      soLuong:  ct.soLuong ?? ct.SoLuong ?? 1,
      gia:      ct.gia ?? ct.Gia ?? 0,
      tenMon:   ct.tenMon ?? ct.TenMon ?? ct.monAn?.tenMon ?? '',
      hinhAnh:  ct.hinhAnh ?? ct.HinhAnh ?? ct.monAn?.hinhAnh ?? '',
    }));

    const itemCount = dishes.reduce((s, d) => s + d.soLuong, 0);
    const serverTotal = r.tongTien ?? r.TongTien ?? null;
    const computedTotal = dishes.reduce((s, d) => s + d.gia * d.soLuong, 0);

    return {
      id:             r.id ?? r.Id ?? 0,
      tenKhachHang:   r.tenKhachHang ?? r.TenKhachHang ?? '',
      soDienThoai:    r.soDienThoai ?? r.SoDienThoai ?? '',
      ngayDat:        r.ngayDat ?? r.NgayDat ?? '',
      gioDenDuyKien:  r.gioDenDuyKien ?? r.GioDenDuyKien ?? r.ngayDat ?? '',
      banAnId:        r.banAnId ?? r.BanAnId ?? 0,
      soBan:          r.banSo || r.BanSo || `Bàn ${r.banAnId ?? r.BanAnId ?? '?'}`,
      trangThai:      r.trangThai ?? r.TrangThai ?? 0,
      ghiChuGopBan:   r.ghiChuGopBan ?? r.GhiChuGopBan ?? '',
      dishes,
      itemCount,
      total:          serverTotal ?? computedTotal,
    };
  }

  // ── Skeleton UI ─────────────────────────────────────────────
  _showSkeleton() {
    this.root.innerHTML = `
      <div style="max-width:900px;margin:0 auto;padding:0 var(--space-8)">
        <div class="skeleton" style="height:20px;width:260px;margin-bottom:var(--space-8)"></div>
        <div class="skeleton" style="height:200px;margin-bottom:var(--space-6);border-radius:var(--radius-xl)"></div>
        <div class="skeleton" style="height:80px;margin-bottom:var(--space-6);border-radius:var(--radius-xl)"></div>
        <div class="skeleton" style="height:320px;border-radius:var(--radius-xl)"></div>
      </div>`;
  }

  // ── Error UI ────────────────────────────────────────────────
  _showError(code, msg) {
    this.root.innerHTML = `
      <div style="max-width:900px;margin:0 auto;padding:var(--space-20) var(--space-8);text-align:center">
        <div style="font-family:var(--font-display);font-size:6rem;font-weight:300;color:var(--border-active);line-height:1">${code}</div>
        <div style="font-size:var(--text-lg);color:var(--text-muted);margin-top:var(--space-4)">${msg}</div>
        <div style="margin-top:var(--space-8);display:flex;gap:var(--space-4);justify-content:center">
          <a href="lich-su.html" class="btn btn-secondary">← Lịch sử đặt bàn</a>
          <a href="index.html"   class="btn btn-ghost">Trang chủ</a>
        </div>
      </div>`;
  }

  // ── Main Render ─────────────────────────────────────────────
  _render() {
    const r = this.res;
    const st = r.trangThai;   // 0=pending, 1=confirmed, 2=occupied, 3=expired, -1=cancelled

    const statusCfg = {
      0: { label: 'Chờ xác nhận', badge: 'badge-pending',   icon: '⏳' },
      1: { label: 'Đã xác nhận',  badge: 'badge-confirmed', icon: '✅' },
      2: { label: 'Đang dùng',    badge: 'badge-reserved',  icon: '🍽️' },
      3: { label: 'Hết hạn',      badge: 'badge-reserved',  icon: '⏰' },
     '-1': { label: 'Đã hủy',      badge: 'badge-cancelled', icon: '✕'  },
      4: { label: 'Hoàn thành',   badge: 'badge-completed', icon: '🎉' },
    };
    const cfg = statusCfg[st] ?? statusCfg[0];

    // Timeline steps
    const isCancelled = st === -1;
    const isPending   = st === 0;
    const isConfirmed = st === 1;
    const isOccupied  = st === 2;
    const isCompleted = st === 4;
    const steps = isCancelled
      ? [
          { label: 'Đặt bàn',  done: true,  active: false, cancelled: false },
          { label: 'Đã hủy',   done: false, active: true,  cancelled: true  },
        ]
      : isCompleted
      ? [
          { label: 'Đặt bàn',    done: true,  active: false },
          { label: 'Chờ xác nhận', done: true,  active: false },
          { label: 'Đã xác nhận',  done: true,  active: false },
          { label: 'Thanh toán',   done: true,  active: false },
          { label: 'Hoàn thành',   done: true,  active: true  },
        ]
      : [
          { label: 'Đặt bàn',       done: true,                         active: false },
          { label: 'Chờ xác nhận',  done: isConfirmed || isOccupied,   active: isPending },
          { label: 'Đã xác nhận',   done: isOccupied,                  active: isConfirmed },
          { label: 'Thanh toán',    done: false,                        active: isOccupied },
        ];
    const timelineHTML = steps.map(s => `
      <div class="tl-step ${s.done ? 'done' : ''} ${s.active ? 'active' : ''} ${s.cancelled ? 'cancelled' : ''}">
        <div class="tl-dot">${s.done ? '✓' : s.cancelled ? '✕' : ''}</div>
        <div class="tl-label">${s.label}</div>
      </div>`).join('');


    // Dishes
    const dishesHTML = r.dishes.length
      ? r.dishes.map(d => {
          const imgSrc = d.hinhAnh ? getImageUrl(d.hinhAnh) : null;
          return `
            <div class="dish-item">
              <div class="dish-item__img">
                ${imgSrc
                  ? `<img src="${imgSrc}" alt="${d.tenMon}" onerror="this.parentNode.innerHTML='🍜'" />`
                  : '🍜'}
              </div>
              <div class="dish-item__info">
                <div class="dish-item__name">${d.tenMon}</div>
                <div class="dish-item__unit">${formatPrice(d.gia)} / phần</div>
              </div>
              <div class="dish-item__qty-col">
                <div class="qty-badge">${d.soLuong}</div>
              </div>
              <div class="dish-item__unit-price">${formatPrice(d.gia)} × ${d.soLuong}</div>
              <div class="dish-item__subtotal">${formatPrice(d.gia * d.soLuong)}</div>
            </div>`;
        }).join('')
      : `<div style="padding:var(--space-10);text-align:center;color:var(--text-muted)">
           <div style="font-size:2.5rem;opacity:.35;margin-bottom:var(--space-3)">🪑</div>
           <p>Đơn chỉ đặt giữ chỗ (chưa chọn món trước)</p>
         </div>`;

    // Cancel button — chỉ hiện khi đơn đang chờ xác nhận (st === 0), áp dụng cho cả admin lẫn user
    const cancelHTML = (st === 0) ? `
      <button class="btn btn-danger" id="rdc-cancel">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="12" cy="12" r="10"/>
          <line x1="15" y1="9" x2="9" y2="15"/>
          <line x1="9" y1="9" x2="15" y2="15"/>
        </svg>
        Hủy đặt bàn
      </button>` : '';

    // Breadcrumb
    const breadcrumbHTML = `
      <nav class="breadcrumb">
        <a href="index.html">Trang chủ</a>
        <span class="breadcrumb__sep">›</span>
        <a href="${this.isAdmin ? 'admin.html' : 'lich-su.html'}">${this.isAdmin ? 'Quản trị' : 'Lịch sử đặt bàn'}</a>
        <span class="breadcrumb__sep">›</span>
        <span class="breadcrumb__current">Đơn #${r.id}</span>
      </nav>`;

    // Order header
    const orderHeaderHTML = `
      <div class="order-header">
        <div class="order-header__top">
          <div>
            <div class="order-id-wrap">
              <span class="order-id-badge">ĐẶT BÀN #${String(r.id).padStart(5, '0')}</span>
            </div>
            <h1 class="order-title" style="margin-top:var(--space-3)">
              Bàn <em>${r.soBan}</em>
            </h1>
          </div>
          <div class="order-status-wrap">
            <span class="badge ${cfg.badge}" style="font-size:var(--text-sm);padding:var(--space-2) var(--space-5)">
              ${cfg.icon} ${cfg.label}
            </span>
            <span style="font-size:var(--text-xs);color:var(--text-muted)">${formatDate(r.ngayDat)}</span>
          </div>
        </div>

        <div class="order-info-grid">
          <div class="info-cell">
            <div class="info-cell__label">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/>
                <line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>
              </svg>
              Ngày đặt
            </div>
            <div class="info-cell__value">${formatDate(r.ngayDat)}</div>
          </div>
          <div class="info-cell">
            <div class="info-cell__label">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M20 9V7a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v2"/>
                <path d="M2 11v5a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-5a2 2 0 0 0-4 0v1H6v-1a2 2 0 0 0-4 0Z"/>
              </svg>
              Số bàn
            </div>
            <div class="info-cell__value">${r.soBan}</div>
          </div>
          <div class="info-cell">
            <div class="info-cell__label">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/>
                <line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/>
                <line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>
              </svg>
              Số món
            </div>
            <div class="info-cell__value">${r.itemCount} phần</div>
          </div>
          <div class="info-cell">
            <div class="info-cell__label">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="12" y1="1" x2="12" y2="23"/>
                <path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>
              </svg>
              Tổng tiền
            </div>
            <div class="info-cell__value info-cell__value--accent">${formatPrice(r.total)}</div>
          </div>
        </div>
      </div>`;

    // Timeline card
    const timelineCardHTML = `
      <div class="timeline-card">
        <div class="timeline-card__title">Tiến trình đơn hàng</div>
        <div class="timeline">${timelineHTML}</div>
      </div>`;

    // Dishes card
    const dishesCardHTML = `
      <div class="dishes-card">
        <div class="dishes-card__header">
          <h2 class="dishes-card__title">Danh sách món ăn</h2>
          <span class="dishes-card__count">${r.dishes.length} loại · ${r.itemCount} phần</span>
        </div>
        ${dishesHTML}
        <div class="dishes-footer">
          <div class="summary-row">
            <span class="summary-row__label">Tạm tính</span>
            <span class="summary-row__value" style="color:var(--text-secondary)">${formatPrice(r.total)}</span>
          </div>
          <div class="summary-row">
            <span class="summary-row__label">Phí dịch vụ</span>
            <span class="summary-row__value" style="color:var(--status-available)">Miễn phí</span>
          </div>
          <div class="summary-row summary-row--total">
            <span class="summary-row__label">Tổng thanh toán</span>
            <span class="summary-row__value">${formatPrice(r.total)}</span>
          </div>
        </div>
      </div>`;

    // Add more dishes & QR Payment buttons — hiện khi đơn đã xác nhận / đang dùng (TrangThai = 1 hoặc 2)
    const addMoreDishesHTML = (st === 1 || st === 2) ? `
      <button class="btn btn-outline" id="rdc-add-dishes">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
        </svg>
        Đặt thêm món
      </button>
      <button class="btn btn-primary" id="rdc-show-qr">
        💳 Mã QR thanh toán
      </button>` : '';

    // Action bar
    const actionBarHTML = `
      <div class="action-bar">
        <a href="${this.isAdmin ? 'admin.html' : 'lich-su.html'}" class="btn btn-ghost">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <line x1="19" y1="12" x2="5" y2="12"/>
            <polyline points="12 19 5 12 12 5"/>
          </svg>
          Quay lại
        </a>
        <div class="action-bar__right">
          ${addMoreDishesHTML}
          ${cancelHTML}
        </div>
      </div>`;

    // Assemble
    this.root.innerHTML = `
      <div style="max-width:900px;margin:0 auto;padding:0 var(--space-8)">
        ${breadcrumbHTML}
        ${orderHeaderHTML}
        ${timelineCardHTML}
        ${dishesCardHTML}
        ${actionBarHTML}
      </div>`;

    this._injectPrintInvoice();
    this._bindActions();
  }

  // ── Button handlers ─────────────────────────────────────────
  _bindActions() {
    document.getElementById('rdc-cancel')?.addEventListener('click', () => this._handleCancel());
    document.getElementById('rdc-add-dishes')?.addEventListener('click', () => this._openAddDishesModal());
    document.getElementById('rdc-show-qr')?.addEventListener('click', () => this._openQrPaymentModal());
  }

  _openQrPaymentModal() {
    const r = this.res;
    const vq = VIETQR_CONFIG;
    const addInfo = `Thanh toan don ${r.id}`;
    const qrUrl = buildVietQrUrl(r.total, addInfo);

    document.getElementById('rdc-qr-overlay')?.remove();
    const overlay = document.createElement('div');
    overlay.className = 'rdc-qr-overlay active';
    overlay.id = 'rdc-qr-overlay';
    overlay.innerHTML = `
      <div class="rdc-qr-modal" style="width:380px">
        <div class="rdc-qr-header">
          <span class="rdc-qr-title">💳 Thanh toán QR — Đơn #${r.id}</span>
          <button class="rdc-qr-close" id="rdc-qr-close" type="button">✕</button>
        </div>
        <div class="rdc-qr-body" style="padding:var(--space-6)">
          <div class="rdc-qr-label">Quét mã VietQR bằng ứng dụng Ngân hàng / Ví điện tử</div>
          <img class="rdc-qr-img" src="${qrUrl}" alt="VietQR Thanh toán" style="width:240px;height:auto;padding:8px" />
          <div class="rdc-qr-amount">${formatPrice(r.total)}</div>
          <div style="width:100%;font-size:var(--text-xs);color:var(--text-muted);display:flex;flex-direction:column;gap:4px;text-align:left;background:var(--bg-surface);padding:var(--space-3) var(--space-4);border-radius:var(--radius-md);border:1px solid var(--border-subtle)">
            <div style="display:flex;justify-content:space-between"><span>Ngân hàng:</span><strong style="color:var(--text-primary)">${vq.BANK_NAME}</strong></div>
            <div style="display:flex;justify-content:space-between"><span>Số tài khoản:</span><strong style="color:var(--text-primary);font-family:var(--font-mono)">${vq.ACCOUNT_NO}</strong></div>
            <div style="display:flex;justify-content:space-between"><span>Chủ TK:</span><strong style="color:var(--text-primary)">${vq.ACCOUNT_NAME}</strong></div>
            <div style="display:flex;justify-content:space-between"><span>Nội dung:</span><strong style="color:var(--accent-primary)">${addInfo}</strong></div>
          </div>
          <div style="display:flex;gap:var(--space-3);width:100%;justify-content:center;margin-top:var(--space-2)">
            <button class="btn btn-ghost btn-sm" id="rdc-qr-print" type="button">🖨️ In hóa đơn</button>
            ${this.isAdmin ? `<button class="btn btn-primary btn-sm" id="rdc-qr-confirm" type="button">✓ Xác nhận đã thu tiền</button>` : ''}
          </div>
        </div>
      </div>`;

    document.body.appendChild(overlay);
    const close = () => overlay.remove();
    document.getElementById('rdc-qr-close')?.addEventListener('click', close);
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
    document.getElementById('rdc-qr-print')?.addEventListener('click', () => window.print());
    document.getElementById('rdc-qr-confirm')?.addEventListener('click', async () => {
      if (!confirm(`Xác nhận đã nhận thanh toán cho đơn #${r.id}?`)) return;
      const btn = document.getElementById('rdc-qr-confirm');
      btn.disabled = true;
      btn.textContent = 'Đang xử lý…';
      try {
        await DatBanApi.confirmPayment(r.id);
        Toast.success('Đã xác nhận thanh toán và giải phóng bàn!');
        close();
        setTimeout(() => this.init(), 500);
      } catch (err) {
        Toast.error(err.message || 'Lỗi xác nhận thanh toán');
        btn.disabled = false;
        btn.textContent = '✓ Xác nhận đã thu tiền';
      }
    });
  }

  async _handleCancel() {
    if (!confirm(`Hủy đơn đặt bàn #${this.res.id}? Hành động này không thể hoàn tác.`)) return;

    const btn = document.getElementById('rdc-cancel');
    btn.disabled = true; btn.textContent = 'Đang hủy…';

    try {
      await DatBanApi.cancel(this.res.id);
      Toast.success('Đã hủy đặt bàn');
      setTimeout(() => this.init(), 600);
    } catch (err) {
      Toast.error(err.message || 'Không thể hủy đơn này');
      btn.disabled = false; btn.textContent = 'Hủy đặt bàn';
    }
  }

  // ── Add More Dishes Modal ────────────────────────────────────
  async _openAddDishesModal() {
    let menu = [];
    try {
      menu = await MonAnApi.getAll();
    } catch {
      Toast.error('Không tể tải danh sách món ăn');
      return;
    }

    const selected = {}; // { monAnId: qty }

    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay';
    overlay.id = 'add-dishes-overlay';
    overlay.innerHTML = `
      <div class="modal" id="add-dishes-modal" style="max-width:640px;width:95vw;max-height:90vh;display:flex;flex-direction:column">
        <div class="modal__header" style="padding:var(--space-5) var(--space-6);border-bottom:1px solid var(--border-subtle);display:flex;align-items:center;justify-content:space-between;flex-shrink:0">
          <div>
            <h3 style="font-size:var(--text-lg);font-weight:600;margin:0">Đặt thêm món</h3>
            <p style="font-size:var(--text-xs);color:var(--text-muted);margin:var(--space-1) 0 0">Bàn #${this.res.soBan} · Đơn #${this.res.id}</p>
          </div>
          <button class="modal__close" id="adm-close-btn">✕</button>
        </div>
        <div style="flex:1;overflow-y:auto;padding:var(--space-5) var(--space-6)" id="adm-menu-list">
          <div style="display:flex;flex-direction:column;gap:var(--space-3)">
            ${menu.map(m => {
              const id = m.id ?? m.Id ?? 0;
              const tenMon = m.tenMon ?? m.TenMon ?? '';
              const gia = m.gia ?? m.Gia ?? 0;
              const hinh = m.hinhAnh ?? m.HinhAnh ?? '';
              const imgSrc = hinh ? getImageUrl(hinh) : null;
              return `
              <div class="adm-item" data-id="${id}" data-name="${tenMon}" data-price="${gia}" style="display:flex;align-items:center;gap:var(--space-4);padding:var(--space-3);border:1px solid var(--border-subtle);border-radius:var(--radius-lg);cursor:pointer;transition:border-color .15s,box-shadow .15s">
                <div class="dish-item__img" style="width:56px;height:56px;flex-shrink:0;border-radius:var(--radius-md);overflow:hidden;background:var(--bg-tertiary);display:flex;align-items:center;justify-content:center;font-size:1.5rem">
                  ${imgSrc ? `<img src="${imgSrc}" alt="${tenMon}" style="width:100%;height:100%;object-fit:cover" onerror="this.parentElement.innerHTML='🍜'" />` : '🍜'}
                </div>
                <div style="flex:1;min-width:0">
                  <div style="font-weight:500;font-size:var(--text-sm);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${tenMon}</div>
                  <div style="font-family:var(--font-mono);font-weight:500;font-size:var(--text-sm);color:var(--accent-primary);margin-top:2px;font-variant-numeric:tabular-nums">${formatPrice(gia)}</div>
                </div>
                <div style="display:flex;align-items:center;gap:var(--space-2);flex-shrink:0" id="adm-ctrl-${id}">
                  <button class="adm-btn-dec" data-id="${id}" style="width:28px;height:28px;border-radius:50%;border:1px solid var(--border-active);background:transparent;color:var(--accent-primary);font-size:1rem;cursor:pointer;display:flex;align-items:center;justify-content:center">−</button>
                  <span class="adm-qty" id="adm-qty-${id}" data-id="${id}" style="min-width:24px;text-align:center;font-weight:600;font-size:var(--text-sm)">0</span>
                  <button class="adm-btn-inc" data-id="${id}" style="width:28px;height:28px;border-radius:50%;border:1px solid var(--accent-primary);background:var(--accent-primary);color:#fff;font-size:1rem;cursor:pointer;display:flex;align-items:center;justify-content:center">+</button>
                </div>
              </div>`;
            }).join('')}
          </div>
        </div>
        <div style="padding:var(--space-5) var(--space-6);border-top:1px solid var(--border-subtle);flex-shrink:0;background:var(--bg-secondary)">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--space-4)">
            <div>
              <div style="font-size:var(--text-xs);color:var(--text-muted)">Tổng thêm</div>
              <div id="adm-total" style="font-family:var(--font-mono);font-size:var(--text-xl);font-weight:600;color:var(--accent-primary);font-variant-numeric:tabular-nums">0đ</div>
            </div>
            <div style="display:flex;gap:var(--space-3)">
              <button class="btn btn-ghost" id="adm-cancel-btn">Hủy</button>
              <button class="btn btn-primary" id="adm-submit-btn" disabled>Đặt thêm</button>
            </div>
          </div>
        </div>
      </div>`;

    document.body.appendChild(overlay);

    const recalc = () => {
      const ids = Object.keys(selected).filter(k => selected[k] > 0);
      let total = 0;
      ids.forEach(id => {
        const el = document.getElementById(`adm-qty-${id}`);
        const priceEl = document.querySelector(`.adm-item[data-id="${id}"]`);
        const price = parseInt(priceEl?.dataset.price || '0', 10);
        if (el) el.textContent = selected[id];
        total += selected[id] * price;
      });
      document.getElementById('adm-total').textContent = formatPrice(total);
      document.getElementById('adm-submit-btn').disabled = ids.length === 0;
    };

    overlay.addEventListener('click', e => {
      const id = e.target.dataset.id;
      if (!id) return;
      if (e.target.classList.contains('adm-btn-inc')) {
        selected[id] = (selected[id] || 0) + 1;
        recalc();
      }
      if (e.target.classList.contains('adm-btn-dec')) {
        if ((selected[id] || 0) > 0) {
          selected[id]--;
          if (selected[id] === 0) delete selected[id];
          recalc();
        }
      }
    });

    const closeModal = () => { overlay.remove(); };

    document.getElementById('adm-close-btn').addEventListener('click', closeModal);
    document.getElementById('adm-cancel-btn').addEventListener('click', closeModal);
    overlay.addEventListener('click', e => { if (e.target === overlay) closeModal(); });

    document.getElementById('adm-submit-btn').addEventListener('click', async () => {
      const items = Object.entries(selected)
        .filter(([, qty]) => qty > 0)
        .map(([id, qty]) => ({ Id: parseInt(id, 10), Qty: qty }));

      if (!items.length) return;

      const btn = document.getElementById('adm-submit-btn');
      btn.disabled = true; btn.textContent = 'Đang xử lý…';

      try {
        await DatBanApi.datThemMon({ DatBanId: this.res.id, CartItems: items });
        Toast.success('Đã thêm món thành công!');
        closeModal();
        setTimeout(() => this.init(), 600);
      } catch (err) {
        Toast.error(err.message || 'Thêm món thất bại');
        btn.disabled = false; btn.textContent = 'Đặt thêm';
      }
    });
  }

  _injectPrintInvoice() {
    requestAnimationFrame(() => {
      const r = this.res;
      const now = new Date();

      const piMeta = document.getElementById('pi-meta');
      if (piMeta) piMeta.innerHTML =
        `Ngày: ${now.toLocaleDateString('vi-VN')} · Giờ: ${now.toLocaleTimeString('vi-VN')} · Bàn: ${r.soBan}`;

      const piCustomer = document.getElementById('pi-customer');
      if (piCustomer) piCustomer.innerHTML = `
        <div class="pi-customer-item"><span class="pi-customer-label">Khách hàng:</span> ${r.tenKhachHang}</div>
        <div class="pi-customer-item"><span class="pi-customer-label">SĐT:</span> ${r.soDienThoai}</div>
        <div class="pi-customer-item"><span class="pi-customer-label">Đơn số:</span> #${String(r.id).padStart(5, '0')}</div>`;

      const piTbody = document.getElementById('pi-tbody');
      if (piTbody) {
        piTbody.innerHTML = r.dishes.map((d, i) => `
          <tr>
            <td>${i + 1}</td>
            <td>${d.tenMon}</td>
            <td>${d.soLuong}</td>
            <td>${formatPrice(d.gia)}</td>
            <td>${formatPrice(d.gia * d.soLuong)}</td>
          </tr>`).join('');
      }

      const piTotal = document.getElementById('pi-total');
      if (piTotal) piTotal.innerHTML = `TỔNG CỘNG: <strong>${formatPrice(r.total)}</strong>`;

      const piQrSection = document.getElementById('pi-qr-section');
      if (piQrSection) {
        if (r.total > 0) {
          piQrSection.style.display = '';
          const piQrImg = document.getElementById('pi-qr-img');
          const piQrAmount = document.getElementById('pi-qr-amount');
          if (piQrImg) piQrImg.src = buildVietQrUrl(r.total, `Thanh toan don ${r.id}`);
          if (piQrAmount) piQrAmount.textContent = formatPrice(r.total);
        } else {
          piQrSection.style.display = 'none';
        }
      }
    });
  }
}
