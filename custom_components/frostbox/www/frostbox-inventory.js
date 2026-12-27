const quantityFormat = new Intl.NumberFormat("da-DK", {maximumFractionDigits: 6});

class FrostBoxInventoryCard extends HTMLElement {
  setConfig(config) {
    this.config = config;
    this.syncStamp = undefined;
    if (!this.card) this.build();
    if (this._hass) this.refresh();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this.card) return;
    const target = this.config.config_entry_id ?? this.data?.config_entry_id;
    const state = Object.values(hass.states).find(entity =>
      entity.entity_id.startsWith("sensor.") &&
      entity.attributes.frostbox_online !== undefined &&
      (!target || entity.attributes.config_entry_id === target)
    );
    const stamp = state
      ? `${state.entity_id}:${state.state}:${state.attributes.frostbox_online}`
      : "waiting";
    if (this.syncStamp !== stamp) {
      this.syncStamp = stamp;
      this.refresh();
    }
  }

  getCardSize() {
    return 7;
  }

  build() {
    const root = this.attachShadow({mode: "open"});
    root.innerHTML = `
      <style>
        ha-card { padding: 18px; }
        h2 { font-size: 1.3rem; margin: 0 0 6px; }
        p { margin: 8px 0; }
        .muted, small { color: var(--secondary-text-color); }
        .filters, .fields, .buttons { display: flex; flex-wrap: wrap; gap: 10px; align-items: end; }
        .filters { margin: 14px 0; }
        label { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
        .grow { flex: 1 1 185px; }
        input, select, button { font: inherit; color: var(--primary-text-color); box-sizing: border-box; }
        input, select { background: var(--card-background-color); border: 1px solid var(--divider-color);
          border-radius: 6px; padding: 8px; min-height: 36px; max-width: 100%; }
        button { border: 1px solid var(--divider-color); border-radius: 8px; padding: 8px 12px;
          background: var(--card-background-color); cursor: pointer; }
        button.primary { background: var(--primary-color); color: var(--text-primary-color); }
        button:disabled { opacity: .5; cursor: default; }
        .list { margin: 12px 0; max-height: 360px; overflow: auto; }
        .row { display: grid; grid-template-columns: minmax(0, 1fr) max-content; gap: 8px;
          padding: 10px 0; border-top: 1px solid var(--divider-color); align-items: center; }
        .row small { display: block; margin-top: 4px; }
        .row button { grid-column: 2; }
        .row strong { overflow-wrap: anywhere; }
        details { border-top: 1px solid var(--divider-color); padding-top: 12px; }
        summary { cursor: pointer; }
        form { margin-top: 12px; display: grid; gap: 12px; }
        [hidden] { display: none !important; }
        dialog { color: var(--primary-text-color); background: var(--card-background-color);
          border: 1px solid var(--divider-color); border-radius: 12px; width: min(390px, 85vw); }
        dialog::backdrop { background: rgba(0, 0, 0, .45); }
        #message { color: var(--secondary-text-color); }
        #message[data-error] { color: var(--error-color); }
      </style>
      <ha-card>
        <h2>FrostBox-lager</h2>
        <p id="sync" class="muted" role="status">Henter FrostBox …</p>
        <div class="filters">
          <label>Lagertype<select id="type">
            <option value="freezer">Fryser</option><option value="pantry">Skab</option>
            <option value="fridge">Køleskab</option>
          </select></label>
          <label class="grow">Søg på lager<input id="search" type="search"></label>
        </div>
        <div id="rows" class="list" aria-label="Lagerbeholdning"></div>
        <details id="add" hidden>
          <summary>Læg på lager</summary>
          <form id="add-form">
            <div class="fields">
              <label class="grow">Varenavn eller stregkode<input name="name" maxlength="250" required></label>
              <button id="find" type="button">Find produkt</button>
            </div>
            <label id="product-field" hidden>Produktmatch<select id="products"></select></label>
            <label>Placering<select name="location_id" required></select></label>
            <div class="fields">
              <label>Mængde<input name="quantity" type="number" step="any" min="0.000001" value="1" required></label>
              <label>Enhed<input name="unit" maxlength="40" value="stk" required size="8"></label>
              <label>Bedst før<input name="best_before" type="date"></label>
              <label id="frozen-field">Indfrysningsdato<input name="frozen_on" type="date"></label>
            </div>
            <div><button id="save" class="primary" type="submit">Gem vare</button></div>
          </form>
        </details>
        <p id="message" aria-live="polite"></p>
        <dialog id="remove">
          <h2>Tag fra lager</h2>
          <p id="line"></p>
          <form id="remove-form">
            <label>Mængde<input name="quantity" type="number" step="any" min="0.000001" required></label>
            <label>Årsag<input name="reason" value="Forbrugt" maxlength="250" required></label>
            <div class="buttons">
              <button type="button" id="cancel">Annuller</button>
              <button type="button" id="remove-all">Tag hele beholdningen</button>
              <button class="primary" type="submit" id="remove-amount">Tag mængden</button>
            </div>
            <p id="remove-message" role="status"></p>
          </form>
        </dialog>
      </ha-card>`;
    this.card = root.querySelector("ha-card");
    const el = (id) => root.getElementById(id);
    this.ui = Object.fromEntries([
      "sync", "type", "search", "rows", "add", "add-form", "find", "product-field", "products",
      "frozen-field", "save", "message", "remove", "line", "remove-form", "cancel",
      "remove-all", "remove-amount", "remove-message",
    ].map(id => [id, el(id)]));
    this.selectedProduct = null;
    this.ui.type.addEventListener("change", () => this.update());
    this.ui.search.addEventListener("input", () => this.renderRows());
    this.ui["add-form"].elements.name.addEventListener("input", () => this.resetProducts());
    this.ui.find.addEventListener("click", () => this.findProducts());
    this.ui.products.addEventListener("change", () => this.selectProduct());
    this.ui["add-form"].addEventListener("submit", event => {
      event.preventDefault();
      this.addItem();
    });
    this.ui["remove-form"].addEventListener("submit", event => {
      event.preventDefault();
      this.removeItem(false);
    });
    this.ui["remove-all"].addEventListener("click", () => this.removeItem(true));
    this.ui.cancel.addEventListener("click", () => this.ui.remove.close());
  }

  async refresh() {
    const sequence = (this.refreshSequence ?? 0) + 1;
    this.refreshSequence = sequence;
    try {
      const data = await this._hass.callWS({
        type: "frostbox/inventory",
        config_entry_id: this.config.config_entry_id,
      });
      if (sequence !== this.refreshSequence) return;
      this.data = data;
      this.update();
    } catch (error) {
      if (sequence !== this.refreshSequence) return;
      this.data = null;
      this.update();
      this.ui.sync.textContent = error.message || "FrostBox er utilgængelig.";
    }
  }

  update() {
    const data = this.data;
    if (data) {
      const stamp = new Date(data.last_sync).toLocaleString("da-DK", {dateStyle: "short", timeStyle: "short"});
      this.ui.sync.textContent = `${data.online ? "" : "FrostBox er offline. "}Sidst synkroniseret ${stamp}`;
    }
    this.ui.add.hidden = !data?.can_add;
    this.ui.save.disabled = !data?.online || this.busy;
    this.ui.find.disabled = !data?.online || this.busy;
    this.ui["remove-amount"].disabled = !data?.online || this.busy;
    this.ui["remove-all"].disabled = !data?.online || this.busy || this.selectedLine?.quantity <= 0;
    this.renderRows();
    const type = this.ui.type.value;
    const locations = (data?.locations ?? []).filter(location => location.stock_type === type);
    const selector = this.ui["add-form"].elements.location_id;
    const selected = selector.value;
    selector.replaceChildren(...locations.map(location =>
      new Option(`${location.name} / ${location.section}`, location.id)
    ));
    if (locations.some(location => location.id === selected)) selector.value = selected;
    this.ui["frozen-field"].hidden = type !== "freezer";
  }

  renderRows() {
    const filter = this.ui.search.value.trim().toLocaleLowerCase("da");
    const rows = (this.data?.items ?? []).filter(item =>
      item.stock_type === this.ui.type.value &&
      [item.name, item.location, item.barcode ?? ""].some(value => value.toLocaleLowerCase("da").includes(filter))
    );
    rows.sort((a, b) => a.name.localeCompare(b.name, "da") || (a.best_before ?? "9999").localeCompare(b.best_before ?? "9999"));
    this.ui.rows.replaceChildren();
    if (!rows.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = this.data ? "Ingen varer fundet." : "Afventer lagerdata.";
      this.ui.rows.append(empty);
    }
    for (const item of rows) {
      const row = document.createElement("div");
      row.className = "row";
      const label = document.createElement("div");
      const title = document.createElement("strong");
      const caption = document.createElement("small");
      title.textContent = item.name;
      caption.textContent = [item.location, item.best_before && `Bedst før ${item.best_before}`,
        item.reserved && "Reserveret til madplan", item.reserved_quantity > 0 &&
          `${quantityFormat.format(item.reserved_quantity)} ${item.unit} reserveret`].filter(Boolean).join(" · ");
      label.append(title, caption);
      const quantity = document.createElement("span");
      quantity.textContent = `${quantityFormat.format(item.quantity)} ${item.unit}`;
      row.append(label, quantity);
      if (this.data.can_remove && item.quantity > 0) {
        const button = document.createElement("button");
        button.textContent = "Tag fra lager";
        button.disabled = !this.data.online || this.busy || item.reserved || item.reserved_quantity >= item.quantity;
        button.addEventListener("click", () => this.showRemove(item));
        row.append(button);
      }
      this.ui.rows.append(row);
    }
  }

  resetProducts() {
    this.selectedProduct = null;
    this.productMatches = [];
    this.ui["product-field"].hidden = true;
  }

  async findProducts() {
    const form = this.ui["add-form"];
    const query = form.elements.name.value.trim();
    if (!query) return form.elements.name.reportValidity();
    try {
      const result = await this._hass.callWS({
        type: "frostbox/products", query,
        config_entry_id: this.data.config_entry_id,
      });
      if (form.elements.name.value.trim() !== query) return;
      this.productMatches = result.products;
      const options = result.products.map(product =>
        new Option(`${product.name} · ${product.barcode}`, product.id)
      );
      this.ui.products.replaceChildren(new Option("Brug indtastet varenavn", ""), ...options);
      this.ui["product-field"].hidden = options.length === 0;
      this.message(options.length ? "" : "Intet produktmatch. Du kan gemme varen med dit eget navn.");
    } catch (error) {
      this.message(error.message || "Produktsøgningen mislykkedes.", true);
    }
  }

  selectProduct() {
    this.selectedProduct = this.productMatches.find(product => product.id === this.ui.products.value);
    if (this.selectedProduct) this.ui["add-form"].elements.unit.value = this.selectedProduct.unit;
  }

  showRemove(item) {
    this.selectedLine = item;
    const form = this.ui["remove-form"];
    const available = item.quantity - item.reserved_quantity;
    form.elements.quantity.max = available;
    form.elements.quantity.value = Math.min(1, available);
    form.elements.reason.value = "Forbrugt";
    this.ui.line.textContent = `${item.name} · ${item.location} · ${quantityFormat.format(item.quantity)} ${item.unit}`;
    this.ui["remove-message"].textContent = "";
    this.ui["remove-all"].hidden = item.reserved_quantity > 0;
    this.ui.remove.showModal();
  }

  async addItem() {
    const form = this.ui["add-form"];
    const fields = Object.fromEntries(new FormData(form));
    const payload = {
      name: fields.name.trim(), quantity: Number(fields.quantity), location_id: fields.location_id,
      unit: fields.unit.trim(),
    };
    if (this.selectedProduct) payload.product_id = this.selectedProduct.id;
    if (fields.best_before) payload.best_before = fields.best_before;
    if (fields.frozen_on && this.ui.type.value === "freezer") payload.frozen_on = fields.frozen_on;
    if (await this.save("add_inventory", payload)) {
      form.reset();
      this.resetProducts();
    }
  }

  async removeItem(entire) {
    const item = this.selectedLine;
    const form = this.ui["remove-form"];
    if (!form.elements.reason.reportValidity()) return;
    const amount = entire ? item.quantity : Number(form.elements.quantity.value);
    if (amount === item.quantity && !window.confirm(
      `Tag hele beholdningen af ${item.name} fra ${item.location} (${quantityFormat.format(amount)} ${item.unit})?`
    )) return;
    if (await this.save("remove_inventory", {
      item_id: item.id, version: item.version, quantity: amount,
      reason: form.elements.reason.value.trim(),
    })) {
      this.ui.remove.close();
    } else {
      const updated = this.data?.items.find(row => row.id === item.id);
      if (!updated || updated.version !== item.version) this.ui.remove.close();
    }
  }

  async save(service, payload) {
    if (this.busy || !this.data?.online) return false;
    const fingerprint = JSON.stringify([service, this.data.config_entry_id, payload]);
    if (this.pending?.fingerprint !== fingerprint) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      this.pending = {fingerprint, id: Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("")};
    }
    this.busy = true;
    this.update();
    this.message("Gemmer i FrostBox …");
    try {
      const result = await this._hass.callWS({
        type: "call_service", domain: "frostbox", service, return_response: true,
        service_data: {...payload, config_entry_id: this.data.config_entry_id, request_id: this.pending.id},
      });
      const item = result.response?.item;
      this.pending = null;
      this.message(item
        ? `${item.name} · ${quantityFormat.format(item.quantity)} ${item.unit} på lager`
        : "Gemt i FrostBox.");
      return true;
    } catch (error) {
      const message = error.message || "Handlingen kunne ikke bekræftes.";
      this.message(message, true);
      this.ui["remove-message"].textContent = message;
      await this.refresh();
      return false;
    } finally {
      this.busy = false;
      this.update();
    }
  }

  message(text, error = false) {
    this.ui.message.textContent = text;
    this.ui.message.toggleAttribute("data-error", error);
  }
}

if (!customElements.get("frostbox-inventory")) {
  customElements.define("frostbox-inventory", FrostBoxInventoryCard);
  window.customCards = window.customCards ?? [];
  window.customCards.push({type: "frostbox-inventory", name: "FrostBox-lager"});
}
