import { useEffect, useRef, useState } from 'react';
import { Mic, MicOff, PhoneCall, PhoneOff, Radio, AlertCircle, LoaderCircle } from 'lucide-react';
import { Room, RoomEvent, Track } from 'livekit-client';
import { api, Config, orgPath } from './api';

type VoiceSessionResponse = {
  call_id: string;
  room_name: string;
  server_url: string;
  participant_token: string;
  token_expires_in: number;
};

type TranscriptEntry = {
  id: string;
  speaker: 'Tú' | 'Recepcionista';
  text: string;
};

type Props = {
  config: Config;
  tenantId: string;
  connected: boolean;
  sessionReady: boolean;
  onFinished: () => void;
};

export default function VoiceTest({ config, tenantId, connected, sessionReady, onFinished }: Props) {
  const roomRef = useRef<Room | null>(null);
  const disposedRef = useRef(false);
  const audioContainerRef = useRef<HTMLDivElement | null>(null);
  const [status, setStatus] = useState<'idle' | 'starting' | 'waiting' | 'active' | 'ending' | 'error'>('idle');
  const [agentConnected, setAgentConnected] = useState(false);
  const [micEnabled, setMicEnabled] = useState(false);
  const [callId, setCallId] = useState('');
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    disposedRef.current = false;
    return () => {
      disposedRef.current = true;
      const room = roomRef.current;
      roomRef.current = null;
      if (room) void room.disconnect();
    };
  }, []);

  const start = async () => {
    if (!connected || !sessionReady || !tenantId || status === 'starting' || roomRef.current) return;
    setStatus('starting');
    setError('');
    setAgentConnected(false);
    setMicEnabled(false);
    setTranscript([]);
    try {
      const session = await api<VoiceSessionResponse>(
        config,
        orgPath(tenantId, '/livekit/session'),
        { method: 'POST' },
      );
      if (disposedRef.current) return;
      setCallId(session.call_id);
      const room = new Room({ adaptiveStream: true, dynacast: true });
      roomRef.current = room;

      room.on(RoomEvent.ParticipantConnected, () => {
        if (disposedRef.current) return;
        setAgentConnected(true);
        setStatus('active');
      });
      room.on(RoomEvent.ParticipantDisconnected, () => {
        if (disposedRef.current) return;
        setAgentConnected(room.remoteParticipants.size > 0);
        if (room.remoteParticipants.size === 0) setStatus('waiting');
      });
      room.registerTextStreamHandler('lk.transcription', async (reader, participantInfo) => {
        if (disposedRef.current) return;
        const streamId = reader.info.id;
        const speaker: TranscriptEntry['speaker'] =
          participantInfo.identity === room.localParticipant.identity ? 'Tú' : 'Recepcionista';
        try {
          for await (const chunk of reader) {
            if (disposedRef.current) return;
            setTranscript((current) => {
              const existing = current.findIndex((entry) => entry.id === streamId);
              if (existing < 0) return [...current, { id: streamId, speaker, text: chunk }].slice(-40);
              const next = [...current];
              next[existing] = { ...next[existing], text: next[existing].text + chunk };
              return next;
            });
          }
        } catch {
          // A stream can be interrupted when a participant disconnects.
        }
      });
      room.on(RoomEvent.TrackSubscribed, (track) => {
        if (disposedRef.current || track.kind !== Track.Kind.Audio) return;
        const element = track.attach();
        element.autoplay = true;
        element.setAttribute('playsinline', 'true');
        audioContainerRef.current?.appendChild(element);
        void element.play().catch(() => undefined);
      });
      room.on(RoomEvent.TrackUnsubscribed, (track) => {
        if (disposedRef.current) return;
        track.detach().forEach((element) => element.remove());
      });
      room.on(RoomEvent.Disconnected, () => {
        roomRef.current = null;
        if (disposedRef.current) return;
        audioContainerRef.current?.replaceChildren();
        setAgentConnected(false);
        setMicEnabled(false);
        setStatus('idle');
        onFinished();
      });

      await room.connect(session.server_url, session.participant_token);
      if (disposedRef.current) return;
      await room.localParticipant.setMicrophoneEnabled(true);
      if (disposedRef.current) return;
      setMicEnabled(true);
      const hasAgent = room.remoteParticipants.size > 0;
      setAgentConnected(hasAgent);
      setStatus(hasAgent ? 'active' : 'waiting');
    } catch (cause) {
      if (disposedRef.current) return;
      const room = roomRef.current;
      roomRef.current = null;
      if (room) await room.disconnect().catch(() => undefined);
      audioContainerRef.current?.replaceChildren();
      setMicEnabled(false);
      setStatus('error');
      setError(cause instanceof Error ? cause.message : 'No se pudo iniciar la llamada de prueba.');
    }
  };

  const stop = async () => {
    const room = roomRef.current;
    if (!room) return;
    setStatus('ending');
    try {
      await room.localParticipant.setMicrophoneEnabled(false);
    } catch {
      // Disconnect still releases the session if microphone shutdown fails.
    }
    await room.disconnect();
    roomRef.current = null;
    setAgentConnected(false);
    setMicEnabled(false);
    setStatus('idle');
  };

  const toggleMicrophone = async () => {
    const room = roomRef.current;
    if (!room || status === 'ending') return;
    try {
      const next = !micEnabled;
      await room.localParticipant.setMicrophoneEnabled(next);
      setMicEnabled(next);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo cambiar el micrófono.');
    }
  };

  const active = status === 'waiting' || status === 'active' || status === 'ending';

  return (
    <section className="voice-test-panel" aria-label="Prueba de voz">
      <div className="voice-test-heading">
        <div>
          <div className="panel-kicker">LIVEKIT / AUDIO EN DIRECTO</div>
          <h3>Prueba de voz</h3>
          <p>Inicia una sesión privada para hablar con el recepcionista desde el navegador.</p>
        </div>
        <span role="status" aria-live="polite" aria-atomic="true" className={'voice-test-state ' + (status === 'active' ? 'is-active' : active ? 'is-pending' : '')}>
          <i/>
          {status === 'starting' ? 'INICIANDO' : status === 'active' ? 'AGENTE CONECTADO' : status === 'waiting' ? 'ESPERANDO AL AGENTE' : status === 'ending' ? 'FINALIZANDO' : status === 'error' ? 'ERROR' : 'INACTIVA'}
        </span>
      </div>
      <div className="voice-test-controls">
        {!active && status !== 'starting' ? (
          <button className="primary-button" onClick={start} disabled={!connected || !sessionReady}>
            <PhoneCall size={15}/> Iniciar llamada de prueba
          </button>
        ) : status === 'starting' ? (
          <button className="primary-button" disabled><LoaderCircle size={15} className="spin"/> Conectando…</button>
        ) : (
          <>
            <button className="secondary-button" onClick={toggleMicrophone} disabled={status === 'ending'} aria-pressed={micEnabled} aria-label={micEnabled ? 'Silenciar micrófono' : 'Activar micrófono'}>
              {micEnabled ? <Mic size={15}/> : <MicOff size={15}/>} {micEnabled ? 'Silenciar' : 'Activar micrófono'}
            </button>
            <button className="danger-button" onClick={stop} disabled={status === 'ending'}>
              <PhoneOff size={15}/> Finalizar prueba
            </button>
          </>
        )}
      </div>
      {active && <div className="voice-test-live">
        <div className="voice-test-indicator" role="status" aria-live="polite"><Radio size={15}/><span>{agentConnected ? 'El agente está en la sala. Ya puedes conversar.' : 'La sala está abierta. Esperando a que el agente se incorpore…'}</span></div>
        <div className="voice-test-wave" aria-hidden="true">{Array.from({length:28},(_,index)=><i key={index}/>)}</div>
        <small>{micEnabled ? 'Micrófono activado' : 'Micrófono silenciado'}{callId ? ' · Sesión '+callId.slice(0,8) : ''}</small>
      </div>}
      {(active || transcript.length > 0) && <div className="voice-test-transcript" aria-live="polite" aria-relevant="additions text">
        <div className="voice-test-transcript-heading"><b>{active ? 'Conversación en directo' : 'Transcripción de la prueba'}</b><span>{transcript.length} fragmentos</span></div>
        {transcript.length ? transcript.map((entry)=><div className={'voice-test-message '+(entry.speaker==='Tú'?'from-caller':'from-agent')} key={entry.id}><span>{entry.speaker}</span><p>{entry.text}</p></div>) : <p className="voice-test-empty-transcript">Si LiveKit publica la transcripción, aparecerá aquí durante la conversación.</p>}
      </div>}
      {status === 'error' && <div className="voice-test-error" role="alert"><AlertCircle size={15}/><span>{error}</span></div>}
      {!connected && <small className="voice-test-hint">Conecta primero la API de Client One para iniciar una sesión.</small>}
      {connected && !sessionReady && <small className="voice-test-hint">La prueba se habilitará cuando la persistencia Supabase, el agente desplegado y las herramientas HTTP de LiveKit Cloud estén verificados.</small>}
      <small className="voice-test-hint">La prueba crea una sesión LiveKit real y puede consumir créditos de inferencia. No realiza una llamada telefónica.</small>
      <div ref={audioContainerRef} className="voice-test-audio" aria-hidden="true"/>
    </section>
  );
}
