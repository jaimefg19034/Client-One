'use client';

import { Canvas, useFrame } from '@react-three/fiber';
import { Float, Sparkles } from '@react-three/drei';
import { useMemo, useRef, useState, useEffect } from 'react';
import * as THREE from 'three';

function Core() {
  const group = useRef<THREE.Group>(null);
  const shell = useRef<THREE.Mesh>(null);
  const pointer = useRef({ x: 0, y: 0 });
  useEffect(() => {
    const move = (event: PointerEvent) => {
      pointer.current.x = (event.clientX / window.innerWidth - 0.5) * 0.32;
      pointer.current.y = (event.clientY / window.innerHeight - 0.5) * 0.2;
    };
    window.addEventListener('pointermove', move, { passive: true });
    return () => window.removeEventListener('pointermove', move);
  }, []);
  useFrame((state, delta) => {
    if (!group.current || !shell.current) return;
    group.current.rotation.y += delta * 0.11;
    group.current.rotation.x = THREE.MathUtils.damp(group.current.rotation.x, pointer.current.y + Math.sin(state.clock.elapsedTime * 0.18) * 0.08, 3, delta);
    group.current.rotation.z = THREE.MathUtils.damp(group.current.rotation.z, -pointer.current.x, 3, delta);
    shell.current.rotation.y -= delta * 0.16;
    shell.current.rotation.x += delta * 0.08;
  });
  const points = useMemo(() => {
    const values = new Float32Array(1800 * 3);
    for (let i = 0; i < 1800; i++) {
      const radius = 1.18 + Math.random() * 0.5;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      values[i * 3] = radius * Math.sin(phi) * Math.cos(theta);
      values[i * 3 + 1] = radius * Math.sin(phi) * Math.sin(theta);
      values[i * 3 + 2] = radius * Math.cos(phi);
    }
    return values;
  }, []);
  return (
    <group ref={group}>
      <Float speed={1.05} rotationIntensity={0.12} floatIntensity={0.18}>
        <mesh ref={shell}>
          <icosahedronGeometry args={[1.18, 2]} />
          <meshBasicMaterial color="#00eaf5" wireframe transparent opacity={0.24} />
        </mesh>
        <mesh scale={0.91}>
          <icosahedronGeometry args={[1, 3]} />
          <meshPhysicalMaterial color="#11132b" metalness={0.75} roughness={0.2} transmission={0.16} thickness={0.8} transparent opacity={0.86} />
        </mesh>
        <mesh scale={0.52}>
          <sphereGeometry args={[1, 48, 48]} />
          <meshBasicMaterial color="#07151e" />
        </mesh>
        <mesh scale={0.34}>
          <sphereGeometry args={[1, 32, 32]} />
          <meshBasicMaterial color="#00eaf5" transparent opacity={0.13} />
        </mesh>
        <mesh rotation={[0.8, 0.2, 0.4]} scale={1.42}>
          <torusGeometry args={[1, 0.004, 8, 180]} />
          <meshBasicMaterial color="#00f0ff" transparent opacity={0.72} />
        </mesh>
        <mesh rotation={[1.2, 0.5, -0.5]} scale={1.57}>
          <torusGeometry args={[1, 0.003, 8, 180]} />
          <meshBasicMaterial color="#8c63ff" transparent opacity={0.52} />
        </mesh>
      </Float>
      <points>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[points, 3]} />
        </bufferGeometry>
        <pointsMaterial color="#70f5ff" size={0.009} transparent opacity={0.62} sizeAttenuation depthWrite={false} />
      </points>
      <Sparkles count={70} scale={4.2} size={1.8} speed={0.22} color="#8b78ff" opacity={0.55} />
    </group>
  );
}

export default function HeroOrb() {
  const [lowPower, setLowPower] = useState(false);
  const [ready, setReady] = useState(false);
  const [visible, setVisible] = useState(true);
  const [inView, setInView] = useState(false);
  const orbRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const motionPreference = window.matchMedia('(max-width: 700px), (prefers-reduced-motion: reduce)');
    const capabilities = navigator as Navigator & { deviceMemory?: number; connection?: { saveData?: boolean } };
    const updateCapabilities = () => {
      const constrainedDevice = (capabilities.deviceMemory !== undefined && capabilities.deviceMemory <= 4)
        || (navigator.hardwareConcurrency > 0 && navigator.hardwareConcurrency <= 4)
        || capabilities.connection?.saveData === true;
      setLowPower(motionPreference.matches || constrainedDevice);
      setReady(true);
    };
    const updateVisibility = () => setVisible(document.visibilityState === 'visible');
    updateCapabilities();
    updateVisibility();
    motionPreference.addEventListener?.('change', updateCapabilities);
    document.addEventListener('visibilitychange', updateVisibility);
    return () => {
      motionPreference.removeEventListener?.('change', updateCapabilities);
      document.removeEventListener('visibilitychange', updateVisibility);
    };
  }, []);
  useEffect(() => {
    if (!ready || lowPower) return;
    const node = orbRef.current;
    if (!node || typeof IntersectionObserver === 'undefined') { setInView(true); return; }
    const observer = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), { rootMargin: '120px', threshold: 0.01 });
    observer.observe(node);
    return () => observer.disconnect();
  }, [ready, lowPower]);
  if (!ready) return <div className="hero-orb-fallback" aria-hidden="true" />;
  if (lowPower) return <div className="hero-orb hero-orb-static" role="img" aria-label="Núcleo visual de Client One, optimizado para móviles"><div className="static-orb-core"><span/><i/><b/></div></div>;
  return (
    <div ref={orbRef} className="hero-orb" aria-label="Visualización 3D interactiva del núcleo de Client One" role="img">
      <Canvas camera={{ position: [0, 0, 4.6], fov: 42 }} dpr={[1, 1.25]} frameloop={visible && inView ? 'always' : 'never'} gl={{ alpha: true, antialias: false, powerPreference: "low-power", stencil: false, depth: true }}>
        <ambientLight intensity={0.7} />
        <pointLight position={[3, 2, 3]} intensity={3.5} color="#00eaff" />
        <pointLight position={[-3, -2, -2]} intensity={2.2} color="#794cff" />
        <Core />
      </Canvas>
    </div>
  );
}
