// The sidebar page: the backups the car has sent, as on the Kilowatch server's page.
class KilowatchPanel extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    if (!this.shadowRoot) this._build();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  connectedCallback() {
    if (this._hass) this._load();
    this._timer = setInterval(() => this._load(), 30000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  _build() {
    this.attachShadow({ mode: "open" }).innerHTML = `
      <style>
        :host { display:block; min-height:100%; background:var(--primary-background-color);
                color:var(--primary-text-color); font-family:var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
        header { display:flex; align-items:center; gap:8px; height:56px; padding:0 12px; font-size:20px;
                 background:var(--app-header-background-color); color:var(--app-header-text-color); }
        .card { max-width:600px; margin:16px auto; padding:16px; background:var(--card-background-color);
                border-radius:var(--ha-card-border-radius,12px); border:1px solid var(--divider-color); }
        h2 { margin:0 0 4px; font-size:18px; font-weight:500; }
        p { color:var(--secondary-text-color); font-size:14px; }
        .row { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:10px 0;
               border-top:1px solid var(--divider-color); }
        .row small { color:var(--secondary-text-color); margin-left:8px; }
        button { font:inherit; font-weight:500; background:none; border:0; cursor:pointer;
                 color:var(--primary-color); padding:6px 8px; }
        #delete { color:var(--error-color); margin-top:8px; padding-left:0; }
        header img { width:32px; height:32px; }
        footer { max-width:600px; margin:0 auto; padding:0 16px 16px; text-align:center; font-size:13px;
                 color:var(--secondary-text-color); }
        a { color:var(--primary-color); }
        #error { color:var(--error-color); }
      </style>
      <header><span id="menu"></span><img src="/api/kilowatch/icon.png" alt="">Kilowatch</header>
      <div class="card">
        <h2>Backups</h2>
        <p>The car sends one about once a day when something changed. To put one back, on the car:
           Kilowatch &rsaquo; Settings &rsaquo; Backup.</p>
        <p id="error"></p>
        <div id="list"></div>
        <button id="delete" hidden>Delete all backups</button>
      </div>
      <footer>
        Kilowatch is made by Nicholas Torkos
        (<a href="https://github.com/zpoon" target="_blank" rel="noreferrer">zpoon</a>).
        This integration is by Nodiaque.
      </footer>`;
    this._menu = document.createElement("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this.shadowRoot.getElementById("menu").append(this._menu);
    this.shadowRoot.getElementById("delete").onclick = () => this._deleteAll();
    this._load();
  }

  async _run(work) {
    const error = this.shadowRoot.getElementById("error");
    try {
      await work();
      error.textContent = "";
    } catch (e) {
      error.textContent = e.message || "Something went wrong";
    }
  }

  _load() {
    return this._run(async () => {
      const { backups } = await this._hass.callWS({ type: "kilowatch/backups" });
      const list = this.shadowRoot.getElementById("list");
      list.replaceChildren(...backups.map((b) => this._row(b)));
      if (!backups.length) list.textContent = "No backup yet.";
      this.shadowRoot.getElementById("delete").hidden = !backups.length;
    });
  }

  _row(backup) {
    const row = document.createElement("div");
    row.className = "row";
    const when = document.createElement("span");
    when.textContent = new Date(backup.created).toLocaleString(this._hass.language,
      { dateStyle: "medium", timeStyle: "short" });
    const size = document.createElement("small");
    size.textContent = `${backup.car} \u00b7 ${Math.max(1, Math.round(backup.size / 1024))} KB`;
    when.append(size);
    const download = document.createElement("button");
    download.textContent = "Download";
    download.onclick = () => this._download(backup.id);
    row.append(when, download);
    return row;
  }

  _download(id) {
    return this._run(async () => {
      // a short-lived signed link: a plain link carries no Home Assistant login
      const { path } = await this._hass.callWS(
        { type: "auth/sign_path", path: `/api/kilowatch/download/${id}` });
      const link = document.createElement("a");
      link.href = path;
      link.download = "";
      this.shadowRoot.append(link);
      link.click();
      link.remove();
    });
  }

  async _deleteAll() {
    if (!confirm("Delete every backup of every car in Home Assistant?")) return;
    await this._run(() => this._hass.callWS({ type: "kilowatch/delete_backups" }));
    await this._load();
  }
}
customElements.define("kilowatch-panel", KilowatchPanel);
