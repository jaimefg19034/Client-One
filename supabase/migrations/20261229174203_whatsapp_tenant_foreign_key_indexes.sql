-- Cover composite tenant foreign keys used by WhatsApp joins and cascades.
create index if not exists whatsapp_webhook_events_phone_tenant_fk_idx on private.whatsapp_webhook_events(phone_number_id,tenant_id);
create index if not exists whatsapp_consent_events_phone_tenant_fk_idx on public.whatsapp_consent_events(phone_number_id,tenant_id);
create index if not exists whatsapp_conversations_contact_tenant_fk_idx on public.whatsapp_conversations(contact_id,tenant_id);
create index if not exists whatsapp_conversations_phone_tenant_fk_idx on public.whatsapp_conversations(phone_number_id,tenant_id);
create index if not exists whatsapp_messages_conversation_tenant_fk_idx on public.whatsapp_messages(conversation_id,tenant_id);
