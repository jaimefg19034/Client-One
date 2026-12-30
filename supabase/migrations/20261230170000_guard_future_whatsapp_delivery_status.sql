-- Reject future-dated delivery receipts at the database RPC boundary as well.
-- The webhook parser already enforces this, but the service-only RPC must remain
-- safe if another trusted worker or integration calls it directly.
CREATE OR REPLACE FUNCTION public.client_one_whatsapp_apply_delivery_status(
 p_phone_number_id text,
 p_provider_message_id text,
 p_recipient_wa_id text,
 p_provider_timestamp bigint,
 p_status text,
 p_error_code integer DEFAULT NULL
) RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
 IF coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' THEN
  RAISE EXCEPTION 'WhatsApp service authentication required' USING ERRCODE='42501';
 END IF;
 IF p_provider_timestamp IS NULL
    OR p_provider_timestamp > floor(extract(epoch FROM pg_catalog.now()))::bigint + 300 THEN
  RAISE EXCEPTION 'invalid WhatsApp delivery timestamp' USING ERRCODE='22023';
 END IF;
 RETURN private.apply_whatsapp_delivery_status(
  p_phone_number_id,p_provider_message_id,p_recipient_wa_id,
  p_provider_timestamp,p_status,p_error_code
 );
END;
$$;

REVOKE ALL ON FUNCTION public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer)
 FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer)
 TO service_role;
