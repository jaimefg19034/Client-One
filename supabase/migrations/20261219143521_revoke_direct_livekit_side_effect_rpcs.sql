revoke all on function private.create_livekit_service_request(text,text,text,text,text,text) from public,anon,authenticated,service_role;
revoke all on function private.create_livekit_appointment(text,uuid,timestamptz,text,text) from public,anon,authenticated,service_role;
grant execute on function private.create_livekit_service_request_after_authorization(text,text,text,text,text,text,boolean) to service_role;
grant execute on function private.create_livekit_appointment_after_confirmation(text,uuid,timestamptz,text,text,boolean) to service_role;
notify pgrst, 'reload schema';