# Manage AYAT integrations from the desktop

Open **Connections → Connected Accounts**. There is no browser dashboard to run; the existing native app owns the settings and opens the system browser only for external setup, consent or manual linking.

## Accounts
- Select a provider, open its official setup page, enter its credential, then **Save & Verify**. The masked field clears after saving. A successful read test is not proof of messaging/posting privileges.
- WhatsApp Business: enter the Meta access token and the WhatsApp **Business Account ID**, not your phone number. Verification checks access to that account. For automatic approved messaging, create/configure the corresponding connector inside your trusted Activepieces instance and supply its MCP endpoint below. AYAT does not provide a personal-account messaging driver. **Open Personal WhatsApp (Manual)** opens official WhatsApp Web for the owner to link from their phone; that does not link the session to AYAT.
- Gmail / Google Calendar: enable both APIs in your Google Cloud project, configure OAuth consent/test users, and create a **Desktop app** OAuth client. Enter its client ID and desktop client secret in AYAT, select **Sign In With Browser**, approve the read-only consent in the system browser, then **Verify Live Auth**. Both services share an access token; disconnecting either removes it.
- Outlook: register a public mobile/desktop app in Microsoft Entra supporting your account type, with delegated Mail.Read permission and redirect URI `http://localhost/oauth/callback`. Enter its client ID and use browser sign-in. No password or account session cookies are requested by AYAT.
- Native OAuth uses one short-lived loopback listener bound to 127.0.0.1, random state, PKCE, HTTPS token exchange and explicit cancellation. It does not retain client credentials or refresh tokens; sign in again when the access token expires. The local access token uses AYAT's existing config file storage (not an encrypted credential vault). Do not share this file.
- Disconnect removes AYAT's local credential only. Revoke the provider grant separately. Existing env-based credentials, linked devices and already-running sessions are not automatically revoked.

## Infrastructure and AI providers
- Select Activepieces, RSSHub, LiveKit, Vercel, Groq, OpenRouter, NVIDIA, Hugging Face, DeepSeek, AI/ML API or Sarvam in **Infrastructure & AI provider connections**.
- Enter the actual server or key fields. Blank fields preserve existing values. **Save Service**, **Check Service**, or **Disconnect Service**.
- Activepieces check uses the existing MCP discovery; LiveKit/RSSHub and Sarvam remain configured/unverified until their call, feed or voice workflow is tested. Model listing is not inference quality or free-quota evidence. Legacy env settings may still apply after local disconnection. Configure only providers whose terms and pricing you accept.

## Custom MCP and public APIs
Open **Connections → Tools & MCP**. Enter a name, transport, command or HTTPS endpoint, and optional remote bearer token. Registering stages a disabled/unapproved entry, never executes it. Select the entry, **Approve & Enable** only if trusted, and **MCP Tools** to perform actual discovery. Disable revokes trust; Remove deletes registration and local bearer token. Existing operation-specific confirmation remains required.
Search the public API catalog, select a result, and approve/revoke it. Only approved free APIs qualify for the existing public API selector. Arbitrary authenticated services require a supported adapter or trusted custom MCP; AYAT does not pretend every API is supported.

No real account, message, call or provider OAuth has been tested in the offline source workspace.
