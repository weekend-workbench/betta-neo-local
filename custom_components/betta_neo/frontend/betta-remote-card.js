// Betta Neo remote: forward/backward toggle until Stop, left/right turn while held.
// Served by the betta_neo integration; no Lovelace resource entry is needed.

const TURNS = { left: "mdi:rotate-left", right: "mdi:rotate-right" };

class BettaRemoteCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) throw new Error("Set entity: select.<betta>_remote_drive");
    this._config = { repeat_ms: 300, resend: true, ...config };
    this._held = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._update();
  }

  getCardSize() {
    return 5;
  }

  static getStubConfig(hass) {
    const id = Object.keys(hass.states).find(
      (e) => e.startsWith("select.") && e.endsWith("_remote_drive"),
    );
    return { entity: id || "select.betta_skimmer_remote_drive" };
  }

  disconnectedCallback() {
    this._release();
    document.removeEventListener("visibilitychange", this._onHidden);
  }

  connectedCallback() {
    this._onHidden = () => document.hidden && this._release();
    document.addEventListener("visibilitychange", this._onHidden);
  }

  _render() {
    this.innerHTML = `
      <ha-card>
        <style>
          .betta { padding: 16px; display: grid; gap: 12px; }
          .head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
          .title { font-size: 1.2em; font-weight: 500; }
          .status { color: var(--secondary-text-color); font-size: 0.9em; }
          .pad { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px;
                 max-width: 320px; width: 100%; margin: 0 auto; }
          .pad button { aspect-ratio: 1; border: none; border-radius: 16px; cursor: pointer;
                 background: var(--secondary-background-color); color: var(--primary-text-color);
                 display: flex; flex-direction: column; align-items: center; justify-content: center;
                 gap: 4px; font: inherit; font-size: 0.85em;
                 touch-action: none; user-select: none; -webkit-user-select: none;
                 -webkit-touch-callout: none; transition: background 0.1s, transform 0.05s; }
          .pad button ha-icon { --mdc-icon-size: 36px; pointer-events: none; }
          .pad button span { pointer-events: none; }
          .pad button.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
          .pad button.stop { background: var(--error-color, #db4437); color: #fff; }
          .pad button:active { transform: scale(0.96); }
          .pad button:disabled { opacity: 0.4; cursor: default; }
          .err { color: var(--error-color, #db4437); font-size: 0.9em; min-height: 1.2em; text-align: center; }
        </style>
        <div class="betta">
          <div class="head">
            <div class="title">${this._config.name || "Betta remote"}</div>
            <div class="status"></div>
          </div>
          <div class="pad">
            <div></div>
            <button data-drive="forward"><ha-icon icon="mdi:arrow-up-bold"></ha-icon><span>Forward</span></button>
            <div></div>
            <button data-turn="left"><ha-icon icon="${TURNS.left}"></ha-icon><span>Hold left</span></button>
            <button class="stop" data-drive="stop"><ha-icon icon="mdi:stop"></ha-icon><span>Stop</span></button>
            <button data-turn="right"><ha-icon icon="${TURNS.right}"></ha-icon><span>Hold right</span></button>
            <div></div>
            <button data-drive="backward"><ha-icon icon="mdi:arrow-down-bold"></ha-icon><span>Backward</span></button>
            <div></div>
          </div>
          <div class="err"></div>
        </div>
      </ha-card>`;

    this.querySelectorAll("[data-drive]").forEach((b) =>
      b.addEventListener("click", () => this._drive(b.dataset.drive)),
    );
    this.querySelectorAll("[data-turn]").forEach((b) => {
      const dir = b.dataset.turn;
      b.addEventListener("contextmenu", (e) => e.preventDefault());
      b.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        b.setPointerCapture(e.pointerId);
        this._press(dir, b);
      });
      for (const ev of ["pointerup", "pointercancel", "lostpointercapture"]) {
        b.addEventListener(ev, () => this._release());
      }
      b.addEventListener("keydown", (e) => {
        if ((e.key === " " || e.key === "Enter") && !e.repeat) {
          e.preventDefault();
          this._press(dir, b);
        }
      });
      b.addEventListener("keyup", () => this._release());
    });
    this._update();
  }

  _call(service, data) {
    const [domain, name] = service.split(".");
    return this._hass
      .callService(domain, name, data, { entity_id: this._config.entity })
      .then(() => this._error(""))
      .catch((err) => this._error(err.message || String(err)));
  }

  _error(text) {
    const el = this.querySelector(".err");
    if (el) el.textContent = text;
  }

  _drive(option) {
    const state = this._hass?.states[this._config.entity];
    // Pressing the active direction again stops, like the app.
    if (option !== "stop" && state?.state === option) option = "stop";
    this._call("select.select_option", { option });
  }

  _press(dir, button) {
    if (this._held) return;
    this._held = { dir, button };
    button.classList.add("on");
    const send = () =>
      this._call("betta_neo.turn", { direction: dir, resend: this._config.resend });
    send();
    if (this._config.repeat_ms > 0) {
      this._held.timer = setInterval(send, this._config.repeat_ms);
    }
  }

  _release() {
    if (!this._held) return;
    clearInterval(this._held.timer);
    this._held.button.classList.remove("on");
    this._held = null;
    this._call("betta_neo.turn", { direction: "stop" });
  }

  _update() {
    if (!this._hass || !this.querySelector(".pad")) return;
    const state = this._hass.states[this._config.entity];
    const status = this.querySelector(".status");
    const unavailable = !state || state.state === "unavailable" || state.state === "unknown";
    this.querySelectorAll(".pad button").forEach((b) => {
      b.disabled = unavailable && b.dataset.drive !== "stop";
      if (b.dataset.drive && b.dataset.drive !== "stop") {
        b.classList.toggle("on", state?.state === b.dataset.drive);
      }
    });
    if (!state) {
      status.textContent = `${this._config.entity} not found`;
    } else if (unavailable) {
      status.textContent = "Skimmer offline";
    } else {
      const limit = state.attributes.drive_time_limit;
      const turning = state.attributes.turning;
      status.textContent =
        (turning ? `Turning ${turning}` : state.state === "stop" ? "Stopped" : `Driving ${state.state}`) +
        (limit ? ` · ${limit}s limit` : " · no limit");
    }
  }
}

if (!customElements.get("betta-remote-card")) {
  customElements.define("betta-remote-card", BettaRemoteCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "betta-remote-card",
    name: "Betta remote",
    description: "Drive the Betta skimmer: forward/backward until Stop, hold to turn.",
  });
}
