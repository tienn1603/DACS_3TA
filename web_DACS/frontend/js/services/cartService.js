// ============================================================
//  3TA RESTAURANT — cartService.js
//  Quản lý giỏ món ăn đồng bộ qua localStorage giữa các trang
//  (Trang chủ, Thực đơn, Đặt bàn, Chatbot)
// ============================================================

const CART_STORAGE_KEY = 'tta_cart_v1';

class CartStore {
  constructor() {
    this._listeners = new Set();
    this._items = this._load();

    window.addEventListener('storage', (e) => {
      if (e.key === CART_STORAGE_KEY) {
        this._items = this._load();
        this._notify();
      }
    });
  }

  _load() {
    try {
      const raw = localStorage.getItem(CART_STORAGE_KEY);
      if (!raw) return new Map();
      const arr = JSON.parse(raw);
      if (!Array.isArray(arr)) return new Map();
      const map = new Map();
      for (const entry of arr) {
        const id = Number(entry?.item?.id ?? entry?.id);
        const qty = Number(entry?.qty ?? 1);
        if (id > 0 && qty > 0) {
          const item = entry.item ?? entry;
          map.set(id, {
            item: {
              id,
              tenMonAn: item.tenMonAn ?? item.tenMon ?? item.TenMon ?? '',
              gia: Number(item.gia ?? item.Gia ?? 0),
              hinhAnh: item.hinhAnh ?? item.HinhAnh ?? '',
              loai: item.loai ?? item.Loai ?? 'Food',
            },
            qty,
          });
        }
      }
      return map;
    } catch {
      return new Map();
    }
  }

  _persist() {
    const arr = [...this._items.values()];
    localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(arr));
    this._notify();
  }

  _notify() {
    for (const fn of this._listeners) {
      try { fn(this.getEntries()); } catch (err) { console.warn(err); }
    }
  }

  subscribe(fn) {
    this._listeners.add(fn);
    return () => this._listeners.delete(fn);
  }

  getEntries() {
    return [...this._items.values()];
  }

  getIds() {
    return [...this._items.keys()];
  }

  getCount() {
    return [...this._items.values()].reduce((sum, e) => sum + e.qty, 0);
  }

  getTotal() {
    return [...this._items.values()].reduce((sum, e) => sum + e.item.gia * e.qty, 0);
  }

  has(id) {
    return this._items.has(Number(id));
  }

  getQty(id) {
    return this._items.get(Number(id))?.qty ?? 0;
  }

  add(rawItem, addQty = 1) {
    const id = Number(rawItem.id ?? rawItem.Id);
    if (!id) return;
    if (this._items.has(id)) {
      this._items.get(id).qty += addQty;
    } else {
      this._items.set(id, {
        item: {
          id,
          tenMonAn: rawItem.tenMonAn ?? rawItem.tenMon ?? rawItem.TenMon ?? '',
          gia: Number(rawItem.gia ?? rawItem.Gia ?? 0),
          hinhAnh: rawItem.hinhAnh ?? rawItem.HinhAnh ?? '',
          loai: rawItem.loai ?? rawItem.Loai ?? 'Food',
        },
        qty: Math.max(1, addQty),
      });
    }
    this._persist();
  }

  changeQty(id, delta) {
    const numId = Number(id);
    const entry = this._items.get(numId);
    if (!entry) return;
    entry.qty += delta;
    if (entry.qty <= 0) {
      this._items.delete(numId);
    }
    this._persist();
  }

  remove(id) {
    this._items.delete(Number(id));
    this._persist();
  }

  clear() {
    this._items.clear();
    this._persist();
  }
}

export const Cart = new CartStore();
export default Cart;
