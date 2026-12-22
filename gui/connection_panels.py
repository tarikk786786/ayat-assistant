"""Native, lazy Connections workspace; all network work stays on Hub workers."""
from __future__ import annotations

import threading
import webbrowser

from PyQt6.QtWidgets import QComboBox, QLabel, QLineEdit, QWidget, QVBoxLayout

from gui.style import hud_font
from gui.theme import C


SETUP = {
    "gemini": ("https://aistudio.google.com/apikey", "Create or select an API key in Google AI Studio."),
    "github": ("https://github.com/settings/tokens", "Create a scoped access token for repository access."),
    "tmdb": ("https://www.themoviedb.org/settings/api", "Use the API read access token or API key."),
    "telegram": ("https://t.me/BotFather", "Create a bot with BotFather and paste its token. This is not a personal Telegram session."),
    "whatsapp_biz": ("https://developers.facebook.com/apps/", "Create/configure WhatsApp Business in Meta; copy the access token and Business Account ID, then verify. Use Activepieces for approved messaging actions."),
    "gmail": ("https://console.cloud.google.com/apis/credentials", "Enable Gmail and Calendar APIs, configure consent/test users and create a Desktop OAuth client. Browser sign-in requests read-only access to both Google services."),
    "calendar": ("https://console.cloud.google.com/apis/credentials", "Use the same Desktop OAuth client as Gmail. Browser sign-in requests read-only access to Gmail and Calendar."),
    "outlook": ("https://entra.microsoft.com/", "Register a public desktop app with redirect http://localhost/oauth/callback (Mobile and desktop applications) and delegated Mail.Read. Use an app supporting your account type."),
    "meta": ("https://developers.facebook.com/apps/", "Use an authorized Graph token. Identity verification is not proof of posting or messaging permission."),
}


def _label(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    return label


def _section(text: str) -> QLabel:
    label = _label(text)
    label.setFont(hud_font(11))
    label.setStyleSheet(f"color: {C.PRI};")
    return label


def _masked(hub, hint):
    edit = hub._inp(hint)
    edit.setEchoMode(QLineEdit.EchoMode.Password)
    return edit


def build_accounts(hub):
    from core import accounts_hub as accounts
    from core.connection_settings import SERVICES, service_fields, save_service, check_service, disconnect_service
    from core.account_oauth import OAUTH

    page, layout = hub._page("Connected Accounts")
    layout.addWidget(_label("Configure a service, verify access, then use approved connector tools. A successful read test does not authorize sending or posting. Saved secrets use existing local configuration storage."))
    picker = QComboBox()
    for provider in accounts.PROVIDERS:
        picker.addItem(provider["label"], provider)
    layout.addWidget(picker)
    status = _label("")
    status.setStyleSheet(f"color: {C.PRI};")
    guide = _label("")
    layout.addWidget(status)
    layout.addWidget(guide)
    token = _masked(hub, "Paste access token / API key")
    waba = hub._inp("WhatsApp Business account ID (not phone number)")
    layout.addWidget(token)
    layout.addWidget(waba)
    out = hub._out(110)
    client = hub._inp("Desktop OAuth client ID")
    secret = _masked(hub, "Google Desktop client secret")
    sign_in = hub._btn("SIGN IN WITH BROWSER", lambda: start_oauth())
    cancel = hub._btn("CANCEL SIGN-IN", lambda: cancel_event.set())
    cancel.setEnabled(False)
    cancel_event = threading.Event()
    account_revision = 0
    hub.destroyed.connect(lambda *_: cancel_event.set())
    layout.addWidget(client)
    layout.addWidget(secret)
    layout.addLayout(hub._row(sign_in, cancel))

    def refresh(show_result=True):
        p = picker.currentData()
        entries = accounts.get_account_statuses()
        entry = next(x for x in entries if x["id"] == p["id"])
        status.setText(entry["status"].replace("_", " ").upper())
        guide.setText(SETUP[p["id"]][1])
        waba.setVisible(p["id"] == "whatsapp_biz")
        client.setVisible(p["id"] in OAUTH)
        secret.setVisible(p["id"] in ("gmail", "calendar"))
        sign_in.setVisible(p["id"] in OAUTH)
        cancel.setVisible(p["id"] in OAUTH)
        personal.setVisible(p["id"] == "whatsapp_biz")
        personal.setText("OPEN PERSONAL WHATSAPP (MANUAL)")
        if show_result:
            hub._display(out, entries)

    def change():
        nonlocal account_revision
        account_revision += 1
        token.clear()
        client.clear()
        secret.clear()
        waba.clear()
        refresh()

    def save():
        nonlocal account_revision
        if not token.text().strip():
            hub._display(out, "Enter a credential; disconnect explicitly to remove it.")
            return False
        p = picker.currentData()
        account_revision += 1
        if p["id"] == "whatsapp_biz" and waba.text().strip():
            result = accounts.set_whatsapp_business_account_id(waba.text())
            if not result.get("ok"):
                hub._display(out, result)
                return False
        r = accounts.set_account_token(p["key"], token.text())
        if r.get("ok"):
            token.clear()
        refresh(False)
        hub._display(out, r)
        return bool(r.get("ok"))

    def disconnect():
        nonlocal account_revision
        p = picker.currentData()
        extra = " Gmail and Calendar share this credential." if p["id"] in ("gmail", "calendar") else ""
        if hub._confirm("Disconnect local account?", "Remove AYAT's saved token only; revoke grants with provider separately." + extra):
            account_revision += 1
            r = accounts.revoke_account_token(p["key"])
            token.clear()
            refresh(False)
            hub._display(out, r)

    def done(r):
        refresh(False)
        status.setText(str(r.get("status", "not_verified")).replace("_", " ").upper())
        hub._display(out, r)

    def verify():
        if id(out) in hub._inflight:
            return
        pid = picker.currentData()["id"]
        revision = account_revision
        def result(r):
            if account_revision == revision and picker.currentData()["id"] == pid:
                done(r)
            else:
                refresh(False)
                hub._display(out, "Previous verification discarded: account selection or settings changed. Verify again.")
        hub._run_async(out, lambda: accounts.verify_account_connection(pid), "Checking read-only access...", on_result=result)

    account_controls = []
    def start_oauth():
        from core.account_oauth import sign_in as oauth_sign_in
        pid = picker.currentData()["id"]
        cid, cs = client.text().strip(), secret.text().strip()
        if pid not in OAUTH or not cid or (pid in ("gmail", "calendar") and not cs):
            hub._display(out, "Create a Desktop OAuth client using the setup guide, then enter its credentials.")
            return
        if id(out) in hub._inflight or len(hub._jobs) >= 8:
            hub._display(out, "Another operation is running. Wait before signing in.")
            return
        if not hub._confirm("Browser consent", "Request read-only access in your system browser. The access token is saved locally; no automatic refresh or send permission."):
            return
        cancel_event.clear()
        for widget in account_controls:
            widget.setEnabled(False)
        cancel.setEnabled(True)
        secret.clear()
        def finish(r):
            for widget in account_controls:
                widget.setEnabled(True)
            cancel.setEnabled(False)
            done(r)
        hub._run_async(out, lambda: oauth_sign_in(pid, cid, cs, cancel=cancel_event),
                       "Complete consent in your browser, or cancel here. Waiting up to 2 minutes...", on_result=finish)

    save_btn = hub._btn("SAVE TOKEN", save)
    rev_btn = hub._btn("DISCONNECT", disconnect)
    verify_btn = hub._btn("VERIFY LIVE AUTH", verify)
    setup_btn = hub._btn("OPEN PROVIDER SETUP", lambda: webbrowser.open(SETUP[picker.currentData()["id"]][0]))
    def save_business():
        nonlocal account_revision
        account_revision += 1
        r = accounts.set_whatsapp_business_account_id(waba.text())
        refresh(False)
        hub._display(out, r)
    waba_btn = hub._btn("SAVE BUSINESS ID", save_business)
    connect_btn = hub._btn("SAVE & VERIFY", lambda: verify() if save() else None)
    personal = hub._btn("OPEN PERSONAL WHATSAPP (MANUAL)", lambda: webbrowser.open("https://web.whatsapp.com/"))
    personal.setToolTip("Link in official WhatsApp Web. AYAT does not gain messaging access from that session.")
    account_controls.extend([picker, token, waba, client, secret, sign_in, save_btn, rev_btn, verify_btn, setup_btn, waba_btn, personal, connect_btn])
    layout.addLayout(hub._row(setup_btn, save_btn, connect_btn, verify_btn, rev_btn))
    layout.addLayout(hub._row(waba_btn, personal))
    picker.currentIndexChanged.connect(lambda *_: (change(), waba_btn.setVisible(picker.currentData()["id"] == "whatsapp_biz")))
    layout.addWidget(out)
    waba_btn.setVisible(False)
    refresh()

    layout.addWidget(_section("Infrastructure & AI provider connections"))
    service_picker = QComboBox()
    for key, (label, _, _) in SERVICES.items():
        service_picker.addItem(label, key)
    layout.addWidget(service_picker)
    service_guide = _label("")
    layout.addWidget(service_guide)
    fields_panel = QWidget()
    form = QVBoxLayout(fields_panel)
    form.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(fields_panel)
    edits = {}
    service_revision = 0
    service_out = hub._out(90)

    def field_refresh():
        nonlocal service_revision
        service_revision += 1
        while form.count():
            widget = form.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        edits.clear()
        key = service_picker.currentData()
        _, fields, note = SERVICES[key]
        service_guide.setText(note)
        present = service_fields(key)
        for field, label, _ in fields:
            edit = _masked(hub, label + (" (saved; blank keeps)" if present.get(field) else ""))
            edits[field] = edit
            form.addWidget(edit)

    def service_save():
        key = service_picker.currentData()
        if key == "activepieces" and not hub._confirm("Trust this gateway?", "Only save a trusted Activepieces instance. Its tools require separate action approval."):
            return
        r = save_service(key, {k: v.text() for k, v in edits.items()})
        if r.get("ok"):
            field_refresh()
        hub._display(service_out, r)

    def service_disconnect():
        if hub._confirm("Disconnect service?", "Remove local settings. Already-running sessions and provider grants are separate."):
            r = disconnect_service(service_picker.currentData())
            field_refresh()
            hub._display(service_out, r)

    def service_check():
        key = service_picker.currentData()
        revision = service_revision
        def finish(r):
            if revision == service_revision and service_picker.currentData() == key:
                hub._display(service_out, r)
            else:
                hub._display(service_out, "Previous check discarded: service settings changed. Check again.")
        hub._run_async(service_out, lambda: check_service(key), "Checking configured service...", on_result=finish)

    service_picker.currentIndexChanged.connect(lambda *_: field_refresh())
    field_refresh()
    layout.addLayout(hub._row(hub._btn("SAVE SERVICE", service_save),
                              hub._btn("CHECK SERVICE", service_check),
                              hub._btn("DISCONNECT SERVICE", service_disconnect)))
    layout.addWidget(service_out, 1)
    return page, refresh


def build_tools(hub):
    from core import mcp_registry as mcp, api_hub as api

    page, layout = hub._page("Tools, MCP & Worldwide API Hub")
    layout.addWidget(_label("Add a trusted MCP server, review approval, and discover tools before use. Remote bearer tokens stay masked."))
    servers = QComboBox()
    selected = _label("")
    name = hub._inp("New server name")
    endpoint = _masked(hub, "STDIO command or HTTPS MCP URL")
    bearer = _masked(hub, "Remote bearer token (optional)")
    transport = QComboBox()
    transport.addItems(["stdio", "streamable-http", "sse"])
    out = hub._out(100)
    layout.addWidget(servers)
    layout.addWidget(selected)
    layout.addLayout(hub._row(name, transport))
    layout.addWidget(endpoint)
    layout.addWidget(bearer)

    def refresh_servers():
        old = servers.currentData()
        servers.clear()
        for s in mcp.list_servers():
            servers.addItem(str(s["name"]), s["name"])
        if old:
            i = servers.findData(old)
            if i >= 0:
                servers.setCurrentIndex(i)
        selected_server()

    def selected_server():
        item = next((s for s in mcp.list_servers() if s.get("name") == servers.currentData()), {})
        selected.setText("No server selected" if not item else f'{item.get("transport", "")} | ' +
                         ("Enabled / trusted" if item.get("enabled") and item.get("approved") else "Disabled / approval required"))

    def add():
        nm = name.text().strip()
        if nm in {s.get("name") for s in mcp.list_servers()}:
            if not hub._confirm("Replace server?", "Replace and disable this registration until approved again?"):
                return
        result = mcp.register_server(nm, transport.currentText(), endpoint.text(),
                                     approved=False, bearer_token=bearer.text().strip() or None)
        if result.get("ok"):
            name.clear()
            endpoint.clear()
            bearer.clear()
            refresh_servers()
            servers.setCurrentIndex(servers.findData(nm))
        hub._display(out, {"ok": bool(result.get("ok")), "status": "registered_unapproved" if result.get("ok") else result.get("error")})

    def trust():
        nm = servers.currentData()
        if nm and hub._confirm("Trust selected MCP server?", "A trusted server may execute commands or access data. AYAT still asks before tool actions."):
            hub._display(out, mcp.set_server_approved(nm, True))
            refresh_servers()

    def disable():
        if servers.currentData():
            hub._display(out, mcp.set_server_approved(servers.currentData(), False))
            refresh_servers()

    def delete():
        if servers.currentData() and hub._confirm("Remove MCP server?", "Remove the registration and locally stored bearer token?"):
            hub._display(out, mcp.remove_server(servers.currentData()))
            refresh_servers()

    def discover():
        if servers.currentData():
            # Avoid displaying untrusted tool descriptions or embedded private URLs.
            def work(nm):
                r = mcp.list_server_tools(nm)
                return {"ok": bool(r.get("ok")), "tools": [str(t.get("name", "")) for t in r.get("tools", [])][:100]}
            hub._run_async(out, lambda nm=servers.currentData(): work(nm), "Discovering tools...")

    servers.currentIndexChanged.connect(lambda *_: selected_server())
    layout.addLayout(hub._row(hub._btn("REGISTER MCP", add), hub._btn("APPROVE & ENABLE", trust),
                              hub._btn("DISABLE MCP", disable), hub._btn("REMOVE MCP", delete),
                              hub._btn("MCP TOOLS", discover), hub._btn("REFRESH SERVERS", refresh_servers),
                              hub._btn("HEALTH CHECK", lambda: hub._run_async(out, lambda nm=servers.currentData(): mcp.health_check_server(nm), "Checking registration..."))))
    layout.addWidget(out)
    layout.addWidget(_section("Public API catalog"))
    query = hub._inp("Search public APIs, e.g. weather")
    results = QComboBox()
    api_out = hub._out(100)
    layout.addLayout(hub._row(query, results))

    def search():
        def loaded(rows):
            results.clear()
            for r in rows:
                results.addItem(f'{r["name"]} | {r["pricing"]} | ' + ("approved" if r["approved"] else "unapproved"), r["id"])
            hub._display(api_out, [{"name": r["name"], "category": r["category"], "pricing": r["pricing"], "approved": r["approved"]} for r in rows])
        hub._run_async(api_out, lambda q=query.text(): api.search_apis(q, limit=25), "Searching catalog...", on_result=loaded)

    def approve(value):
        api_id = results.currentData()
        if api_id is not None and (not value or hub._confirm("Approve public API?", "Allow AYAT to select this API when its free/approved criteria are met?")):
            hub._display(api_out, api.approve_api(api_id, value))
            search()

    layout.addLayout(hub._row(hub._btn("SEARCH", search), hub._btn("APPROVE API", lambda: approve(True)),
                              hub._btn("REVOKE API", lambda: approve(False)),
                              hub._btn("SYNC WORLD APIS", lambda: hub._run_async(api_out, lambda: api.sync_worldwide_apis(force=True), "Syncing API catalog..."))))
    layout.addWidget(api_out, 1)
    # Retain useful original gateway / developer operations; credentials managed on Accounts.
    layout.addWidget(_section("Gateway and developer tools"))
    from core.connection_settings import check_service
    layout.addLayout(hub._row(
        hub._btn("ACTIVEPIECES", lambda: hub._run_async(out, lambda: check_service("activepieces"), "Checking gateway...")),
        hub._btn("DISCOVER AP", lambda: hub._run_async(out, lambda: check_service("activepieces"), "Discovering gateway...")),
        hub._btn("AP COMPOSE", lambda: hub._display(out, __import__("core.activepieces_gateway", fromlist=["x"]).generate_activepieces_docker_compose())),
        hub._btn("MY GITHUB", lambda: hub._run_async(out, lambda: __import__("core.dev_integrations", fromlist=["x"]).github_user_repos(), "Fetching repositories...")),
        hub._btn("MY VERCEL", lambda: hub._run_async(out, lambda: __import__("core.dev_integrations", fromlist=["x"]).vercel_list_projects(), "Fetching projects...")),
    ))
    return page, refresh_servers
