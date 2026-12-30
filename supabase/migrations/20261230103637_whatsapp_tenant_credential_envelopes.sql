-- Encrypted per-tenant Meta credentials. Plaintext access tokens never enter Postgres.
CREATE TABLE private.whatsapp_tenant_credentials (
  tenant_id uuid NOT NULL,
  phone_number_id text NOT NULL,
  ciphertext_base64 text NOT NULL,
  nonce_base64 text NOT NULL,
  key_version smallint NOT NULL,
  token_fingerprint text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  rotated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, phone_number_id),
  CONSTRAINT whatsapp_tenant_credentials_binding_fk
    FOREIGN KEY (phone_number_id, tenant_id)
    REFERENCES public.whatsapp_phone_bindings(phone_number_id, tenant_id)
    ON DELETE CASCADE,
  CONSTRAINT whatsapp_tenant_credentials_ciphertext_check
    CHECK (length(ciphertext_base64) BETWEEN 80 AND 8192),
  CONSTRAINT whatsapp_tenant_credentials_nonce_check
    CHECK (length(nonce_base64) BETWEEN 16 AND 128),
  CONSTRAINT whatsapp_tenant_credentials_key_version_check
    CHECK (key_version BETWEEN 1 AND 32767),
  CONSTRAINT whatsapp_tenant_credentials_fingerprint_check
    CHECK (token_fingerprint ~ '^[a-f0-9]{64}$')
);

ALTER TABLE private.whatsapp_tenant_credentials ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE private.whatsapp_tenant_credentials FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE private.whatsapp_tenant_credentials TO service_role;

CREATE OR REPLACE FUNCTION public.client_one_whatsapp_store_tenant_credential(
  p_tenant_id uuid, p_phone_number_id text, p_ciphertext_base64 text,
  p_nonce_base64 text, p_key_version smallint, p_token_fingerprint text
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
  IF p_tenant_id IS NULL OR p_phone_number_id IS NULL
     OR p_phone_number_id !~ '^[0-9]{1,32}$'
     OR p_ciphertext_base64 IS NULL OR length(p_ciphertext_base64) NOT BETWEEN 80 AND 8192
     OR p_ciphertext_base64 !~ '^[A-Za-z0-9+/]+={0,2}$'
     OR p_nonce_base64 IS NULL OR length(p_nonce_base64) NOT BETWEEN 16 AND 128
     OR p_nonce_base64 !~ '^[A-Za-z0-9+/]+={0,2}$'
     OR p_key_version IS NULL OR p_key_version NOT BETWEEN 1 AND 32767
     OR p_token_fingerprint IS NULL OR p_token_fingerprint !~ '^[a-f0-9]{64}$'
  THEN RAISE EXCEPTION 'invalid WhatsApp credential envelope' USING ERRCODE = '22023'; END IF;

  IF NOT EXISTS (
    SELECT 1 FROM public.whatsapp_phone_bindings b
    WHERE b.tenant_id = p_tenant_id AND b.phone_number_id = p_phone_number_id
      AND b.status = 'active'
  ) THEN RAISE EXCEPTION 'active WhatsApp phone binding required' USING ERRCODE = '23503'; END IF;

  INSERT INTO private.whatsapp_tenant_credentials (
    tenant_id, phone_number_id, ciphertext_base64, nonce_base64,
    key_version, token_fingerprint, rotated_at
  ) VALUES (
    p_tenant_id, p_phone_number_id, p_ciphertext_base64, p_nonce_base64,
    p_key_version, p_token_fingerprint, now()
  )
  ON CONFLICT (tenant_id, phone_number_id) DO UPDATE SET
    ciphertext_base64 = EXCLUDED.ciphertext_base64,
    nonce_base64 = EXCLUDED.nonce_base64,
    key_version = EXCLUDED.key_version,
    token_fingerprint = EXCLUDED.token_fingerprint,
    updated_at = now(), rotated_at = now();
  RETURN true;
END;
$$;

CREATE OR REPLACE FUNCTION public.client_one_whatsapp_get_tenant_credential(
  p_tenant_id uuid, p_phone_number_id text
) RETURNS TABLE (
  tenant_id uuid, phone_number_id text, ciphertext_base64 text,
  nonce_base64 text, key_version smallint, token_fingerprint text,
  rotated_at timestamptz
)
LANGUAGE sql SECURITY DEFINER SET search_path = ''
AS $$
  SELECT c.tenant_id, c.phone_number_id, c.ciphertext_base64,
         c.nonce_base64, c.key_version, c.token_fingerprint, c.rotated_at
  FROM private.whatsapp_tenant_credentials c
  JOIN public.whatsapp_phone_bindings b
    ON b.tenant_id = c.tenant_id AND b.phone_number_id = c.phone_number_id
  WHERE c.tenant_id = p_tenant_id AND c.phone_number_id = p_phone_number_id
    AND b.status = 'active'
  LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.client_one_whatsapp_delete_tenant_credential(
  p_tenant_id uuid, p_phone_number_id text
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
  DELETE FROM private.whatsapp_tenant_credentials
  WHERE tenant_id = p_tenant_id AND phone_number_id = p_phone_number_id;
  RETURN FOUND;
END;
$$;

REVOKE ALL ON FUNCTION public.client_one_whatsapp_store_tenant_credential(uuid,text,text,text,smallint,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.client_one_whatsapp_get_tenant_credential(uuid,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.client_one_whatsapp_delete_tenant_credential(uuid,text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.client_one_whatsapp_store_tenant_credential(uuid,text,text,text,smallint,text) TO service_role;
GRANT EXECUTE ON FUNCTION public.client_one_whatsapp_get_tenant_credential(uuid,text) TO service_role;
GRANT EXECUTE ON FUNCTION public.client_one_whatsapp_delete_tenant_credential(uuid,text) TO service_role;
