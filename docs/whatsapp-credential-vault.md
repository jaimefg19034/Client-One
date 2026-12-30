# WhatsApp credential vault

## Storage and cryptography

Meta access tokens are encrypted in the application process with AES-256-GCM before being sent to the database. The private table stores only base64 ciphertext, a 96-bit nonce, a key version and a keyed SHA-256 fingerprint. The encryption key must come from the deployment secret manager as `CLIENT_ONE_WHATSAPP_ENCRYPTION_KEY` (base64url-encoded 32-byte key); `CLIENT_ONE_WHATSAPP_KEY_VERSION` selects its version. The key is never written to Supabase, GitHub or the browser.

Authenticated additional data binds every ciphertext to the canonical tenant UUID, Meta phone-number ID and key version. Replaying a ciphertext under another tenant or phone binding fails authentication. The database enforces a composite foreign key to an existing WhatsApp phone binding and only returns credentials while that binding is active. The table has RLS enabled, no client grants and no direct client policies; service-only RPCs are the only access path.

## Runtime contract

- `WhatsAppCredentialVault.store` encrypts and upserts one token for an active tenant/phone binding.
- `resolve` decrypts only when the key version is present and the tenant/phone AAD and keyed fingerprint match.
- `rotate` re-encrypts a token under the configured active key version. Keep old keys available until all rows have been rotated and verified.
- `delete` removes the stored credential; deleting/disabling the phone binding also cascades its credential.
- Configure a separate random 32-byte key per environment. Do not reuse the Supabase secret key or LiveKit secret. Back up the key in the deployment secret manager; losing it makes stored tokens unrecoverable.

## Not enabled

No credentials have been inserted, no encryption key has been configured, and the vault is not exposed as a public API or connected to a worker. There is still no Meta app onboarding, verified business number or live message sending. This is intentionally a storage/resolution primitive, not a way to activate sending from the dashboard.
