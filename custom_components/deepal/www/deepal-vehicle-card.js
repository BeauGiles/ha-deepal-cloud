/**
 * Deepal Vehicle Card — home screen inspired by the official Deepal app.
 *
 * Config:
 *   type: custom:deepal-vehicle-card
 *   entity: sensor.<car>_estimated_range   # any Deepal entity as anchor
 *   entities:                              # optional overrides
 *     range: sensor.xxx
 *     soc: sensor.xxx
 *     ...
 */
(() => {
  const CARD_TYPE = "deepal-vehicle-card";
  const CARD_VERSION = "1.0.0";

  /** @type {Array<{key: string, domain: string, slot: string}>} */
  const ENTITY_SLOTS = [
    { key: "drv_mileage", domain: "sensor", slot: "range" },
    { key: "soc", domain: "sensor", slot: "soc" },
    { key: "charge_status", domain: "sensor", slot: "chargeStatus" },
    { key: "charge_status", domain: "binary_sensor", slot: "charging" },
    { key: "last_updated_at", domain: "sensor", slot: "lastUpdated" },
    { key: "vehicle_image", domain: "image", slot: "image" },
    { key: "connect_status", domain: "binary_sensor", slot: "connected" },
    { key: "doors_lock", domain: "lock", slot: "lock" },
    { key: "windows_lower", domain: "button", slot: "windowsLower" },
    { key: "windows_raise", domain: "button", slot: "windowsRaise" },
    { key: "boot_open", domain: "button", slot: "bootOpen" },
    { key: "boot_close", domain: "button", slot: "bootClose" },
    { key: "flash_lights", domain: "button", slot: "flashLights" },
    { key: "honk_horn", domain: "button", slot: "honkHorn" },
    { key: "inside_temp", domain: "sensor", slot: "insideTemp" },
    { key: "cabin_climate", domain: "climate", slot: "climate" },
    { key: "remain_charge_time_hhmm", domain: "sensor", slot: "remainChargeTime" },
    { key: "any_window_open", domain: "binary_sensor", slot: "anyWindow" },
    { key: "trunk", domain: "binary_sensor", slot: "bootOpenState" },
  ];

  const SLOT_OVERRIDE_KEYS = {
    range: "range",
    soc: "soc",
    charge_status: "chargeStatus",
    charging: "charging",
    last_updated: "lastUpdated",
    last_updated_at: "lastUpdated",
    image: "image",
    vehicle_image: "image",
    connected: "connected",
    connect_status: "connected",
    lock: "lock",
    doors: "lock",
    windows_lower: "windowsLower",
    windows_raise: "windowsRaise",
    boot_open: "bootOpen",
    boot_close: "bootClose",
    flash_lights: "flashLights",
    honk_horn: "honkHorn",
    inside_temp: "insideTemp",
    climate: "climate",
    cabin_climate: "climate",
    remain_charge_time: "remainChargeTime",
    remain_charge_time_hhmm: "remainChargeTime",
    any_window: "anyWindow",
    any_window_open: "anyWindow",
    boot: "bootOpenState",
    trunk: "bootOpenState",
  };

  const STYLE = `
    :host {
      display: block;
      --deepal-bg: #f0f2f5;
      --deepal-card: #ffffff;
      --deepal-text: #111111;
      --deepal-subtext: #5a5a5c;
      --deepal-muted: #999999;
      --deepal-accent: #3c44ed;
      --deepal-battery: #4ed9c2;
      --deepal-radius: 22px;
      --deepal-shadow: 0 2px 12px rgba(15, 23, 42, 0.06);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      color: var(--deepal-text);
    }

    .wrap {
      background: linear-gradient(180deg, #f7f8fa 0%, var(--deepal-bg) 40%, #e8ecf1 100%);
      border-radius: var(--deepal-radius);
      padding: 20px 18px 18px;
      box-sizing: border-box;
      position: relative;
      overflow: hidden;
      min-height: 520px;
    }

    .metrics {
      padding: 0 4px 8px;
    }

    .range-row {
      display: flex;
      align-items: baseline;
      gap: 8px;
    }

    .range {
      font-size: 42px;
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1.1;
    }

    .range-unit {
      font-size: 20px;
      font-weight: 600;
      margin-left: 2px;
    }

    .bt-dot {
      width: 18px;
      height: 18px;
      color: var(--deepal-accent);
      opacity: 0.85;
    }

    .updated {
      margin-top: 6px;
      font-size: 13px;
      color: var(--deepal-subtext);
      display: flex;
      align-items: center;
      gap: 4px;
    }

    .status {
      margin-top: 4px;
      font-size: 14px;
      color: var(--deepal-muted);
      font-weight: 500;
    }

    .hero {
      display: flex;
      justify-content: center;
      align-items: center;
      min-height: 170px;
      margin: 4px 0 8px;
      position: relative;
    }

    .hero img {
      max-width: 100%;
      max-height: 200px;
      object-fit: contain;
      filter: drop-shadow(0 10px 18px rgba(15, 23, 42, 0.12));
      user-select: none;
      pointer-events: none;
    }

    .hero-placeholder {
      width: 72%;
      height: 120px;
      border-radius: 16px;
      background: rgba(255, 255, 255, 0.55);
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--deepal-muted);
      font-size: 13px;
    }

    .controls {
      background: var(--deepal-card);
      border-radius: var(--deepal-radius);
      box-shadow: var(--deepal-shadow);
      padding: 14px 14px 12px;
      margin-bottom: 12px;
    }

    .controls-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 14px;
      padding: 0 2px;
    }

    .controls-title {
      font-size: 15px;
      font-weight: 600;
    }

    .conn-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: #f3f4f6;
      border-radius: 999px;
      padding: 5px 10px;
      font-size: 12px;
      color: var(--deepal-subtext);
    }

    .conn-pill.on {
      color: var(--deepal-accent);
    }

    .conn-pill ha-icon {
      --mdc-icon-size: 14px;
      width: 14px;
      height: 14px;
    }

    .btn-row {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 10px;
    }

    .ctrl-btn {
      appearance: none;
      border: 1px solid #e5e7eb;
      background: #fff;
      border-radius: 999px;
      width: 100%;
      aspect-ratio: 1;
      display: flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
      transition: transform 0.12s ease, background 0.12s ease, border-color 0.12s ease;
      color: var(--deepal-text);
      padding: 0;
    }

    .ctrl-btn:hover {
      border-color: #cfd4dc;
    }

    .ctrl-btn:active {
      transform: scale(0.94);
      background: #f8fafc;
    }

    .ctrl-btn:disabled {
      opacity: 0.4;
      cursor: not-allowed;
      transform: none;
    }

    .ctrl-btn.busy {
      border-color: var(--deepal-accent);
    }

    .ctrl-btn.busy::after {
      content: "";
      position: absolute;
      width: 22px;
      height: 22px;
      border-radius: 50%;
      border: 2px solid #e5e7eb;
      border-top-color: var(--deepal-accent);
      animation: spin 0.8s linear infinite;
    }

    .ctrl-btn {
      position: relative;
    }

    .ctrl-btn.busy ha-icon {
      opacity: 0;
    }

    .ctrl-btn ha-icon {
      --mdc-icon-size: 26px;
      width: 26px;
      height: 26px;
    }

    @keyframes spin {
      to { transform: rotate(360deg); }
    }

    .tiles {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
    }

    .tile {
      background: var(--deepal-card);
      border-radius: var(--deepal-radius);
      box-shadow: var(--deepal-shadow);
      padding: 16px 16px 14px;
      min-height: 148px;
      box-sizing: border-box;
      cursor: pointer;
      display: flex;
      flex-direction: column;
      transition: transform 0.12s ease;
      border: none;
      text-align: left;
      width: 100%;
      color: inherit;
      font: inherit;
    }

    .tile:active {
      transform: scale(0.985);
    }

    .tile-title {
      font-size: 15px;
      font-weight: 600;
    }

    .tile-sub {
      margin-top: 4px;
      font-size: 13px;
      color: var(--deepal-subtext);
    }

    .tile-body {
      flex: 1;
      display: flex;
      align-items: flex-end;
      justify-content: center;
      padding-top: 8px;
    }

    .power-ring {
      width: 72px;
      height: 72px;
      border-radius: 50%;
      border: 3px solid #eceff3;
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--deepal-text);
      position: relative;
    }

    .power-ring::before {
      content: "";
      position: absolute;
      inset: -7px;
      border-radius: 50%;
      border: 2px solid #f1f3f6;
    }

    .power-ring ha-icon {
      --mdc-icon-size: 28px;
      width: 28px;
      height: 28px;
    }

    .power-ring.on {
      border-color: var(--deepal-accent);
      color: var(--deepal-accent);
    }

    .soc-wrap {
      position: relative;
      width: 84px;
      height: 84px;
    }

    .soc-wrap svg {
      width: 84px;
      height: 84px;
      transform: rotate(-90deg);
    }

    .soc-track {
      fill: none;
      stroke: #e8ecef;
      stroke-width: 7;
    }

    .soc-fill {
      fill: none;
      stroke: var(--deepal-battery);
      stroke-width: 7;
      stroke-linecap: round;
      transition: stroke-dashoffset 0.4s ease;
    }

    .soc-center {
      position: absolute;
      inset: 0;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 0;
      line-height: 1.1;
    }

    .soc-center ha-icon {
      --mdc-icon-size: 14px;
      width: 14px;
      height: 14px;
      color: var(--deepal-battery);
      margin-bottom: 2px;
    }

    .soc-pct {
      font-size: 16px;
      font-weight: 700;
    }

    .toast {
      position: absolute;
      left: 50%;
      bottom: 22px;
      transform: translateX(-50%) translateY(12px);
      background: rgba(17, 17, 17, 0.88);
      color: #fff;
      padding: 10px 16px;
      border-radius: 10px;
      font-size: 13px;
      opacity: 0;
      pointer-events: none;
      transition: opacity 0.2s ease, transform 0.2s ease;
      z-index: 5;
      white-space: nowrap;
      max-width: calc(100% - 40px);
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .toast.show {
      opacity: 1;
      transform: translateX(-50%) translateY(0);
    }

    .error {
      padding: 16px;
      color: var(--deepal-subtext);
      font-size: 14px;
    }
  `;

  function stateObj(hass, entityId) {
    if (!hass || !entityId) return null;
    return hass.states[entityId] || null;
  }

  function isUnavailable(state) {
    return !state || state.state === "unavailable" || state.state === "unknown";
  }

  function formatUpdated(state) {
    if (!state || isUnavailable(state)) return "Updated —";
    const raw = state.state;
    const date = new Date(raw);
    if (Number.isNaN(date.getTime())) {
      return `Updated on ${raw}`;
    }
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, "0");
    const d = String(date.getDate()).padStart(2, "0");
    const hh = String(date.getHours()).padStart(2, "0");
    const mm = String(date.getMinutes()).padStart(2, "0");
    return `Updated on ${y}-${m}-${d} ${hh}:${mm}`;
  }

  function formatTemp(state) {
    if (!state || isUnavailable(state)) return "Cabin —";
    const unit = state.attributes.unit_of_measurement || "°C";
    const num = Number(state.state);
    if (Number.isFinite(num)) {
      const shown = Number.isInteger(num) ? String(num) : num.toFixed(0);
      return `Cabin ${shown}${unit.includes("°") ? unit : ` ${unit}`}`;
    }
    return `Cabin ${state.state}${unit.includes("°") ? unit : ` ${unit}`}`;
  }

  function imageUrl(hass, entityId) {
    const state = stateObj(hass, entityId);
    if (!state || isUnavailable(state)) return null;
    const token = state.attributes.access_token;
    if (!token) return state.attributes.entity_picture || null;
    const ts = state.attributes.entity_picture
      ? ""
      : `&t=${encodeURIComponent(state.state)}`;
    return `/api/image_proxy/${entityId}?token=${token}${ts}`;
  }

  function fireEvent(node, type, detail = {}, bubbles = true, composed = true) {
    node.dispatchEvent(new CustomEvent(type, { detail, bubbles, composed }));
  }

  class DeepalVehicleCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      /** @type {any} */
      this._hass = null;
      /** @type {any} */
      this._config = null;
      /** @type {Record<string, string>} */
      this._entities = {};
      this._registryPromise = null;
      this._busy = null;
      this._toastTimer = null;
      this._holdTimer = null;
      this._holdFired = false;
    }

    static getStubConfig() {
      return { entity: "" };
    }

    static getConfigElement() {
      return document.createElement("deepal-vehicle-card-editor");
    }

    setConfig(config) {
      if (!config || typeof config !== "object") {
        throw new Error("Invalid configuration");
      }
      if (!config.entity && !(config.entities && Object.keys(config.entities).length)) {
        throw new Error("Set entity to any Deepal entity for this car");
      }
      this._config = { ...config };
      this._entities = {};
      this._registryPromise = null;
      this._render();
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (first || this._needsResolve()) {
        this._resolveEntities().then(() => this._render());
      } else {
        this._render();
      }
    }

    get hass() {
      return this._hass;
    }

    getCardSize() {
      return 8;
    }

    _needsResolve() {
      return !this._entities.range && !this._entities.soc && !!this._config;
    }

    async _resolveEntities() {
      if (!this._hass || !this._config) return;

      /** @type {Record<string, string>} */
      const resolved = {};
      const overrides = this._config.entities || {};
      for (const [rawKey, entityId] of Object.entries(overrides)) {
        const slot = SLOT_OVERRIDE_KEYS[rawKey] || rawKey;
        if (typeof entityId === "string" && entityId) {
          resolved[slot] = entityId;
        }
      }

      const anchor = this._config.entity;
      if (anchor) {
        try {
          if (!this._registryPromise) {
            this._registryPromise = this._hass.callWS({
              type: "config/entity_registry/list",
            });
          }
          const registry = await this._registryPromise;
          const anchorEntry = registry.find((item) => item.entity_id === anchor);
          if (anchorEntry && anchorEntry.device_id) {
            const siblings = registry.filter(
              (item) => item.device_id === anchorEntry.device_id
            );
            for (const spec of ENTITY_SLOTS) {
              if (resolved[spec.slot]) continue;
              const match = siblings.find((item) => {
                if (!item.entity_id.startsWith(`${spec.domain}.`)) return false;
                const uid = item.unique_id || "";
                return uid === spec.key || uid.endsWith(`_${spec.key}`);
              });
              if (match) {
                resolved[spec.slot] = match.entity_id;
              }
            }
          }
        } catch (err) {
          // eslint-disable-next-line no-console
          console.warn("deepal-vehicle-card: entity registry lookup failed", err);
        }

        // Fallback: if range wasn't filled, use the anchor when it is a sensor.
        if (!resolved.range && anchor.startsWith("sensor.")) {
          resolved.range = anchor;
        }
      }

      this._entities = resolved;
    }

    _showToast(message) {
      const toast = this.shadowRoot.querySelector(".toast");
      if (!toast) return;
      toast.textContent = message;
      toast.classList.add("show");
      clearTimeout(this._toastTimer);
      this._toastTimer = setTimeout(() => toast.classList.remove("show"), 2200);
    }

    _moreInfo(entityId) {
      if (!entityId) return;
      fireEvent(this, "hass-more-info", { entityId });
    }

    async _callService(domain, service, data) {
      if (!this._hass) return;
      await this._hass.callService(domain, service, data);
    }

    async _pressButton(entityId, label) {
      if (!entityId || this._busy) return;
      this._busy = entityId;
      this._render();
      try {
        await this._callService("button", "press", { entity_id: entityId });
        if (label) this._showToast(label);
      } catch (err) {
        this._showToast(err?.message || "Command failed");
      } finally {
        this._busy = null;
        this._render();
      }
    }

    async _toggleLock() {
      const entityId = this._entities.lock;
      const state = stateObj(this._hass, entityId);
      if (!entityId || !state || this._busy) return;
      this._busy = entityId;
      this._render();
      const locked = state.state === "locked";
      try {
        await this._callService("lock", locked ? "unlock" : "lock", {
          entity_id: entityId,
        });
        this._showToast(locked ? "Unlock requested." : "Lock requested.");
      } catch (err) {
        this._showToast(err?.message || "Lock command failed");
      } finally {
        this._busy = null;
        this._render();
      }
    }

    async _toggleWindows() {
      const anyOpen = stateObj(this._hass, this._entities.anyWindow);
      const open = anyOpen && anyOpen.state === "on";
      const entityId = open
        ? this._entities.windowsRaise
        : this._entities.windowsLower;
      await this._pressButton(
        entityId,
        open ? "Raising windows." : "Lowering windows."
      );
    }

    async _toggleBoot() {
      const bootState = stateObj(this._hass, this._entities.bootOpenState);
      const open = bootState && bootState.state === "on";
      const entityId = open ? this._entities.bootClose : this._entities.bootOpen;
      await this._pressButton(entityId, open ? "Closing boot." : "Opening boot.");
    }

    _bindControlHandlers(root) {
      const lockBtn = root.querySelector('[data-action="lock"]');
      if (lockBtn) {
        lockBtn.onclick = () => this._toggleLock();
      }
      const windowsBtn = root.querySelector('[data-action="windows"]');
      if (windowsBtn) {
        windowsBtn.onclick = () => this._toggleWindows();
      }
      const bootBtn = root.querySelector('[data-action="boot"]');
      if (bootBtn) {
        bootBtn.onclick = () => this._toggleBoot();
      }
      const findBtn = root.querySelector('[data-action="find"]');
      if (findBtn) {
        findBtn.onpointerdown = () => {
          this._holdFired = false;
          clearTimeout(this._holdTimer);
          this._holdTimer = setTimeout(async () => {
            this._holdFired = true;
            await this._pressButton(this._entities.honkHorn, "Horn requested.");
          }, 550);
        };
        const cancelHold = () => clearTimeout(this._holdTimer);
        findBtn.onpointerup = async (ev) => {
          cancelHold();
          if (this._holdFired) return;
          ev.preventDefault();
          await this._pressButton(
            this._entities.flashLights,
            "Flashing lights successful."
          );
        };
        findBtn.onpointerleave = cancelHold;
        findBtn.onpointercancel = cancelHold;
      }

      const tempTile = root.querySelector('[data-action="temp"]');
      if (tempTile) {
        tempTile.onclick = () =>
          this._moreInfo(this._entities.climate || this._entities.insideTemp);
      }
      const batteryTile = root.querySelector('[data-action="battery"]');
      if (batteryTile) {
        batteryTile.onclick = () =>
          this._moreInfo(this._entities.soc || this._entities.chargeStatus);
      }
    }

    _render() {
      if (!this._config) return;

      if (!this.shadowRoot.querySelector("style")) {
        const style = document.createElement("style");
        style.textContent = STYLE;
        this.shadowRoot.append(style);
        const container = document.createElement("div");
        container.className = "root";
        this.shadowRoot.append(container);
      }

      const root = this.shadowRoot.querySelector(".root");
      if (!this._hass) {
        root.innerHTML = `<div class="wrap"><div class="error">Waiting for Home Assistant…</div></div>`;
        return;
      }

      const rangeState = stateObj(this._hass, this._entities.range);
      const socState = stateObj(this._hass, this._entities.soc);
      const chargeStatus = stateObj(this._hass, this._entities.chargeStatus);
      const charging = stateObj(this._hass, this._entities.charging);
      const lastUpdated = stateObj(this._hass, this._entities.lastUpdated);
      const connected = stateObj(this._hass, this._entities.connected);
      const insideTemp = stateObj(this._hass, this._entities.insideTemp);
      const climate = stateObj(this._hass, this._entities.climate);
      const remain = stateObj(this._hass, this._entities.remainChargeTime);
      const lock = stateObj(this._hass, this._entities.lock);

      const rangeValue =
        rangeState && !isUnavailable(rangeState)
          ? String(Math.round(Number(rangeState.state)) || rangeState.state)
          : "—";
      const rangeUnit =
        (rangeState && rangeState.attributes.unit_of_measurement) || "km";

      let statusText = "";
      if (chargeStatus && !isUnavailable(chargeStatus)) {
        statusText = chargeStatus.state;
      } else if (charging && charging.state === "on") {
        statusText = "Charging";
      }

      const soc = socState && !isUnavailable(socState) ? Number(socState.state) : NaN;
      const socPct = Number.isFinite(soc) ? Math.max(0, Math.min(100, soc)) : 0;
      const radius = 34;
      const circumference = 2 * Math.PI * radius;
      const dashOffset = circumference * (1 - socPct / 100);

      const climateOn =
        climate &&
        !isUnavailable(climate) &&
        !["off", "unavailable", "unknown"].includes(climate.state);

      let batterySub = "Battery";
      if (charging && charging.state === "on") {
        if (remain && !isUnavailable(remain) && remain.state) {
          batterySub = `Remaining ${remain.state}`;
        } else {
          batterySub = "Charging";
        }
      } else if (chargeStatus && !isUnavailable(chargeStatus)) {
        batterySub = chargeStatus.state;
      }

      const img = imageUrl(this._hass, this._entities.image);
      const connectedOn = connected && connected.state === "on";
      const locked = lock && lock.state === "locked";

      const busyClass = (...entityIds) =>
        entityIds.some((entityId) => entityId && this._busy === entityId)
          ? " busy"
          : "";

      root.innerHTML = `
        <div class="wrap">
          <div class="metrics">
            <div class="range-row">
              <div class="range">${rangeValue}<span class="range-unit">${rangeUnit}</span></div>
              ${
                connected
                  ? `<ha-icon class="bt-dot" icon="${
                      connectedOn ? "mdi:bluetooth" : "mdi:bluetooth-off"
                    }"></ha-icon>`
                  : ""
              }
            </div>
            <div class="updated">${formatUpdated(lastUpdated)}</div>
            ${statusText ? `<div class="status">${statusText}</div>` : ""}
          </div>

          <div class="hero">
            ${
              img
                ? `<img src="${img}" alt="Vehicle" />`
                : `<div class="hero-placeholder">Vehicle image</div>`
            }
          </div>

          <div class="controls">
            <div class="controls-head">
              <div class="controls-title">Vehicle control</div>
              <div class="conn-pill ${connectedOn ? "on" : ""}">
                <ha-icon icon="mdi:signal"></ha-icon>
                <ha-icon icon="${connectedOn ? "mdi:bluetooth" : "mdi:bluetooth-off"}"></ha-icon>
              </div>
            </div>
            <div class="btn-row">
              <button class="ctrl-btn${busyClass(this._entities.lock)}" data-action="lock" ${
                this._entities.lock ? "" : "disabled"
              } title="Lock / unlock">
                <ha-icon icon="${locked ? "mdi:lock" : "mdi:lock-open-variant"}"></ha-icon>
              </button>
              <button class="ctrl-btn${busyClass(
                this._entities.windowsLower,
                this._entities.windowsRaise
              )}" data-action="windows" ${
                this._entities.windowsLower || this._entities.windowsRaise
                  ? ""
                  : "disabled"
              } title="Windows">
                <ha-icon icon="mdi:car-door"></ha-icon>
              </button>
              <button class="ctrl-btn${busyClass(
                this._entities.bootOpen,
                this._entities.bootClose
              )}" data-action="boot" ${
                this._entities.bootOpen || this._entities.bootClose ? "" : "disabled"
              } title="Boot">
                <ha-icon icon="mdi:car-back"></ha-icon>
              </button>
              <button class="ctrl-btn${busyClass(
                this._entities.flashLights,
                this._entities.honkHorn
              )}" data-action="find" ${
                this._entities.flashLights || this._entities.honkHorn
                  ? ""
                  : "disabled"
              } title="Flash lights (hold for horn)">
                <ha-icon icon="mdi:car-parking-lights"></ha-icon>
              </button>
            </div>
          </div>

          <div class="tiles">
            <button class="tile" data-action="temp" type="button">
              <div class="tile-title">Temperature</div>
              <div class="tile-sub">${formatTemp(insideTemp)}</div>
              <div class="tile-body">
                <div class="power-ring ${climateOn ? "on" : ""}">
                  <ha-icon icon="mdi:power"></ha-icon>
                </div>
              </div>
            </button>
            <button class="tile" data-action="battery" type="button">
              <div class="tile-title">Battery</div>
              <div class="tile-sub">${batterySub}</div>
              <div class="tile-body">
                <div class="soc-wrap">
                  <svg viewBox="0 0 84 84" aria-hidden="true">
                    <circle class="soc-track" cx="42" cy="42" r="${radius}"></circle>
                    <circle class="soc-fill" cx="42" cy="42" r="${radius}"
                      stroke-dasharray="${circumference}"
                      stroke-dashoffset="${dashOffset}"></circle>
                  </svg>
                  <div class="soc-center">
                    ${
                      charging && charging.state === "on"
                        ? `<ha-icon icon="mdi:lightning-bolt"></ha-icon>`
                        : ""
                    }
                    <div class="soc-pct">${
                      Number.isFinite(soc) ? `${Math.round(soc)}%` : "—"
                    }</div>
                  </div>
                </div>
              </div>
            </button>
          </div>

          <div class="toast"></div>
        </div>
      `;

      this._bindControlHandlers(root);
    }
  }

  class DeepalVehicleCardEditor extends HTMLElement {
    constructor() {
      super();
      this._config = {};
      this._hass = null;
    }

    setConfig(config) {
      this._config = { ...config };
      this._render();
    }

    set hass(hass) {
      this._hass = hass;
      this._render();
    }

    _render() {
      if (!this._hass) return;
      if (!customElements.get("ha-form")) {
        // Wait until HA form element exists (loaded with more-info / editor).
        customElements.whenDefined("ha-form").then(() => this._render());
        // Minimal fallback while waiting.
        if (!this.querySelector("ha-entity-picker") && !this.querySelector("ha-form")) {
          this.innerHTML = `
            <div style="padding:8px 0;font-family:var(--paper-font-body1_-_font-family, inherit);">
              <label style="display:block;margin-bottom:6px;">Anchor entity</label>
              <input id="entity" style="width:100%;padding:8px;box-sizing:border-box;"
                value="${this._config.entity || ""}"
                placeholder="sensor.my_car_estimated_range" />
            </div>
          `;
          const input = this.querySelector("#entity");
          input.onchange = () => {
            this._config = { ...this._config, entity: input.value.trim() };
            fireEvent(this, "config-changed", { config: this._config });
          };
        }
        return;
      }

      if (!this._form) {
        this.innerHTML = "";
        this._form = document.createElement("ha-form");
        this._form.addEventListener("value-changed", (ev) => {
          ev.stopPropagation();
          this._config = { ...this._config, ...ev.detail.value };
          fireEvent(this, "config-changed", { config: this._config });
        });
        this.append(this._form);
      }
      this._form.hass = this._hass;
      this._form.data = { entity: this._config.entity || "" };
      this._form.schema = [
        {
          name: "entity",
          required: true,
          selector: { entity: { integration: "deepal" } },
        },
      ];
      this._form.computeLabel = (schema) =>
        schema.name === "entity" ? "Deepal entity (anchor)" : schema.name;
    }
  }

  if (!customElements.get(CARD_TYPE)) {
    customElements.define(CARD_TYPE, DeepalVehicleCard);
  }
  if (!customElements.get("deepal-vehicle-card-editor")) {
    customElements.define("deepal-vehicle-card-editor", DeepalVehicleCardEditor);
  }

  window.customCards = window.customCards || [];
  if (!window.customCards.some((card) => card.type === CARD_TYPE)) {
    window.customCards.push({
      type: CARD_TYPE,
      name: "Deepal Vehicle Card",
      description:
        "Deepal app-style home card: range, vehicle image, controls, temperature and battery.",
      preview: true,
      documentationURL:
        "https://github.com/BeauGiles/ha-deepal-cloud/blob/main/docs/dashboard-card.md",
    });
  }

  // Helpful for debugging after upgrades.
  // eslint-disable-next-line no-console
  console.info(
    `%c DEEPAL-VEHICLE-CARD %c ${CARD_VERSION} `,
    "background:#111;color:#4ed9c2;font-weight:700;padding:2px 4px;",
    "background:#4ed9c2;color:#111;font-weight:700;padding:2px 4px;"
  );
})();
