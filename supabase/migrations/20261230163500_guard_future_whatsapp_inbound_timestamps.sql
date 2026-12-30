-- Prevent future-dated inbound events from extending WhatsApp's 24-hour service window.
CREATE OR REPLACE FUNCTION private.validate_whatsapp_inbound_timestamp()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
  IF NEW.direction = 'inbound'
     AND NEW.provider_timestamp > floor(extract(epoch FROM pg_catalog.now()))::bigint + 300
  THEN
    RAISE EXCEPTION 'future WhatsApp inbound timestamp' USING ERRCODE = '22023';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS whatsapp_messages_validate_inbound_timestamp
  ON public.whatsapp_messages;

CREATE TRIGGER whatsapp_messages_validate_inbound_timestamp
BEFORE INSERT OR UPDATE OF direction, provider_timestamp
ON public.whatsapp_messages
FOR EACH ROW
EXECUTE FUNCTION private.validate_whatsapp_inbound_timestamp();

REVOKE ALL ON FUNCTION private.validate_whatsapp_inbound_timestamp() FROM PUBLIC, anon, authenticated;
